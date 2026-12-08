#!/usr/bin/env bash
#
# Install the weekly conference sync into the host's cron daemon:
#   Mondays 03:00 UTC (08:00 Tashkent) -> deploy/conferences_sync.sh
#
# Usage:  sudo bash deploy/install_conferences_cron.sh
#         sudo RUN_AS=<user> bash deploy/install_conferences_cron.sh
# The job runs as the owner of $APP_DIR/.env unless RUN_AS is given.
#
# Touches only /etc/cron.d/conferences-sync. It deliberately does NOT reuse
# deploy/install_cron.sh, which rewrites every other cron file too (and still
# names the retired scripts/daily_scraper.py).
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/olimlar-uz}"
CRON_DST="/etc/cron.d/conferences-sync"
LOG="/var/log/conferences-sync.log"

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo: sudo bash deploy/install_conferences_cron.sh" >&2
  exit 1
fi
if [ ! -f "$APP_DIR/deploy/conferences_sync.sh" ]; then
  echo "$APP_DIR/deploy/conferences_sync.sh not found (set APP_DIR?)" >&2
  exit 1
fi
if [ ! -f "$APP_DIR/.env" ]; then
  echo "$APP_DIR/.env not found" >&2
  exit 1
fi

# The job must run as the account that can read .env (mode 600, owned by the
# app's service user), not as whoever ran sudo. Override with RUN_AS=<user>.
DEPLOY_USER="${RUN_AS:-$(stat -c %U "$APP_DIR/.env")}"
if [ "$DEPLOY_USER" = "root" ] && [ -z "${RUN_AS:-}" ]; then
  echo "$APP_DIR/.env is owned by root; set RUN_AS=<app user> explicitly" >&2
  exit 1
fi
if ! su -s /bin/bash -c "test -r '$APP_DIR/.env'" "$DEPLOY_USER"; then
  echo "user '$DEPLOY_USER' cannot read $APP_DIR/.env" >&2
  exit 1
fi

cat > "$CRON_DST" <<CRON
# Weekly international-conference sync (managed by install_conferences_cron.sh).
# Secrets are read from ${APP_DIR}/.env by the script, not stored here.
SHELL=/bin/bash
APP_DIR=${APP_DIR}
0 3 * * 1 ${DEPLOY_USER} /bin/bash ${APP_DIR}/deploy/conferences_sync.sh >> ${LOG} 2>&1
CRON
chmod 644 "$CRON_DST"

touch "$LOG"
chown "$DEPLOY_USER":"$DEPLOY_USER" "$LOG" || true

service cron reload 2>/dev/null || systemctl reload cron 2>/dev/null || true

echo "Installed $CRON_DST (Mondays 03:00 UTC, runs as $DEPLOY_USER). Log: $LOG"
