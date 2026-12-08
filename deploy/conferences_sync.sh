#!/usr/bin/env bash
#
# Weekly international-conference sync, run by cron on the VM.
#
#   1. scripts/scrape_conferences_intl.py imports confs.tech conferences into
#      the database named by DATABASE_URL in $APP_DIR/.env (source_id dedup,
#      safe to re-run);
#   2. the site's dispatch endpoint alerts subscribers about new ones
#      (idempotent).
#
# This replaces .github/workflows/conferences.yml, which ran the import on
# GitHub's servers and so needed a DATABASE_URL secret pointing at a publicly
# reachable database (the old Neon instance). The database now lives on the
# VM, so the job runs next to it and GitHub never connects to it.
#
# Installed by deploy/install_conferences_cron.sh. Manual run:
#   bash deploy/conferences_sync.sh            (from anywhere)
#   bash deploy/conferences_sync.sh --dry-run  (import only, writes nothing)
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/olimlar-uz}"
SITE_URL="${SITE_URL:-https://www.olimlar.uz}"
PYTHON="${PYTHON:-$APP_DIR/venv/bin/python}"

cd "$APP_DIR"
echo "[$(date -u +%FT%TZ)] conferences sync: import"

if [ "${1:-}" = "--dry-run" ]; then
  "$PYTHON" scripts/scrape_conferences_intl.py --dry-run
  exit 0
fi
"$PYTHON" scripts/scrape_conferences_intl.py

# The key is read from .env and passed to curl on stdin, so it never appears
# in the process list.
key="$(grep -E '^REMINDERS_API_KEY=' .env 2>/dev/null | head -1 | cut -d= -f2- \
        | sed -E "s/^[\"']//; s/[\"']\$//")"
if [ -z "$key" ]; then
  echo "REMINDERS_API_KEY is not set in $APP_DIR/.env — alerts not dispatched" >&2
  exit 1
fi

echo "[$(date -u +%FT%TZ)] conferences sync: dispatch alerts"
printf 'X-API-Key: %s\n' "$key" \
  | curl --fail-with-body -sS -X POST -H @- "$SITE_URL/api/v1/conferences/dispatch-alerts"
echo
