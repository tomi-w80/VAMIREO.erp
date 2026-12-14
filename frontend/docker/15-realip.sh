#!/bin/sh
# Vertrauenswürdige Reverse Proxys für die echte Client-Adresse (nginx real_ip).
# TRUSTED_PROXIES: Leerzeichen- oder kommagetrennte IP-Adressen/Netze, z. B. "192.168.10.5".
# Leer = keinem Proxy vertrauen; dann gilt die Adresse der direkten Verbindung.
set -eu
OUT=/etc/nginx/conf.d/00-realip.conf
echo "# erzeugt von 15-realip.sh – nicht bearbeiten" > "$OUT"
LIST=$(printf '%s' "${TRUSTED_PROXIES:-}" | tr ',' ' ')
COUNT=0
for entry in $LIST; do
  case "$entry" in
    *[!0-9A-Fa-f:./]*|"") echo "15-realip.sh: ungültiger Eintrag in TRUSTED_PROXIES: $entry" >&2; exit 1 ;;
  esac
  echo "set_real_ip_from $entry;" >> "$OUT"
  COUNT=$((COUNT + 1))
done
if [ "$COUNT" -gt 0 ]; then
  echo "real_ip_header X-Forwarded-For;" >> "$OUT"
  echo "real_ip_recursive on;" >> "$OUT"
  echo "15-realip.sh: $COUNT vertrauenswürdige(r) Proxy(s) konfiguriert"
fi
