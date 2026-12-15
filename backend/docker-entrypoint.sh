#!/bin/sh
set -eu
# Verständliche Meldung bei fehlerhafter .env statt eines Tracebacks (HL-507)
python -m app.startpruefung konfiguration
echo "Datenbankmigration wird ausgeführt ..."
alembic upgrade head
exec "$@"
