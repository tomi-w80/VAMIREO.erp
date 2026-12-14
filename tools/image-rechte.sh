#!/usr/bin/env bash
# Prüft, ob der Benutzer in den Containern die Programmdateien lesen darf (0.5.3).
# Die CI baut die Images vorher aus einer Arbeitskopie, die nur für den Eigentümer lesbar ist –
# so wie nach einem git checkout mit umask 077 (scripts/update bis 0.5.2).
#
#   tools/image-rechte.sh     Images vamireo-erp-api und vamireo-erp-proxy müssen gebaut sein
set -euo pipefail

fehler=0
pruefe() {  # Image Pfade … – jede Datei lesbar für alle, jedes Verzeichnis lesbar und betretbar
  local image="$1"; shift
  local befund
  befund="$(docker run --rm --entrypoint sh "$image" -c \
    'find "$@" \( -type f ! -perm -004 \) -o \( -type d ! -perm -005 \)' sh "$@")"
  if [ -n "$befund" ]; then
    printf 'FEHLER %s – nicht lesbar für den Container-Benutzer:\n%s\n' "$image" "$befund" >&2
    fehler=1
  else
    printf 'OK %s\n' "$image"
  fi
}

pruefe vamireo-erp-api /app /VERSION /CHANGELOG.md
pruefe vamireo-erp-proxy /usr/share/nginx/html /etc/nginx/conf.d /etc/nginx/vamireo /docker-entrypoint.d

# Startskript der API: ausführbar für den Benutzer app (im Image als USER gesetzt)
if docker run --rm --entrypoint sh vamireo-erp-api -c 'test -x ./docker-entrypoint.sh && test -r ./docker-entrypoint.sh'; then
  echo "OK vamireo-erp-api docker-entrypoint.sh ausführbar"
else
  echo "FEHLER vamireo-erp-api: docker-entrypoint.sh ist für den Benutzer app nicht ausführbar" >&2
  fehler=1
fi
exit "$fehler"
