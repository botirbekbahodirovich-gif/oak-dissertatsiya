# Database schema and migrations

`migrations/*.sql` is the **only** place the schema is defined. The application
never runs `CREATE` / `ALTER` / `DROP` at runtime; `tests/test_schema_single_source.py`
fails if DDL appears in application code again.

Migrations are applied **by hand** with `scripts/migrate.py` (deploy policy:
`migration_mode=manual-only`). Each worker logs once, on its first request, if
the database is behind the files (`SCHEMA: ... pending migration(s)`), see
`utils/schema_status.py`.

## Adding a schema change

1. Create the next numbered file, e.g. `migrations/025_add_something.sql`.
   Make it idempotent (`IF NOT EXISTS`, guarded `DO $$` blocks).
2. Do **not** add the DDL to Python code, not even "lazily".
3. Apply it to staging, then production:

```bash
python scripts/migrate.py status
python scripts/migrate.py apply --yes
```

## Where the old runtime schema went

Until 2026-12 about 450 statements lived in Python: `app._run_startup_migrations()`
(development only) and ~30 `_ensure_schema()` helpers that ran on the first
request of each worker. Problems that caused:

- nothing recorded which objects a database had;
- an empty database could not be built (`001_*.sql` needs `users`, which only
  the runtime code created, and the startup code itself failed on an empty DB
  because an index on `dissertations(oak_id)` ran before the column existed);
- the same table was defined in two places (Python + `migrations/`), kept in
  sync by parity tests.

They are now `migrations/000_runtime_schema_baseline.sql`. It was produced by
running the old runtime functions against an empty PostgreSQL database until no
new statement succeeded, so it reproduces exactly what the old code built:
`000` + `001…032` + `add_*.sql` on an empty database gives a `pg_dump
--schema-only` identical to the old runtime code + migrations.

What stayed in the code is data upkeep, not schema (each runs once per worker):

| Function | Why it still runs |
|---|---|
| `blueprints/grants.py::_sync_grant_data` | `scripts/grant_scraper.py` writes legacy columns (`provider`, `academic_level`, `scientific_codes`) and no slug |
| `blueprints/conferences.py::_sync_conference_data` | seeds `conference_fields`, links `field` text → `field_id` |
| `blueprints/dissertation.py::_sync_dissertation_data` | special-block reclassification, highlight-span cleanup |
| `app.py::_seed_dev_data` | development seed data only |

## Rolling this out to an existing database (production / staging)

The existing database already has (almost) every object, so `000` is recorded,
not executed. Take a backup first.

```bash
python scripts/migrate.py detect          # read-only: present / absent per file
python scripts/migrate.py baseline > /tmp/baseline.sql   # records files whose objects all exist
# review /tmp/baseline.sql, then:
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f /tmp/baseline.sql
python scripts/migrate.py status          # what is still pending
python scripts/migrate.py apply --yes     # creates only what is missing
```

If `detect` reports `000_runtime_schema_baseline.sql` as **absent** with a
list of missing objects, those objects were never created on that database
(some were only created by the development-only startup code). `apply` creates
them; every statement is idempotent. The one data statement in `000` removes
duplicate `(journal_id, specialty_code)` rows right before the unique index on
them, as the old startup code did.

**Deploy order:** apply the migrations *before* deploying code from this change.
The old code would have created missing objects on first request; the new code
does not.

## Verification done for this change (local PostgreSQL 18)

- empty DB → `migrate.py apply` → `pg_dump --schema-only` identical (8909
  lines, 0 diff) to a DB built by the old runtime code + migrations;
- 183 GET routes, as guest and as admin: identical status codes for old code on
  the old-style DB and new code on the migrations-only DB, no SQL errors;
- `detect` / `baseline` / `apply` rehearsed on a copy of an old-style DB;
- test suite: the same 12 tests fail before and after (Windows paths in
  `test_staging_infrastructure.py`, plus 4 unrelated), nothing new.
