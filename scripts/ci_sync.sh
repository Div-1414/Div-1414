#!/usr/bin/env bash
# GitHub Actions only. Each retry uses the latest main and regenerates the data.
# No force push, no reuse of stale generated output, no mutation of a user's clone.
set -euo pipefail
if [[ "${GITHUB_ACTIONS:-}" != "true" ]]; then
  echo "This script is for the disposable GitHub Actions checkout only." >&2
  exit 1
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
attempts=4
for (( attempt=1; attempt<=attempts; attempt++ )); do
  echo "Profile generation attempt $attempt/$attempts"
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
  base="$(git rev-parse refs/remotes/origin/main)"
  git switch --detach "$base"
  # An in-flight push may change the tests/generator; validate the actual new base.
  python -m pip install --disable-pip-version-check -r requirements.txt
  python -m unittest tests.test_profile_automation -q
  python scripts/generate_readme.py
  python scripts/generate_readme.py --validate-only
  git add -- README.md assets/
  if git diff --cached --quiet; then
    git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
    if [[ "$(git rev-parse refs/remotes/origin/main)" == "$base" ]]; then
      echo "No meaningful generated changes on latest main."
      exit 0
    fi
    echo "Main advanced during generation. Regenerating from its latest tip."
  else
    git commit -m "chore: update profile README and analytics assets [skip ci]"
    if git push origin HEAD:refs/heads/main; then
      echo "Generated README and assets published."
      exit 0
    fi
    # Only retry for a genuinely advanced branch; authentication and other
    # non-race failures should fail visibly instead of looping blindly.
    git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
    if [[ "$(git rev-parse refs/remotes/origin/main)" == "$base" ]]; then
      echo "Push failed without a concurrent main update; inspect permissions/network." >&2
      exit 1
    fi
    echo "Main advanced before push. Discarding this disposable generated commit and regenerating."
  fi
  if (( attempt < attempts )); then sleep "$((attempt*2))"; fi
done
echo "Main kept advancing during generation; rerun the workflow once it settles." >&2
exit 1
