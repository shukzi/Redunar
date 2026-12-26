#!/usr/bin/env bash
set -euo pipefail

workspace_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$workspace_root"
source tools/lib/release-checks.sh
source tools/lib/release-images.sh
require_arch_image
export CARGO_NET_OFFLINE=true npm_config_offline=true
export CARGO_TARGET_DIR="$workspace_root/.redunar-build/checks/tauri"
mkdir -p "$workspace_root/target"
release_check_root=$(mktemp -d "${TMPDIR:-/tmp}/redunar-release.XXXXXX")
trap 'rm -rf -- "$release_check_root"' EXIT
export TMPDIR="$release_check_root"

test -x tools/run-tauri-vulkan-session-acceptance.sh
bash -n tools/run-tauri-vulkan-session-acceptance.sh
test -x tools/run-tauri-vulkan-replay-acceptance.sh
bash -n tools/run-tauri-vulkan-replay-acceptance.sh
test -x tools/run-tauri-release-local.sh
bash -n tools/run-tauri-release-local.sh
test -x tools/run-opengl-overlay-acceptance.sh
bash -n tools/run-opengl-overlay-acceptance.sh
test -x tools/run-opengl-replay-foundation.sh
bash -n tools/run-opengl-replay-foundation.sh
test -x tools/run-opengl-production-replay.sh
bash -n tools/run-opengl-production-replay.sh
bash -n tools/check-local-replay-codecs.sh
test -x tools/check-flatpak-replay-codecs.sh
bash -n tools/check-flatpak-replay-codecs.sh
bash -n tools/check-installed-tauri-runtime.sh
test -x install.sh
sh -n install.sh
test -x tools/build-linux-release.sh
# Compatibility compilation uses a snapshot; host Tauri tests need their own frontend.
npm --prefix output/tauri-redunar run build
bash -n tools/build-linux-release.sh
cargo deny --locked check licenses --hide-inclusion-graph -A license-not-encountered
cargo deny --manifest-path output/tauri-redunar/src-tauri/Cargo.toml \
  --config deny.toml --target x86_64-unknown-linux-gnu --locked \
  check licenses --hide-inclusion-graph -A license-not-encountered
test -x tools/build-tauri-deb.sh
bash -n tools/build-tauri-deb.sh
test -x tools/build-tauri-portable.sh
bash -n tools/build-tauri-portable.sh
test -x tools/build-tauri-arch-package.sh
bash -n tools/build-tauri-arch-package.sh
test -x tools/build-tauri-opensuse-rpm.sh
bash -n tools/build-tauri-opensuse-rpm.sh
test -x tools/sign-release-assets.sh
bash -n tools/sign-release-assets.sh
test -x tools/write-release-version.sh
bash -n tools/write-release-version.sh
test -x tools/build-install-assets.sh
bash -n tools/build-install-assets.sh
test -x tools/render-public-installer.sh
bash -n tools/render-public-installer.sh
test -x tools/test-installer.sh
bash -n tools/test-installer.sh
test -x tools/test-updater-rpm-flow.sh
bash -n tools/test-updater-rpm-flow.sh
test -x tools/test-updater-versioned-rpm.sh
bash -n tools/test-updater-versioned-rpm.sh
tools/test-installer.sh

tools/build-linux-release.sh
source tools/lib/release-paths.sh
lock_release_artifacts
verify_release_artifacts
tools/check-vulkan-layer-binding.sh "$workspace_root/.redunar-build/linux/native/tauri/release/libredunar_capture_vulkan.so"
python3 tools/generate-license-inventory.py --check
# Session fixtures append random capture directory and socket names. /dev/shm is
# both outside the quota-constrained /tmp and short enough for AF_UNIX paths.
TMPDIR=/dev/shm cargo test --locked --offline \
  --manifest-path output/tauri-redunar/src-tauri/Cargo.toml --all-targets --quiet
# The GLib variadic out-argument bug manifests under optimization. Keep this
# regression on the actual GTK3 dependency graph in every release gate.
cargo test --locked --offline --release \
  --manifest-path output/tauri-redunar/src-tauri/Cargo.toml --test glib_variant_strings
cargo clippy --locked --offline --manifest-path output/tauri-redunar/src-tauri/Cargo.toml \
  --all-targets -- -D warnings
node --test output/tauri-redunar/tests/*.test.mjs
node --check output/tauri-redunar/ui/app.js
python3 -m py_compile output/tauri-redunar/build-native.py output/tauri-redunar/install-desktop.py

# Keep the compatibility lock while the private copy supplies every package
# script, policy, icon and notice. Only the verified runtime comes from the build.
source tools/lib/release-assets.sh
package_source="$release_check_root/source"
freeze_package_source "$workspace_root" "$package_source" "$workspace_root/.redunar-build/linux/source-manifest.json"
verify_release_artifacts
export REDUNAR_RELEASE_ROOT="$release_root"
cd -- "$package_source"
desktop-file-validate packaging/com.redunar.Redunar.desktop
appstream_status=0
appstreamcli validate --no-net packaging/com.redunar.Redunar.metainfo.xml || appstream_status=$?
if (( appstream_status != 0 && appstream_status != 3 )); then
  exit "$appstream_status"
fi
grep -Fq '/usr/share/icons/hicolor/scalable/apps/com.redunar.redunar.svg' packaging/redunar-app.spec
for icon_size in 16 32 48 64 128 256 512 1024; do
  grep -Fq "/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.redunar.png" packaging/redunar-app.spec
done

staging_root="$release_check_root/staging"
tools/stage-tauri-package.sh "$staging_root"
test -x "$staging_root/usr/bin/redunar-tauri"
test -x "$staging_root/usr/bin/redunar-steam-launch"
test -f "$staging_root/usr/bin/libredunar_capture_vulkan.so"
test -f "$staging_root/usr/bin/libredunar_capture_opengl.so"
test -x "$staging_root/usr/libexec/redunar-hotkey-helper"
test -x "$staging_root/usr/libexec/redunar-update-helper"
test -x "$staging_root/usr/libexec/redunar-cpu-power-helper"
test ! -u "$staging_root/usr/libexec/redunar-cpu-power-helper"
test ! -g "$staging_root/usr/libexec/redunar-cpu-power-helper"
test -f "$staging_root/usr/share/polkit-1/actions/com.redunar.cpu-power.policy"
test -f "$staging_root/usr/share/polkit-1/actions/com.redunar.install-update.policy"
test -f "$staging_root/usr/lib/udev/rules.d/70-redunar-hotkeys.rules"
grep -Fq 'ENV{ID_INPUT_KEYBOARD}=="1"' "$staging_root/usr/lib/udev/rules.d/70-redunar-hotkeys.rules"
grep -Fq 'ENV{ID_INPUT_MOUSE}=="1"' "$staging_root/usr/lib/udev/rules.d/70-redunar-hotkeys.rules"
test -f "$staging_root/usr/share/licenses/redunar/LICENSE"
test -f "$staging_root/usr/share/licenses/redunar/COPYRIGHT"
test -f "$staging_root/usr/share/doc/redunar/DEPENDENCY-LICENSES.md"
test -f "$staging_root/usr/share/doc/redunar/LICENSE-Tauri-API-MIT.txt"
test -f "$staging_root/usr/share/doc/redunar/LICENSE-Tauri-API-APACHE-2.0.txt"
test -f "$staging_root/usr/share/applications/com.redunar.Redunar.desktop"
test -f "$staging_root/usr/share/metainfo/com.redunar.Redunar.metainfo.xml"
test -f "$staging_root/usr/share/icons/hicolor/scalable/apps/com.redunar.Redunar.svg"
test -f "$staging_root/usr/share/icons/hicolor/scalable/apps/com.redunar.redunar.svg"
cmp -s \
  "$staging_root/usr/share/icons/hicolor/scalable/apps/com.redunar.Redunar.svg" \
  "$staging_root/usr/share/icons/hicolor/scalable/apps/com.redunar.redunar.svg"
for icon_size in 16 32 48 64 128 256 512 1024; do
  test -f "$staging_root/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.Redunar.png"
  test -f "$staging_root/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.redunar.png"
  cmp -s \
    "$staging_root/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.Redunar.png" \
    "$staging_root/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.redunar.png"
done
test ! -u "$staging_root/usr/libexec/redunar-hotkey-helper"
test ! -g "$staging_root/usr/libexec/redunar-hotkey-helper"
test ! -u "$staging_root/usr/libexec/redunar-update-helper"
test ! -g "$staging_root/usr/libexec/redunar-update-helper"
test ! -e "$staging_root/usr/libexec/redunar-kms-helper"
rg -Fq 'Command::new(pkexec)' output/tauri-redunar/src-tauri/src/updates.rs
check_helper_wording output/tauri-redunar/src-tauri/src output/tauri-redunar/ui/app.js
rg -Fq 'RedunarService::for_tauri()' output/tauri-redunar/src-tauri/src/backend.rs

installer_output="$release_check_root/install-assets"
mkdir -p "$installer_output"
test_private_key="$release_check_root/release-private.pem"
test_public_key="$release_check_root/release-public.pem"
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 \
  -out "$test_private_key" 2>/dev/null
openssl pkey -in "$test_private_key" -pubout -out "$test_public_key"
tools/build-tauri-deb.sh "$installer_output"
tools/build-tauri-portable.sh "$installer_output"
tools/build-tauri-arch-package.sh "$installer_output"
tools/build-tauri-opensuse-rpm.sh "$installer_output"
tools/write-release-version.sh "$installer_output"
rpm_output="$release_check_root/rpm-output"
mkdir -p "$rpm_output/database"
query_rpm() { command rpm --dbpath "$rpm_output/database" "$@"; }
# File queries need only a private database path, not a transaction lock.
tools/build-local-tauri-rpm.sh "$rpm_output"
rpm_path="$installer_output/redunar-app-linux-x86_64.rpm"
mv "$rpm_output/redunar-app.rpm" "$rpm_path"

# Bind every subsequent inspection and the signing rehearsal to this build.
source tools/lib/release-assets.sh
write_package_checksums "$installer_output"
release_manifest "$installer_output" >"$installer_output/SHA256SUMS"
digest=$(sha256sum "$installer_output/SHA256SUMS")
digest=${digest%% *}
test -f "$installer_output/redunar-app-linux-amd64.deb"
test -f "$installer_output/redunar-app-linux-x86_64.tar.gz"
test -f "$installer_output/redunar-app-linux-x86_64.pkg.tar.zst"
test -f "$installer_output/redunar-app-linux-opensuse-x86_64.rpm"
deb_members=$(ar t "$installer_output/redunar-app-linux-amd64.deb")
grep -Fxq debian-binary <<<"$deb_members"
deb_metadata=$(ar p "$installer_output/redunar-app-linux-amd64.deb" control.tar.gz | tar -xzO ./control)
grep '^Depends: ' <<<"$deb_metadata" | sed 's/^Depends: //' | tr ',' '\n' \
  | grep -Ex '[[:blank:]]*gstreamer1\.0-plugins-good' >/dev/null
portable_members=$(tar -tzf "$installer_output/redunar-app-linux-x86_64.tar.gz")
grep -Fxq usr/bin/redunar-tauri <<<"$portable_members"
arch_members=$(tar --zstd -tf "$installer_output/redunar-app-linux-x86_64.pkg.tar.zst")
grep -Fxq .PKGINFO <<<"$arch_members"
grep -Fxq usr/bin/redunar-tauri <<<"$arch_members"
arch_metadata=$(tar --zstd -xOf "$installer_output/redunar-app-linux-x86_64.pkg.tar.zst" .PKGINFO)
grep -Fxq 'depend = gst-plugins-good' <<<"$arch_metadata"
QUALIFIED_DIGEST="$digest" tools/sign-release-assets.sh "$installer_output" "$test_private_key" "$test_public_key"
test -s "$installer_output/SHA256SUMS"
test -s "$installer_output/SHA256SUMS.sig"
grep -Eq "^[[:xdigit:]]{64}  VERSION$" "$installer_output/SHA256SUMS"
openssl dgst -sha256 -verify "$test_public_key" \
  -signature "$installer_output/SHA256SUMS.sig" \
  "$installer_output/SHA256SUMS" >/dev/null
tools/render-public-installer.sh example/redunar "$installer_output/install.sh" "$test_public_key"
check_installer_placeholders "$installer_output/install.sh"
REDUNAR_GLIBC_VERSION=2.36 "$installer_output/install.sh" --check \
  | grep -Fq 'https://github.com/example/redunar/releases/latest/download/'

suse_requirements=$(query_rpm -qp --requires "$installer_output/redunar-app-linux-opensuse-x86_64.rpm")
check_opensuse_requirements "$suse_requirements"
test "$(query_rpm -qp --qf '%{NAME}' "$rpm_path")" = redunar-app
# Both FFmpeg package families provide these files. The full codec library
# and standalone freeworld package provide the same architecture capability.
rpm_requirements=$(query_rpm -qp --requires "$rpm_path")
grep -Fxq '/usr/bin/ffmpeg' <<<"$rpm_requirements"
grep -Fxq '/usr/bin/ffprobe' <<<"$rpm_requirements"
grep -Fxq 'libavcodec-freeworld(x86-64)' <<<"$rpm_requirements"
grep -Fxq '/usr/lib64/gstreamer-1.0/libgstlibav.so' <<<"$rpm_requirements"
grep -Fxq '/usr/lib64/gstreamer-1.0/libgstautodetect.so' <<<"$rpm_requirements"
grep -Fxq '/usr/lib64/gstreamer-1.0/libgstpulseaudio.so' <<<"$rpm_requirements"
rpm_conflicts=$(query_rpm -qp --qf '[%{CONFLICTNAME}\n][%{OBSOLETENAME}\n]' "$rpm_path")
rpm_scripts=$(query_rpm -qp --scripts "$rpm_path")
grep -Fq 'postinstall scriptlet' <<<"$rpm_scripts"
grep -Fq '/usr/bin/udevadm control --reload-rules' <<<"$rpm_scripts"
grep -Fq '/usr/bin/udevadm trigger --subsystem-match=input --sysname-match=event* --property-match=ID_INPUT_KEYBOARD=1 --action=change' <<<"$rpm_scripts"
grep -Fq '/usr/bin/udevadm trigger --subsystem-match=input --sysname-match=event* --property-match=ID_INPUT_MOUSE=1 --action=change' <<<"$rpm_scripts"
check_rpm_exclusions "$rpm_requirements" "$rpm_conflicts" "$rpm_scripts"

cd -- "$workspace_root"
unset REDUNAR_RELEASE_ROOT
verify_release_artifacts
if [[ -n ${1:-} ]]; then
  retain_qualified_assets "$installer_output" "$1" "$digest"
  cp .redunar-build/linux/source-manifest.json .redunar-build/linux/linux-release-baseline.txt "$1/"
  if [[ ${REDUNAR_REPORT_DIGEST:-} == 1 ]]; then
    printf '%s\n' "$digest" >&3
  fi
else
  check_qualified_assets "$installer_output" "$digest"
fi

printf '%s\n' 'Redunar Tauri release checks passed.'
