#!/bin/sh
# Esegue tutti i file di test in parallelo. Esce con errore se uno fallisce.
cd "$(dirname "$0")" || exit 1
logs=$(mktemp -d); pids=""; bad=0
for f in tests/test_*.py; do
  m=$(basename "$f" .py)
  .venv/bin/python -m unittest "tests.$m" >"$logs/$m" 2>&1 & pids="$pids $!:$m"
done
for p in $pids; do
  if wait "${p%%:*}"; then echo "ok   ${p#*:} $(grep '^Ran' "$logs/${p#*:}")"
  else bad=1; echo "FAIL ${p#*:}"; cat "$logs/${p#*:}"; fi
done
rm -r "$logs"; exit $bad
