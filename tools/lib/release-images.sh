# The online bootstrap and offline builders must use the same image references.
arch_image='docker.io/library/archlinux@sha256:5b987b0196907ea97dd10e7b48e7d403c35c0389986da015aa86cf8d0b058084'
compatibility_image=localhost/redunar-build-glibc-2.36:bookworm

require_arch_image() {
  local status
  if podman image exists "$arch_image"; then
    return 0
  else
    status=$?
  fi
  if (( status == 1 )); then
    printf 'Missing Arch package image %s. Run tools/bootstrap-release-images.sh with network access before qualification.\n' "$arch_image" >&2
  else
    printf 'Could not check the local Arch package image (Podman status %d).\n' "$status" >&2
  fi
  return "$status"
}
