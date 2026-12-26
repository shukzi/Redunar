# Keep the signed package list independent of the files supplied for signing.
release_packages=(
  redunar-app-linux-amd64.deb
  redunar-app-linux-opensuse-x86_64.rpm
  redunar-app-linux-x86_64.pkg.tar.zst
  redunar-app-linux-x86_64.rpm
  redunar-app-linux-x86_64.tar.gz
)

write_package_checksums() (
  cd -- "$1" || exit 1
  for package in "${release_packages[@]}"; do
    sha256sum "$package" >"$package.sha256" || exit 1
  done
)

# A missing pair must fail even when every remaining checksum is valid.
release_manifest() (
  cd -- "$1" || exit 1
  shopt -s dotglob nullglob
  local files=()
  for file in *; do
    case "$file" in
      redunar-app-linux-*|*.rpm|*.deb|*.pkg.tar.zst|*.tar.gz|*.sha256) files+=("$file") ;;
    esac
  done
  if (( ${#files[@]} != 2 * ${#release_packages[@]} )); then
    echo 'Expected exactly five packages and their five checksum files.' >&2
    exit 1
  fi
  for file in "${files[@]}" VERSION; do
    if [[ ! -f "$file" || -L "$file" || ! -s "$file" ]]; then
      printf 'Expected a nonempty regular file for %s.\n' "$file" >&2
      exit 1
    fi
  done
  for package in "${release_packages[@]}"; do
    # Compare the complete record, including the filename, before signing.
    record=$(sha256sum "$package") || exit 1
    if ! cmp -s "$package.sha256" - <<<"$record"; then
      printf 'Checksum mismatch for %s.\n' "$package" >&2
      exit 1
    fi
    printf '%s\n' "$record"
  done
  sha256sum VERSION
)

# Resolve both lightweight and annotated tags against the current remote.
check_release_tag() {
  local tag=$1 commit=$2 refs target
  refs=$(git ls-remote --exit-code origin "refs/tags/$tag" "refs/tags/$tag^{}") || return 1
  target=$(awk -v ref="refs/tags/$tag" '
    $2 == ref { direct = $1 }
    $2 == ref "^{}" { peeled = $1 }
    END { print peeled ? peeled : direct }
  ' <<<"$refs")
  if [[ -z "$target" || "$target" != "$commit" ]]; then
    echo 'The release tag no longer points to the qualified commit.' >&2
    return 1
  fi
}

# Compare with the qualification job output, which travels separately from
# the downloaded candidate. Verify the manifest again before uploading.
check_qualified_assets() (
  local directory=$1 expected=$2 digest
  cd -- "$directory" || exit 1
  digest=$(sha256sum SHA256SUMS) || exit 1
  if [[ "${digest%% *}" != "$expected" ]]; then
    echo 'The release manifest differs from the qualified manifest.' >&2
    exit 1
  fi
  release_manifest . | cmp - SHA256SUMS
)

# Copy only the inspected payload. The temporary signing key, test signature
# and installer fixture must never travel with the unsigned candidate.
retain_qualified_assets() (
  local source_dir=$1 destination=$2 expected=$3 package
  check_qualified_assets "$source_dir" "$expected" || exit 1
  mkdir -- "$destination" || exit 1
  for package in "${release_packages[@]}"; do
    cp -- "$source_dir/$package" "$source_dir/$package.sha256" "$destination/" || exit 1
  done
  cp -- "$source_dir/VERSION" "$source_dir/SHA256SUMS" "$destination/" || exit 1
  check_qualified_assets "$destination" "$expected" || exit 1
  # Keep the qualification digest outside the artifact uploaded for signing.
  set -C
  printf '%s\n' "$expected" >"$destination.sha256"
)

# Every packager must read the same files as the compatibility build. Verify
# the copy, then stage from it even if the working checkout changes later.
freeze_package_source() {
  local checkout=$1 destination=$2 manifest=$3
  python3 "$checkout/tools/source-snapshot.py" "$checkout" "$destination" "$destination.json" || return 1
  if ! cmp -s "$manifest" "$destination.json"; then
    echo 'Package inputs differ from the compatibility build.' >&2
    return 1
  fi
}
