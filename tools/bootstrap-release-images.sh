#!/usr/bin/env bash
# Explicit network setup for the compatibility build and native Arch packaging.
set -euo pipefail
workspace_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$workspace_root"
source tools/lib/release-images.sh

podman build --pull=always --network=host --tag "$compatibility_image" \
  --file packaging/build-images/glibc-2.36.Containerfile packaging/build-images
podman pull "$arch_image"
require_arch_image
