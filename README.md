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
python scripts/create_tables.py
APP_ENV=development flask --app app routes >/dev/null
python scripts/migrate.py status
python scripts/migrate.py apply --yes
APP_ENV=development flask --app app run
```

The bootstrap creates the base schema and seeds the sample CSV only in an
empty dissertations table. The development app initializes its remaining
tables. Review migration status before applying outstanding migrations.
Existing deployments should check the migration ledger and baseline already
applied SQL as described in [the staging runbook](docs/STAGING_RUNBOOK.md).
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

## Scheduled jobs

The database lives on the VM and is not reachable from the internet, so every
job that reads or writes it runs **on the VM via cron**, next to the database:

- OAK scraper (`scraper.py`), grant scraper, photo-URL and article-metadata
  syncs — see `deploy/*.cron`;
- weekly international-conference sync (`deploy/conferences_sync.sh`), installed
  with `sudo bash deploy/install_conferences_cron.sh`.

GitHub Actions (`.github/workflows/`) only call the site's HTTP API with
`REMINDERS_API_KEY`; no workflow connects to the database, and the repository
needs no `DATABASE_URL` secret.
