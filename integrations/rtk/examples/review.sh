set -eu
git rev-parse --verify "${BASE:?Set BASE first}^{commit}"
git diff --stat "$BASE...HEAD"
git diff --cached --stat
git diff --stat
git status --short --untracked-files=all
