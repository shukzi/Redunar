#!/usr/bin/env bash
# Prepare unsigned packages before any signing or GitHub publication.
set -euo pipefail
workspace_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$workspace_root"
tag=${1:-}
if [[ ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  printf '%s\n' 'usage: tools/prepare-release.sh vMAJOR.MINOR.PATCH' >&2; exit 2
fi
if [[ -n $(git status --porcelain) ]]; then
  printf '%s\n' 'Release candidates require a clean, committed source tree.' >&2; exit 1
fi
commit=$(git rev-parse HEAD)
if [[ $(git rev-parse "refs/tags/$tag^{commit}") != "$commit" ]]; then
  printf '%s\n' 'The release tag must point to the checked-out commit.' >&2; exit 1
fi
assets="$workspace_root/.redunar-build/candidates/$tag-$commit"
if [[ -e "$assets" || -e "$assets.sha256" ]]; then
  printf '%s\n' 'This candidate already exists; retain it and use a new candidate commit/version.' >&2; exit 1
fi
mkdir -p "$workspace_root/.redunar-build"
exec 8>"$workspace_root/.redunar-build/candidate.lock"
flock -n 8 || { printf '%s\n' 'Another release candidate is being prepared.' >&2; exit 1; }
tools/check-release-inputs.sh "$tag"
mkdir -p "$(dirname -- "$assets")" .redunar-build/reports
# A temporary edit could enter the compatibility snapshot and then be reverted
# before the final clean-tree check. Compare the actual build inputs as well.
expected_source=$(mktemp ".redunar-build/reports/$tag-$commit.XXXXXX.source.json")
python3 tools/source-snapshot.py --manifest-only "$workspace_root" "$expected_source"
complete=0
trap 'if [[ $complete == 0 && -d "$assets" ]]; then printf "%s\n" "INCOMPLETE candidate: $assets" >&2; fi' EXIT
tools/validate.sh release "$assets"
if ! cmp -s "$expected_source" "$assets/source-manifest.json"; then
  echo 'The compatibility build source differs from the release checkout.' >&2
  exit 1
fi
source tools/lib/release-assets.sh
check_qualified_assets "$assets" "$(cat "$assets.sha256")"
test "$(cat "$assets/VERSION")" = "${tag#v}"
if [[ $(git rev-parse HEAD) != "$commit" || -n $(git status --porcelain) ]]; then
  printf '%s\n' 'Source changed during qualification; candidate is incomplete.' >&2; exit 1
fi
printf '%s\n' "$commit" >"$assets/SOURCE_COMMIT"
printf '%s\n' "$tag" >"$assets/RELEASE_TAG"
complete=1
printf 'Unsigned candidate ready: %s\n' "$assets"
