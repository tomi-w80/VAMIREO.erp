#!/usr/bin/env bash
# Probelauf mit Demodaten: Installation, Sicherung, Neuinstallation mit erstem Konto,
# Startprüfung bei fehlerhafter .env, Wiederherstellung und Update – alles über die
# Betriebsskripte in scripts/ (HL-507).
#
#   e2e/betrieb/probelauf.sh
#
# Voraussetzungen: Abbilder vamireo-erp-api und vamireo-erp-proxy sind gebaut, es läuft noch
# keine Instanz. Ziel ist der Teststapel (compose.test.yaml, Port 8091). Nur synthetische Daten
# (seed-demo); das Protokoll enthält nur Zahlen.
# Befehle in einfachen Anführungszeichen laufen bewusst erst im Container:
# shellcheck disable=SC2016
set -euo pipefail
cd "$(dirname "$0")/../.."
HERE=e2e/betrieb

export ERP_COMPOSE_FILES="compose.yaml compose.test.yaml" ERP_BUILD=0 ERP_SERVICES="db api proxy"
export ERP_BACKUP_DIR="${ERP_BACKUP_DIR:-$PWD/backups}"
ENV_FILE="${ERP_ENV_FILE:-.env}"
URL=http://127.0.0.1:8091
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
WORK="$(mktemp -d)"
T=(docker compose -f compose.yaml -f compose.test.yaml --env-file "$ENV_FILE")
trap 'rm -rf "$WORK"' EXIT

step() { printf '\n==> %s\n' "$*"; }
fail() { printf 'FEHLER: %s\n' "$*" >&2; exit 1; }
timed() {  # Bezeichnung Befehl … – misst die Dauer für die Zusammenfassung (TA-B06)
  local label="$1" start=$SECONDS; shift
  "$@"
  printf '| %s | %s s |\n' "$label" "$((SECONDS - start))" >> "$WORK/dauer.md"
}

step "Installieren und mit Demodaten befüllen"
timed "Installation" scripts/install --url "$URL"
"${T[@]}" exec -T -e LH_ENVIRONMENT=development api python -m app.cli seed-demo > /dev/null
"${T[@]}" exec -T api python - anlegen < "$HERE/probelauf.py"

step "Sicherung (HL-507)"
timed "Sicherung" scripts/backup
# shellcheck disable=SC2012  # Dateinamen erzeugt scripts/backup selbst
backup="$(ls -t "$ERP_BACKUP_DIR"/*.tar.gpg | head -1)"

step "Neuinstallation ohne Daten mit erstem Konto"
scripts/uninstall --alles --ja
scripts/install --url "$URL"
timed "Erstes Konto" scripts/create-admin probe.admin --name "Probe Administration" > /dev/null
[ "$("${T[@]}" exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "SELECT count(*) FROM users"')" = 1 ] \
  || fail "Leere Installation hat nicht genau ein Konto."

step "Startprüfung meldet Fehler in .env verständlich (HL-507)"
cp "$ENV_FILE" "$WORK/env.richtig"
# Falsches Datenbank-Passwort: Die Datenbank behält das Passwort vom ersten Start
sed -i 's/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=probelaufFalsch4711/' "$ENV_FILE"
if scripts/install > "$WORK/start.log" 2>&1; then
  fail "Installation mit falschem Datenbank-Passwort wurde nicht abgebrochen."
fi
grep -q "lehnt das Passwort aus .env ab" "$WORK/start.log" \
  || { cat "$WORK/start.log"; fail "Keine verständliche Meldung zum Datenbank-Passwort."; }
! grep -q "probelaufFalsch4711" "$WORK/start.log" || fail "Passwort erscheint in der Ausgabe."
# Unerlaubter Auswahlwert
cp "$WORK/env.richtig" "$ENV_FILE"
sed -i 's/^LH_MAIL=.*/LH_MAIL=enable/' "$ENV_FILE"
if scripts/install > "$WORK/start.log" 2>&1; then
  fail "Installation mit LH_MAIL=enable wurde nicht abgebrochen."
fi
grep -q 'LH_MAIL: „enable“ ist nicht erlaubt' "$WORK/start.log" \
  || { cat "$WORK/start.log"; fail "Keine verständliche Meldung zu LH_MAIL."; }
cp "$WORK/env.richtig" "$ENV_FILE"
scripts/install > /dev/null

step "Wiederherstellung"
timed "Wiederherstellung" scripts/restore "$backup" --ja
"${T[@]}" exec -T api python - pruefen < "$HERE/probelauf.py"

step "ERP-Daten entfernen, Einstellungen behalten (Nr. 83)"
sql() { "${T[@]}" exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -tA -c \"$1\""; }
artikel="$(sql "SELECT count(*) FROM erp_items")"
[ "$artikel" -gt 0 ] || fail "Vor dem Entfernen keine Artikel vorhanden."
if printf 'nein\n' | scripts/fachdaten-entfernen > "$WORK/fachdaten.log" 2>&1; then
  cat "$WORK/fachdaten.log"; fail "Falsche Eingabe hat nicht abgebrochen."
fi
[ "$(sql "SELECT count(*) FROM erp_items")" = "$artikel" ] || fail "Abbruch hat trotzdem Daten gelöscht."
sicherungen="$(find "$ERP_BACKUP_DIR" -name '*.tar.gpg' | wc -l)"
if ! printf 'LÖSCHEN\n' | scripts/fachdaten-entfernen > "$WORK/fachdaten.log" 2>&1; then
  cat "$WORK/fachdaten.log"; fail "ERP-Daten entfernen ist gescheitert."
fi
[ "$(find "$ERP_BACKUP_DIR" -name '*.tar.gpg' | wc -l)" -gt "$sicherungen" ] || fail "Keine Sicherung vor dem Entfernen."
for t in erp_items erp_partners erp_warehouses erp_stock_movements erp_invoices; do
  [ "$(sql "SELECT count(*) FROM $t")" = 0 ] || fail "$t ist nach dem Entfernen nicht leer."
done
[ "$(sql "SELECT count(*) FROM users WHERE username IN ('demo.admin','erik.erp','lisa.lager')")" = 0 ] \
  || fail "Demokonten sind noch vorhanden."
[ "$(sql "SELECT count(*) FROM erp_units")" -gt 0 ] || fail "Katalog Einheiten wurde mit gelöscht."
[ "$(sql "SELECT count(*) FROM audit_events WHERE action = 'fachdaten.removed'")" = 1 ] \
  || fail "Kein Eintrag fachdaten.removed im Audit-Protokoll."

step "Update legt neue Dateien für die Container lesbar an"
# lib.sh setzt umask 077; scripts/update muss den neuen Stand trotzdem für die Container lesbar
# anlegen. Geprüft mit einem Update auf einen eigens angelegten Stand, in dem sich eine ausführbare
# und eine normale Datei ändern. Nur in der CI, weil dafür vorübergehend ein Commit und ein Tag
# entstehen und die Arbeitskopie sauber sein muss.
if [ "${CI:-}" = true ]; then
  alt="$(git rev-parse HEAD)"
  tag=v99.0.0-probelauf
  idx="$WORK/index"
  GIT_INDEX_FILE="$idx" git read-tree HEAD
  for f in backend/docker-entrypoint.sh README.md; do
    blob="$( { cat "$f"; echo "# Probelauf Update"; } | git hash-object -w --stdin)"
    GIT_INDEX_FILE="$idx" git update-index --cacheinfo "$(git ls-files -s "$f" | cut -d' ' -f1),$blob,$f"
  done
  neu="$(GIT_AUTHOR_NAME=Probelauf GIT_AUTHOR_EMAIL=probelauf@example.invalid \
    GIT_COMMITTER_NAME=Probelauf GIT_COMMITTER_EMAIL=probelauf@example.invalid \
    git commit-tree "$(GIT_INDEX_FILE="$idx" git write-tree)" -p "$alt" -m "Probelauf: Update")"
  git tag "$tag" "$neu"
  if ! scripts/update "$tag" --ohne-sicherung > "$WORK/update.log" 2>&1; then
    cat "$WORK/update.log"; fail "Update auf einen neuen Stand ist gescheitert."
  fi
  rechte="$(stat -c '%a' backend/docker-entrypoint.sh README.md | tr '\n' ' ')"
  git checkout --quiet "$alt"
  git tag -d "$tag" > /dev/null
  [ "$rechte" = "755 644 " ] || fail "Update legt Dateien mit den Rechten $rechte an (erwartet: 755 644)."
else
  echo "übersprungen – nur in der CI"
fi

{
  echo "### Probelauf Installation, Sicherung und Wiederherstellung"
  echo
  echo "| Schritt | Dauer |"
  echo "|---|---|"
  cat "$WORK/dauer.md"
  echo
  echo "Sicherung: $(du -h "$backup" | cut -f1)"
} | tee -a "$SUMMARY"
step "Probelauf ohne Fehler beendet."
