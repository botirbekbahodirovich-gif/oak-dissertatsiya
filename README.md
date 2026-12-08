# OAK AI — CIS Academic Intelligence Platform

Flask web application for browsing and analysing Uzbek dissertations from oak.uz.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # set SESSION_SECRET, DATABASE_URL, GROQ_API_KEY
python scripts/create_tables.py
python app.py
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
