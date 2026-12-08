#!/bin/bash
# Deploy step for feat/premium-tariffs: make sure PREMIUM_CONTACT_URL is in .env.
# While online payment is not connected, /premium and the paywall modal show a
# "Telegram orqali to'lash" link that points at this address.
#
#   bash premium_contact_env.sh                 # /opt/olimlar-uz/.env
#   bash premium_contact_env.sh /path/to/.env
#   bash premium_contact_env.sh --check [.env]  # read-only: only show the current state
#
# If the key is already there it is NOT changed — the current line is shown.
# If it is missing, .env is backed up next to itself and the line is appended.
# The value is not a secret. The app reads it at start, so restart the service
# after this step (the code step of the package does that).
set -uo pipefail
KEY=PREMIUM_CONTACT_URL
VALUE=https://t.me/olimlaruz_admin
CHECK=0
if [ "${1:-}" = "--check" ]; then CHECK=1; shift; fi
ENV_FILE=${1:-/opt/olimlar-uz/.env}

SUDO=""
if [ ! -r "$ENV_FILE" ] || { [ "$CHECK" = 0 ] && [ ! -w "$ENV_FILE" ]; }; then SUDO="sudo -n"; fi
if ! $SUDO test -f "$ENV_FILE"; then echo "XATO: $ENV_FILE topilmadi"; exit 1; fi

CURRENT=$($SUDO grep -E "^${KEY}=" "$ENV_FILE" | tail -1)
if [ -n "$CURRENT" ]; then
  echo "mavjud, o'zgartirilmadi: $CURRENT"
  [ "$CURRENT" = "${KEY}=${VALUE}" ] || echo "  (paketdagi qiymat boshqa: ${VALUE})"
  exit 0
fi
if [ "$CHECK" = 1 ]; then
  echo "yo'q: ${KEY} — qo'shiladigan qator: ${KEY}=${VALUE}"
  exit 0
fi
BACKUP="${ENV_FILE}.bak-premium-$(date +%Y%m%d-%H%M%S)"
$SUDO cp -p "$ENV_FILE" "$BACKUP" || { echo "XATO: zaxira nusxa olinmadi"; exit 1; }
# Make sure the file ends with a newline before appending.
if [ -n "$($SUDO tail -c1 "$ENV_FILE")" ]; then echo | $SUDO tee -a "$ENV_FILE" >/dev/null; fi
echo "${KEY}=${VALUE}" | $SUDO tee -a "$ENV_FILE" >/dev/null
echo "qo'shildi: $($SUDO grep -E "^${KEY}=" "$ENV_FILE" | tail -1)"
echo "zaxira: $BACKUP"
