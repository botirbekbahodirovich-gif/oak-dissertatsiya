# OAK AI — CIS Academic Intelligence Platform

Flask web application for browsing and analysing Uzbek dissertations from oak.uz.

## Local development

Use PostgreSQL and a Python virtual environment. Set `DATABASE_URL` to a
development database and `SESSION_SECRET` in `.env`. AI provider credentials
are optional for the catalog.

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env before running the next commands.
python scripts/migrate.py apply --yes
python scripts/create_tables.py
APP_ENV=development flask --app app run
```

`migrate.py apply` builds the whole schema from `migrations/` (the app never
creates tables itself, see [docs/migrations.md](docs/migrations.md)).
`create_tables.py` then seeds the sample CSV, only into an empty
dissertations table. Existing deployments should check the migration ledger
and record a baseline for already applied SQL as described in
[docs/migrations.md](docs/migrations.md).
The public reporting queries require the merge marker from migration
`006_dissertation_merge_support.sql` and the institution IDs from migration
020 before switching application traffic to this release.

## Daily OAK import

The server cron entry installed by `deploy/install_cron.sh` runs `scraper.py`
at midnight in the host's cron timezone. It reads both lists from the OAK
JSON API. The application loads the database connection from its environment
or the project `.env`. See `/var/log/oak-scraper.log` for the last run and its
inserted, skipped and failed record counts.

For a read-only preview on a configured instance:

```bash
python scraper.py --dry-run
```
