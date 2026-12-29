#!/usr/bin/env bash
# ./run.sh [build.py options]   Build facts, then colors, then an unreviewed page. Push.
# ./run.sh review FILE          Check Claude's review, build the reviewed page. Push.
# Exit 0 = pushed. 1 = facts refused, nothing pushed. 2 = push failed. 3 = facts pushed, colors failed. 4 = review rejected.
set -uo pipefail
cd "$(dirname "$0")"
push() {
  git add docs log
  git commit -qm "$1 $(TZ=America/Los_Angeles date '+%Y-%m-%d %H:%M')" -- docs log || { echo "RESULT: COMMIT FAILED."; exit 2; }
  for i in 1 2 3; do
    git push -q origin HEAD:main && return 0
    git fetch -q origin main && git rebase -q -X theirs origin/main; sleep 3
  done
  echo "RESULT: PUSH FAILED."; exit 2
}
if [ "${1:-}" = review ]; then
  python3 -m unittest -q tests.test_rules && python3 judge.py page "$2" || { echo "RESULT: REVIEW REJECTED. Fix the review and try again."; exit 4; }
  push "Review"; echo "RESULT: REVIEW PUSHED."; exit 0
fi
if ! python3 build.py docs/facts "$@"; then
  echo "First try failed. Trying again in ${RETRY_WAIT:-60} seconds."; sleep "${RETRY_WAIT:-60}"
  python3 build.py docs/facts "$@" || { echo "RESULT: FACTS REFUSED. Nothing was pushed."; exit 1; }
fi
if python3 -m unittest -q tests.test_rules && python3 judge.py colors && python3 judge.py page; then
  push "Conditions"; echo "RESULT: PUSHED. REVIEW NEEDED."
else
  git checkout -q -- docs/index.html docs/colors.json log 2>/dev/null
  push "Facts only"; echo "RESULT: FACTS PUSHED. COLORS FAILED."; exit 3
fi
