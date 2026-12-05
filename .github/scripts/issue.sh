#!/usr/bin/env bash
# Hält GitHub-Issues zum täglichen Datenlauf aktuell (Mail an Beobachtende und an @tlorusso).
#   issue.sh fehler        Lauf gescheitert: Issue eröffnen oder kommentieren
#   issue.sh ok BERICHT    Lauf erfolgreich: Fehler-Issue schliessen; Warnungs-Issue aus BERICHT pflegen
# Kommentare (und damit Mails) nur bei neuen Punkten, sonst wird der Text still aktualisiert.
set -euo pipefail
LOG="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
HEUTE=$(date -u +%F)
CC="cc @tlorusso"
offen() { gh issue list --state open --search "\"$1\" in:title" --json number -q '.[].number'; }

if [ "$1" = fehler ]; then
  NR=$(offen "Datenlauf fehlgeschlagen" | head -1)
  if [ -n "$NR" ]; then gh issue comment "$NR" --body "Erneut fehlgeschlagen am $HEUTE: $LOG"
  else gh issue create --title "Datenlauf fehlgeschlagen $HEUTE" --body "$(printf 'Log: %s\n\n%s' "$LOG" "$CC")"; fi
  exit 0
fi

for NR in $(offen "Datenlauf fehlgeschlagen"); do gh issue close "$NR" --comment "Lauf wieder erfolgreich."; done

BERICHT="$2"
TITEL="Datenlauf: Warnungen"
NR=$(offen "$TITEL" | head -1)
if [ ! -s "$BERICHT" ]; then
  [ -z "$NR" ] || gh issue close "$NR" --comment "Keine Warnungen mehr ($HEUTE)."
  exit 0
fi
BODY=$(printf 'Der tägliche Datenlauf meldet am %s:\n\n%s\n\nLog: %s\nPrüfungen: pipeline/checks.py. Ausreisser sind oft echte Ereignisse.\n\n%s' \
  "$HEUTE" "$(cat "$BERICHT")" "$LOG" "$CC")
if [ -z "$NR" ]; then gh issue create --title "$TITEL" --body "$BODY"; exit 0; fi
NEU=$(gh issue view "$NR" --json body -q .body | grep -vxF -f - "$BERICHT" || true)
gh issue edit "$NR" --body "$BODY"
[ -z "$NEU" ] || gh issue comment "$NR" --body "$(printf 'Neue Warnungen:\n\n%s\n\nLog: %s' "$NEU" "$LOG")"
