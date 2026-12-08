#!/bin/bash
# Deploy step for feat/premium-tariffs: write the revision date of the offer and the
# refund policy into .env. /oferta and /tolovni-qaytarish show it as
# "Oxirgi yangilanish: 2026-yil 1-dekabr".
#
#   bash legal_revision_env.sh 2026-12-01                 # /opt/olimlar-uz/.env
#   bash legal_revision_env.sh 2026-12-01 /path/to/.env
#   bash legal_revision_env.sh --check [.env]             # read-only: show the current line
#
# Unlike PREMIUM_CONTACT_URL this key IS replaced when it exists: every new edition
# of the texts gets its own date. .env is backed up next to itself first. The app
# reads the value at start, so restart the service after this step.
set -uo pipefail
KEY=LEGAL_REVISION_DATE
if [ "${1:-}" = "--check" ]; then
  ENV_FILE=${2:-/opt/olimlar-uz/.env}; SUDO=""; [ -r "$ENV_FILE" ] || SUDO="sudo -n"
  $SUDO test -f "$ENV_FILE" || { echo "XATO: $ENV_FILE topilmadi"; exit 1; }
  CURRENT=$($SUDO grep -E "^${KEY}=" "$ENV_FILE" | tail -1)
  if [ -n "$CURRENT" ]; then echo "$CURRENT"; else echo "yo'q: ${KEY}"; fi
  exit 0
fi
DATE=${1:-}
ENV_FILE=${2:-/opt/olimlar-uz/.env}
if ! [[ "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || ! date -d "$DATE" >/dev/null 2>&1; then
  echo "XATO: sana YYYY-MM-DD ko'rinishida bo'lishi kerak (masalan 2026-12-01)"; exit 1
fi
SUDO=""
if [ ! -r "$ENV_FILE" ] || [ ! -w "$ENV_FILE" ]; then SUDO="sudo -n"; fi
$SUDO test -f "$ENV_FILE" || { echo "XATO: $ENV_FILE topilmadi"; exit 1; }
CURRENT=$($SUDO grep -E "^${KEY}=" "$ENV_FILE" | tail -1)
if [ "$CURRENT" = "${KEY}=${DATE}" ]; then echo "mavjud, o'zgarmadi: $CURRENT"; exit 0; fi
BACKUP="${ENV_FILE}.bak-legal-$(date +%Y%m%d-%H%M%S)-$$"
$SUDO cp -p "$ENV_FILE" "$BACKUP" || { echo "XATO: zaxira nusxa olinmadi"; exit 1; }
if [ -n "$CURRENT" ]; then
  $SUDO sed -i "s|^${KEY}=.*|${KEY}=${DATE}|" "$ENV_FILE"
  echo "almashtirildi: $CURRENT -> ${KEY}=${DATE}"
else
  # Make sure the file ends with a newline before appending.
  if [ -n "$($SUDO tail -c1 "$ENV_FILE")" ]; then echo | $SUDO tee -a "$ENV_FILE" >/dev/null; fi
  echo "${KEY}=${DATE}" | $SUDO tee -a "$ENV_FILE" >/dev/null
  echo "qo'shildi: ${KEY}=${DATE}"
fi
echo "zaxira: $BACKUP"
