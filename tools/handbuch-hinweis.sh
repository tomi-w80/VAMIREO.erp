#!/usr/bin/env bash
# Hinweis nach TA-H03: Wurden Seiten oder Menüpunkte der Oberfläche geändert, das Handbuch aber
# nicht, meldet die CI eine Warnung. Sie bricht nichts ab – reine Textkorrekturen oder interne
# Umbauten brauchen keine Handbuchänderung.
#
#   tools/handbuch-hinweis.sh <basis-commit> [<ziel-commit>]
set -euo pipefail

base="${1:?Basis-Commit fehlt}"
head="${2:-HEAD}"

changed=$(git diff --name-only "$base" "$head")

ui=$(printf '%s\n' "$changed" | grep -E '^frontend/src/(App\.tsx|components/.*\.tsx)$' \
  | grep -vE '\.test\.tsx$' || true)
book=$(printf '%s\n' "$changed" | grep -E '^docs/(BENUTZERHANDBUCH|ADMINISTRATION)\.md$' || true)

if [ -n "$ui" ] && [ -z "$book" ]; then
  echo "::warning title=Handbuch (TA-H03)::Seiten oder Menüpunkte geändert, aber kein Handbuch. Bitte prüfen, ob docs/BENUTZERHANDBUCH.md oder docs/ADMINISTRATION.md ergänzt werden muss."
  printf '%s\n' "$ui" | sed 's/^/  geändert: /'
  exit 0
fi
echo "Handbuch-Hinweis (TA-H03): nichts zu melden."
