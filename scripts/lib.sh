# Gemeinsame Hilfsfunktionen der Betriebsskripte von VAMIREO.erp (HL-507, TA-B05/B06).
# Wird von den Skripten in scripts/ eingebunden, nicht direkt aufgerufen.
#
# Umgebungsvariablen (alle optional):
#   ERP_ENV_FILE                 Konfiguration (Standard: .env im Wurzelverzeichnis)
#   ERP_COMPOSE_FILES            Compose-Dateien, durch Leerzeichen getrennt (Standard: compose.yaml)
#   ERP_BACKUP_PASSPHRASE_FILE   Passphrase für Sicherungen und Übergabedatei
#                                 (Standard: secrets/backup-passphrase)
#   ERP_KERBEROS_KEYTAB          Keytab der Windows-Anmeldung (Standard: secrets/kerberos.keytab)
#   ERP_BUILD                    0 = Abbilder nicht bauen (bereits gebaut oder geladen)
#   ERP_WAIT_TIMEOUT             Sekunden für den Start aller Dienste (Standard: 600)
#   ERP_SERVICES                 nur diese Dienste starten, durch Leerzeichen getrennt
#                                 (Standard: alle; Tests z. B. "db api proxy")

set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
ENV_FILE="${ERP_ENV_FILE:-$ROOT/.env}"
PASSPHRASE_FILE="${ERP_BACKUP_PASSPHRASE_FILE:-$ROOT/secrets/backup-passphrase}"
# shellcheck disable=SC2034  # genutzt von den einbindenden Skripten
WAIT_TIMEOUT="${ERP_WAIT_TIMEOUT:-600}"
read -r -a COMPOSE_FILES <<< "${ERP_COMPOSE_FILES:-compose.yaml}"
# shellcheck disable=SC2034  # wird in den Skripten verwendet
read -r -a SERVICES <<< "${ERP_SERVICES:-}"

info() { printf '==> %s\n' "$*"; }
warn() { printf 'Hinweis: %s\n' "$*" >&2; }
die() { printf 'Fehler: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Programm '$1' fehlt (${2:-bitte installieren})."; }

# Keytab der Windows-Anmeldung (HL-403): Docker-Secret aus secrets/kerberos.keytab. Die IT legt
# sie dort ab; eine leere Datei heißt „nicht eingerichtet“. Lesbar (0644), damit der Container-
# Benutzer sie lesen kann; geschützt ist sie über das Verzeichnis secrets/ (0700).
KEYTAB_FILE="${ERP_KERBEROS_KEYTAB:-$ROOT/secrets/kerberos.keytab}"
ensure_keytab() {
  [ -e "$KEYTAB_FILE" ] && return 0
  mkdir -p "$(dirname "$KEYTAB_FILE")"
  : > "$KEYTAB_FILE"
  chmod 644 "$KEYTAB_FILE"
}

compose() {
  local args=() f
  ensure_keytab
  for f in "${COMPOSE_FILES[@]}"; do args+=(-f "$f"); done
  docker compose "${args[@]}" --env-file "$ENV_FILE" "$@"
}

build_flag() { [ "${ERP_BUILD:-1}" = "0" ] && echo "--no-build" || echo "--build"; }

# Startprüfung vor dem Start der Dienste (HL-507): Konfiguration und Datenbank-Passwort mit
# verständlicher Meldung prüfen, statt dass die API mit einem Traceback nicht hochkommt.
# Setzt gebaute Abbilder voraus; startet dafür nur den Dienst db.
startpruefung() {
  info "Konfiguration prüfen ..."
  compose run --rm --no-deps -T --entrypoint python api -m app.startpruefung konfiguration \
    || die "Die Konfiguration in $ENV_FILE ist fehlerhaft (siehe oben). Nichts wurde gestartet."
  compose up -d --no-build --wait --wait-timeout "$WAIT_TIMEOUT" db
  info "Anmeldung an der Datenbank prüfen ..."
  compose run --rm --no-deps -T --entrypoint python api -m app.startpruefung datenbank \
    || die "Die Datenbank ist nicht nutzbar (siehe oben). Die übrigen Dienste wurden nicht gestartet."
}

require_env() { [ -f "$ENV_FILE" ] || die "$ENV_FILE fehlt – zuerst scripts/install ausführen."; }

# Datenbankbefehl im Container db mit dessen Zugangsdaten (keine Passwörter auf dem Host nötig)
db_sql() { compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "$1"' sh "$1"; }

# Temporäres Arbeitsverzeichnis (nur für den Eigentümer) und eigenes GnuPG-Verzeichnis,
# damit der Schlüsselbund der Person auf dem Server unberührt bleibt. Beides wird beim Ende gelöscht.
WORK=""
make_work() {
  WORK="$(mktemp -d "${TMPDIR:-/tmp}/vamireo-erp.XXXXXX")"
  export GNUPGHOME="$WORK/.gnupg"
  mkdir -m 700 "$GNUPGHOME"
  trap 'rm -rf "$WORK"' EXIT
}

require_passphrase() {
  [ -s "$PASSPHRASE_FILE" ] || die "Passphrase-Datei $PASSPHRASE_FILE fehlt oder ist leer."
}

# Verschlüsselt stdin nach $1 (AES-256, Passphrase aus Datei, Integritätsschutz durch GnuPG).
encrypt_to() {
  gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-file "$PASSPHRASE_FILE" \
    --symmetric --cipher-algo AES256 --s2k-digest-algo SHA512 --s2k-mode 3 \
    --s2k-count 65011712 --compress-algo none --output "$1"
}

# Entschlüsselt $1 nach stdout; bricht bei falscher Passphrase oder verändertem Inhalt ab.
decrypt_from() {
  gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$PASSPHRASE_FILE" --decrypt "$1"
}

# Prüft vorab, ob sich die Datei mit der Passphrase vollständig entschlüsseln lässt.
check_decrypt() {
  decrypt_from "$1" > /dev/null 2>&1 \
    || die "$1 lässt sich nicht entschlüsseln – falsche Passphrase-Datei ($PASSPHRASE_FILE) oder Datei beschädigt."
}

write_checksum() { (cd "$(dirname "$1")" && sha256sum "$(basename "$1")" > "$(basename "$1").sha256"); }

verify_checksum() {
  if [ -f "$1.sha256" ]; then
    (cd "$(dirname "$1")" && sha256sum --quiet -c "$(basename "$1").sha256") \
      || die "Prüfsumme von $1 stimmt nicht – Datei beschädigt oder verändert."
  else
    warn "keine Prüfsummendatei $1.sha256 – Integrität prüft GnuPG beim Entschlüsseln."
  fi
}

confirm() {  # confirm "Text" "WORT"
  local answer
  printf '%s\nZum Bestätigen "%s" eingeben: ' "$1" "$2"
  read -r answer || true
  [ "$answer" = "$2" ] || die "abgebrochen."
}

api_version() {
  compose exec -T api python -c "from app import __version__; print(__version__)"
}
