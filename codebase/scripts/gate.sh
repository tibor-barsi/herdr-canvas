#!/bin/bash
# Run pytest in its own systemd scope, capped at TASKS processes plus threads.
#
# Tests then cannot use up the task limit of the terminal they run in (which
# killed herdr and every pane in it, 2026-11-08). The fixed unit name lets only
# one run exist at a time: a second call fails at once with "unit already exists".
#
# Usage (in codebase/): scripts/gate.sh [pytest args]; no args = the commit gate.
# Without a -m of its own, the tests with wall-clock budgets (marker timing) run in a
# serial lane after the parallel run, never beside it (they failed under its load).
set -u
TASKS=${GATE_TASKS:-6000}
cd "$(dirname "$0")/.."
[ $# -eq 0 ] && set -- -q
scope() {
    exec systemd-run --user --scope --collect --quiet --unit=agent-canvas-gate \
        -p TasksMax="$TASKS" "$@"
}
# With a -m of its own, one run as asked (a bare -q once ran the e2e tests, 2026-11-11).
case " $* " in *" -m "*) scope uv run pytest "$@" ;; esac
# Exit 5 is "no tests selected": a lane the selection leaves empty is no failure.
# Each lane's results, failure text included, stay in test-results/gate-*.xml.
scope bash -c '
    uv run pytest -m "not e2e and not timing" --junitxml=test-results/gate-parallel.xml "$@"
    parallel=$?
    uv run pytest -m timing --junitxml=test-results/gate-timing.xml "$@" -n 0; serial=$?
    [ $parallel -eq 5 ] && [ $serial -eq 5 ] && exit 5
    for code in $parallel $serial; do [ $code -ne 0 ] && [ $code -ne 5 ] && exit $code; done
    exit 0
' gate "$@"
