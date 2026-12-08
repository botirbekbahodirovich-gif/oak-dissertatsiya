#!/usr/bin/env bash
#
# Install the weekly conference sync into the host's cron daemon:
#   Mondays 03:00 UTC (08:00 Tashkent) -> deploy/conferences_sync.sh
#
# Usage:  sudo bash deploy/install_conferences_cron.sh
#
# Touches only /etc/cron.d/conferences-sync. It deliberately does NOT reuse
# deploy/install_cron.sh, which rewrites every other cron file too (and still
# names the retired scripts/daily_scraper.py).
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/olimlar-uz}"
CRON_DST="/etc/cron.d/conferences-sync"
LOG="/var/log/conferences-sync.log"
DEPLOY_USER="${SUDO_USER:-$(id -un)}"

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo: sudo bash deploy/install_conferences_cron.sh" >&2
  exit 1
fi
if [ ! -f "$APP_DIR/deploy/conferences_sync.sh" ]; then
  echo "$APP_DIR/deploy/conferences_sync.sh not found (set APP_DIR?)" >&2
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

echo "Installed $CRON_DST (Mondays 03:00 UTC). Log: $LOG"
