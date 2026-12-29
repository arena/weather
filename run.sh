#!/usr/bin/env bash
# Build the page and push it to main. Extra arguments go to build.py.
# Exit 0 = pushed. Exit 1 = build refused, nothing pushed. Exit 2 = built, but the push failed.
set -uo pipefail
cd "$(dirname "$0")"
if ! python3 build.py docs/facts "$@"; then
  echo "First try failed. Trying again in ${RETRY_WAIT:-60} seconds."; sleep "${RETRY_WAIT:-60}"
  python3 build.py docs/facts "$@" || { echo "RESULT: BUILD REFUSED. Nothing was pushed."; exit 1; }
fi
git add docs
git commit -qm "Conditions $(TZ=America/Los_Angeles date '+%Y-%m-%d %H:%M')" -- docs || { echo "RESULT: COMMIT FAILED."; exit 2; }
for i in 1 2 3; do
  git push -q origin HEAD:main && { echo "RESULT: PUSHED."; exit 0; }
  git fetch -q origin main && git rebase -q -X theirs origin/main; sleep 3
done
echo "RESULT: PUSH FAILED."; exit 2
