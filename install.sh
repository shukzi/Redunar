#!/bin/sh
# Redunar release installer template.
#
# Before publication, render the GitHub repository placeholder with
# tools/render-public-installer.sh. For local checks it can be supplied through
# REDUNAR_GITHUB_REPOSITORY=owner/repository.

set -eu

umask 022

program_name=redunar-install
configured_github_repository='@REDUNAR_GITHUB_REPOSITORY@'
minimum_glibc=2.36
dry_run=0
action=menu
terminal=0
explicit_version=0
package_name=redunar-app
release_tag=${REDUNAR_VERSION:-latest}
os_release_file=${REDUNAR_OS_RELEASE_FILE:-/etc/os-release}
architecture=${REDUNAR_ARCHITECTURE:-$(uname -m)}

say() {
  printf '%s\n' "$*"
}

fail() {
  printf '%s: %s\n' "$program_name" "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Install or manage Redunar:
  curl --proto '=https' --tlsv1.2 -fsSL https://redunar.com/install.sh | sh

Options when running a downloaded copy or passing arguments to sh -s --:
  --install        Run the signed install without the menu.
  --uninstall      Uninstall Redunar. Keep configuration when run without a terminal.
  --check          Print the detected installation plan without changing anything.
  --version TAG    Install a specific GitHub release tag instead of the latest.
  --help           Show this help.

Release preparation override:
  REDUNAR_GITHUB_REPOSITORY=owner/repository
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --check|--dry-run)
      dry_run=1
      ;;
    --install|--uninstall)
      [ "$action" = menu ] || fail 'choose one install or uninstall action'
      action=${1#--}
      ;;
    --version)
      [ "$#" -ge 2 ] || fail '--version requires a release tag'
      release_tag=$2
      explicit_version=1
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      fail "unknown option: $1"
      ;;
  esac
  shift
done

if [ "$action" = uninstall ] && { [ "$dry_run" -eq 1 ] || [ "$explicit_version" -eq 1 ]; }; then
  fail '--uninstall cannot be combined with --check or a release version'
fi

read_os_value() {
  key=$1
  value=$(awk -F= -v wanted="$key" '$1 == wanted { sub(/^[^=]*=/, ""); print; exit }' "$os_release_file")
  case "$value" in
    \"*\") value=${value#\"}; value=${value%\"} ;;
    \'*\') value=${value#\'}; value=${value%\'} ;;
  esac
  printf '%s' "$value"
}

[ -r "$os_release_file" ] || fail "cannot read distribution information from $os_release_file"
distribution_id=$(read_os_value ID)
distribution_like=$(read_os_value ID_LIKE)
distribution_version=$(read_os_value VERSION_ID)
[ -n "$distribution_id" ] || fail "distribution ID is missing from $os_release_file"

case "$architecture" in
  x86_64|amd64) architecture=x86_64 ;;
  *) fail "unsupported architecture: $architecture; current releases require x86_64" ;;
esac

if [ -e /run/ostree-booted ] || [ "$distribution_id" = bazzite ] || \
   [ "$distribution_id" = steamos ] || [ "$distribution_id" = nixos ]; then
  fail "the current installer does not support immutable distribution $distribution_id"
fi
if [ "$distribution_id" = alpine ]; then
  fail 'the current release uses glibc and cannot be installed on Alpine/musl'
fi

distribution_words=" $distribution_id $distribution_like "
case "$distribution_words" in
  *' ubuntu '*|*' debian '*|*' linuxmint '*|*' pop '*)
    distribution_family=debian
    package_kind=deb
    asset_name=redunar-app-linux-amd64.deb
    ;;
  *' fedora '*|*' rhel '*|*' centos '*|*' rocky '*|*' almalinux '*|*' nobara '*)
    distribution_family=fedora
    package_kind=rpm
    asset_name=redunar-app-linux-x86_64.rpm
    ;;
  *' arch '*|*' manjaro '*|*' endeavouros '*|*' cachyos '*)
    distribution_family=arch
    package_kind=arch
    asset_name=redunar-app-linux-x86_64.pkg.tar.zst
    ;;
  *' opensuse '*|*' opensuse-tumbleweed '*|*' opensuse-leap '*|*' sles '*|*' suse '*)
    distribution_family=suse
    package_kind=rpm
    asset_name=redunar-app-linux-opensuse-x86_64.rpm
    ;;
  *)
    fail "unsupported distribution: $distribution_id ${distribution_version:-unknown}"
    ;;
esac

run_as_root() {
  if [ "$(id -u)" -eq 0 ]; then
    "$@" 3>&-
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@" 3>&-
  elif command -v doas >/dev/null 2>&1; then
    doas "$@" 3>&-
  else
    fail 'root access through sudo or doas is required to manage the Redunar package'
  fi
}

installed_version() {
  case "$distribution_family" in
    debian)
      package_status=$(dpkg-query -W -f='${db:Status-Status} ${Version}\n' "$package_name" 2>/dev/null) || return 1
      case "$package_status" in
        'installed '*) version=${package_status#installed }; version=${version##*:}; say "${version%-*}" ;;
        *) return 1 ;;
      esac
      ;;
    arch)
      package_status=$(pacman -Q "$package_name" 2>/dev/null) || return 1
      case "$package_status" in
        "$package_name "*) version=${package_status#* }; version=${version##*:}; say "${version%-*}" ;;
        *) return 1 ;;
      esac
      ;;
    fedora|suse) rpm -q --queryformat '%{VERSION}\n' "$package_name" 2>/dev/null ;;
  esac
}

wait_to_exit() {
  if [ "$terminal" -eq 1 ]; then
    printf '%s' 'Press Enter to exit.' >&3
    IFS= read -r reply <&3 || :
  fi
}

remove_package() {
  case "$distribution_family" in
    debian) run_as_root apt-get remove -y "$package_name" ;;
    arch) run_as_root pacman -R --noconfirm "$package_name" ;;
    fedora)
      if command -v dnf >/dev/null 2>&1; then
        run_as_root dnf --setopt=clean_requirements_on_remove=False remove -y "$package_name"
      else
        run_as_root yum --setopt=clean_requirements_on_remove=False remove -y "$package_name"
      fi
      ;;
    suse) run_as_root zypper --non-interactive remove "$package_name" ;;
  esac
}

configuration_plan_or_delete() {
  python3 -I - "$@" <<'REDUNAR_CONFIGURATION_HELPER'
@REDUNAR_CONFIGURATION_HELPER@
REDUNAR_CONFIGURATION_HELPER
}

redunar_is_stopped() {
  running_processes=$(ps -e -o comm=) || return 1
  # Linux truncates the Steam wrapper's process name to 15 bytes.
  if printf '%s\n' "$running_processes" | grep -Eq '^[[:space:]]*(redunar-tauri|redunar-steam-l)[[:space:]]*$'; then
    return 1
  fi
}

uninstall() {
  choice=2
  if [ "$terminal" -eq 1 ]; then
    printf '\n%s\n' 'Uninstall Redunar' '' \
      '1) Uninstall and delete configuration' '2) Uninstall and keep configuration' >&3
    printf '%s' 'Choose 1 or 2, or press Enter to cancel: ' >&3
    IFS= read -r choice <&3 || exit 0
  fi
  case "$choice" in
    1)
      command -v python3 >/dev/null 2>&1 || fail 'Python 3 is required to delete configuration. You can uninstall and keep configuration without Python.'
      configuration_plan=$(configuration_plan_or_delete) || fail 'Could not verify what to keep. Redunar was not removed.'
      printf '\n%s\n\n' 'Uninstall Redunar and delete configuration' >&3
      printf '%s\n\n' 'Redunar will be removed. Settings, game library, session history, logs, and caches will be permanently deleted.' >&3
      printf '%s\n\n' "$configuration_plan" 'All saved replays will stay in place.' >&3
      printf '%s' 'Type y to confirm, or press Enter to cancel [y/N]: ' >&3
      IFS= read -r answer <&3 || exit 0
      case "$answer" in y|Y) ;; *) exit 0 ;; esac
      ;;
    2) ;;
    '') exit 0 ;;
    *) fail 'choose 1 or 2' ;;
  esac
  redunar_is_stopped || fail 'Quit Redunar and close any games using its Steam wrapper before uninstalling.'
  if [ "$choice" = 1 ]; then
    [ "$(configuration_plan_or_delete)" = "$configuration_plan" ] || fail 'Redunar configuration changed. Run uninstall again to review it.'
  fi
  remove_package || fail 'Package removal failed. Configuration was kept.'
  if installed_version >/dev/null; then
    fail 'Redunar is still installed. Configuration was kept.'
  fi
  if [ "$choice" = 1 ]; then
    redunar_is_stopped || fail 'Redunar was uninstalled. Quit Redunar before deleting its configuration.'
    configuration_plan_or_delete "$configuration_plan" || fail 'Redunar was uninstalled. Some or all configuration could not be deleted.'
    say 'Redunar was uninstalled and its configuration was deleted.'
  else
    say 'Redunar was uninstalled. Configuration was kept.'
  fi
  wait_to_exit
}

if [ "$action" = uninstall ] || {
  [ "$dry_run" -eq 0 ] && [ "$action" = menu ] && [ "$explicit_version" -eq 0 ] && [ "$release_tag" = latest ]
}; then
  # The shell reads the script from stdin when curl or wget is piped into it.
  if ( : </dev/tty >/dev/tty ) 2>/dev/null; then
    exec 3<>/dev/tty
    terminal=1
  fi
  if [ "$terminal" -eq 1 ] || [ "$action" = uninstall ]; then
    if current_version=$(installed_version) && [ -n "$current_version" ]; then
      if [ "$action" = menu ]; then
        printf '%s\n' '1) Update Redunar' '2) Uninstall Redunar' >&3
        printf '%s' 'Choose 1 or 2, or press Enter to cancel: ' >&3
        IFS= read -r choice <&3 || exit 0
        case "$choice" in
          1) action=update ;;
          2) action=uninstall ;;
          '') exit 0 ;;
          *) fail 'choose 1 or 2' ;;
        esac
      fi
      if [ "$action" = uninstall ]; then
        uninstall
        exit 0
      fi
    elif [ "$action" = uninstall ]; then
      say 'Redunar is not installed through the system package manager.'
      wait_to_exit
      exit 0
    fi
  fi
fi

github_repository=${REDUNAR_GITHUB_REPOSITORY:-$configured_github_repository}
case "$github_repository" in
  ''|@*)
    fail 'the GitHub repository is not configured yet; render this installer before publication'
    ;;
  */*) ;;
  *) fail 'REDUNAR_GITHUB_REPOSITORY must use owner/repository format' ;;
esac
case "$github_repository" in
  *[!A-Za-z0-9._/-]*|*//*|/*|*/|*/*/*)
    fail 'the GitHub repository contains unsupported characters'
    ;;
esac
case "$release_tag" in
  ''|*[!A-Za-z0-9._-]*) fail 'the release tag contains unsupported characters' ;;
esac

glibc_version=${REDUNAR_GLIBC_VERSION:-}
if [ -z "$glibc_version" ] && command -v getconf >/dev/null 2>&1; then
  glibc_version=$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}')
fi
if [ -z "$glibc_version" ]; then
  fail 'could not determine the system glibc version'
fi

version_at_least() {
  awk -v have="$1" -v need="$2" 'BEGIN {
    split(have, h, "."); split(need, n, ".");
    for (i = 1; i <= 3; i++) {
      hv = h[i] + 0; nv = n[i] + 0;
      if (hv > nv) exit 0;
      if (hv < nv) exit 1;
    }
    exit 0;
  }'
}

if ! version_at_least "$glibc_version" "$minimum_glibc"; then
  fail "glibc $glibc_version is too old; this release requires glibc $minimum_glibc or newer"
fi

if [ -n "${REDUNAR_RELEASE_BASE_URL:-}" ]; then
  release_base_url=${REDUNAR_RELEASE_BASE_URL%/}
elif [ "$release_tag" = latest ]; then
  release_base_url="https://github.com/$github_repository/releases/latest/download"
else
  release_base_url="https://github.com/$github_repository/releases/download/$release_tag"
fi
case "$release_base_url" in
  https://*) ;;
  *)
    [ "${REDUNAR_ALLOW_INSECURE_URL:-0}" = 1 ] || fail 'release downloads must use HTTPS'
    ;;
esac

asset_url="$release_base_url/$asset_name"

if [ "$action" = update ]; then
  say 'Redunar update plan'
else
  say 'Redunar installation plan'
fi
say "  Distribution: $distribution_id ${distribution_version:-unknown} ($distribution_family)"
say "  Architecture: $architecture"
say "  glibc: $glibc_version"
say "  Release: $release_tag"
say "  Asset: $asset_url"

if [ "$dry_run" -eq 1 ]; then
  case "$distribution_family" in
    debian) say '  Installer: apt-get install -y --allow-downgrades <downloaded DEB>' ;;
    fedora) say '  Installer: dnf install -y <downloaded RPM>' ;;
    arch) say '  Installer: pacman dependencies plus native package ownership' ;;
    suse) say '  Installer: zypper --non-interactive install --oldpackage <downloaded openSUSE RPM>' ;;
  esac
  say 'No changes made.'
  exit 0
fi

temporary_directory=$(mktemp -d "${TMPDIR:-/tmp}/redunar-install.XXXXXX") || fail 'could not create a temporary directory'
cleanup() {
  rm -rf -- "$temporary_directory"
}
trap cleanup EXIT HUP INT TERM

download() {
  source_url=$1
  destination=$2
  if command -v curl >/dev/null 2>&1; then
    if [ "${REDUNAR_ALLOW_INSECURE_URL:-0}" = 1 ]; then
      curl -fsSL --retry 3 --connect-timeout 20 -o "$destination" "$source_url"
    else
      curl --proto '=https' --tlsv1.2 -fsSL --retry 3 --connect-timeout 20 -o "$destination" "$source_url"
    fi
  elif command -v wget >/dev/null 2>&1; then
    wget -q --https-only -O "$destination" "$source_url"
  else
    fail 'curl or wget is required to download Redunar'
  fi
}

asset_path="$temporary_directory/$asset_name"
manifest_path="$temporary_directory/SHA256SUMS"
signature_path="$temporary_directory/SHA256SUMS.sig"
public_key_path="$temporary_directory/redunar-release-public.pem"
download "$release_base_url/SHA256SUMS" "$manifest_path"
download "$release_base_url/SHA256SUMS.sig" "$signature_path"

if ! command -v openssl >/dev/null 2>&1; then
  fail 'OpenSSL is required to authenticate the Redunar release manifest'
fi
if [ -n "${REDUNAR_RELEASE_PUBLIC_KEY_FILE:-}" ]; then
  [ -r "$REDUNAR_RELEASE_PUBLIC_KEY_FILE" ] || fail 'the configured release public key cannot be read'
  cp "$REDUNAR_RELEASE_PUBLIC_KEY_FILE" "$public_key_path"
else
  cat >"$public_key_path" <<'REDUNAR_RELEASE_PUBLIC_KEY'
@REDUNAR_RELEASE_PUBLIC_KEY_PEM@
REDUNAR_RELEASE_PUBLIC_KEY
  if grep -Fq '@REDUNAR_RELEASE_''PUBLIC_KEY_PEM@' "$public_key_path"; then
    fail 'the release public key is not configured; render this installer before publication'
  fi
fi
if ! openssl dgst -sha256 -verify "$public_key_path" \
  -signature "$signature_path" "$manifest_path" >/dev/null 2>&1; then
  fail 'the Redunar release manifest signature is invalid'
fi

verify_download() {
  download_name=$1
  downloaded_file=$2
  expected_checksum=$(awk -v wanted="$download_name" '
    $2 == wanted || $2 == "*" wanted { checksum = $1; matches++ }
    END { if (matches == 1) print checksum; else exit 1 }
  ' "$manifest_path") || fail 'the signed release manifest does not contain exactly one checksum for this asset'
  case "$expected_checksum" in
    ''|*[!A-Fa-f0-9]*) fail 'the release checksum is malformed' ;;
  esac
  [ "${#expected_checksum}" -eq 64 ] || fail 'the release checksum is malformed'
  if command -v sha256sum >/dev/null 2>&1; then
    actual_checksum=$(sha256sum "$downloaded_file" | awk '{print $1}')
  elif command -v shasum >/dev/null 2>&1; then
    actual_checksum=$(shasum -a 256 "$downloaded_file" | awk '{print $1}')
  else
    fail 'sha256sum or shasum is required to verify the download'
  fi
  [ "$actual_checksum" = "$expected_checksum" ] || fail 'the downloaded release checksum does not match'
}

if [ "$action" = update ]; then
  version_path="$temporary_directory/VERSION"
  download "$release_base_url/VERSION" "$version_path"
  verify_download VERSION "$version_path"
  latest_version=$(cat "$version_path")
  for version in "$latest_version" "$current_version"; do
    printf '%s\n' "$version" | awk 'BEGIN { valid = 1 } !/^[0-9]+\.[0-9]+\.[0-9]+$/ { valid = 0 } END { exit !(NR == 1 && valid) }' ||
      fail 'could not compare the installed and published Redunar versions'
  done
  if version_at_least "$current_version" "$latest_version"; then
    if [ "$current_version" = "$latest_version" ]; then
      say 'Redunar is up to date.'
    else
      say 'The installed Redunar version is newer than the latest release.'
    fi
    wait_to_exit
    exit 0
  fi
fi

say "Downloading $asset_name..."
download "$asset_url" "$asset_path"
verify_download "$asset_name" "$asset_path"

if [ "$action" = update ]; then
  # A separate package transaction may have changed Redunar during the download.
  [ "$(installed_version)" = "$current_version" ] || fail 'The installed Redunar version changed. Run the installer again.'
fi

install_portable_payload() {
  payload_directory="$temporary_directory/payload"
  mkdir -p "$payload_directory"
  if ! tar -tzf "$asset_path" | awk '
    /^usr\/(bin|lib|libexec|share)\// { next }
    /^usr\/?$/ { next }
    { exit 1 }
  '; then
    fail 'the portable release contains an unexpected path'
  fi
  tar -xzf "$asset_path" --no-same-owner -C "$payload_directory"

  for required_file in \
    usr/bin/redunar-tauri \
    usr/bin/redunar-steam-launch \
    usr/bin/libredunar_capture_vulkan.so \
    usr/bin/libredunar_capture_opengl.so \
    usr/libexec/redunar-hotkey-helper \
    usr/lib/udev/rules.d/70-redunar-hotkeys.rules \
    usr/share/applications/com.redunar.Redunar.desktop \
    usr/share/metainfo/com.redunar.Redunar.metainfo.xml \
    usr/share/licenses/redunar/LICENSE \
    usr/share/licenses/redunar/COPYRIGHT
  do
    [ -f "$payload_directory/$required_file" ] || fail "portable release is missing $required_file"
  done

  run_as_root install -d -m 0755 \
    /usr/bin /usr/libexec /usr/lib/udev/rules.d \
    /usr/share/applications /usr/share/metainfo \
    /usr/share/icons/hicolor/scalable/apps /usr/share/doc/redunar \
    /usr/share/licenses/redunar
  for icon_size in 16 32 48 64 128 256 512 1024; do
    run_as_root install -d -m 0755 "/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps"
  done
  run_as_root install -m 0755 "$payload_directory/usr/bin/redunar-tauri" /usr/bin/redunar-tauri
  run_as_root install -m 0755 "$payload_directory/usr/bin/redunar-steam-launch" /usr/bin/redunar-steam-launch
  run_as_root install -m 0755 "$payload_directory/usr/bin/libredunar_capture_vulkan.so" /usr/bin/libredunar_capture_vulkan.so
  run_as_root install -m 0755 "$payload_directory/usr/bin/libredunar_capture_opengl.so" /usr/bin/libredunar_capture_opengl.so
  run_as_root install -m 0755 "$payload_directory/usr/libexec/redunar-hotkey-helper" /usr/libexec/redunar-hotkey-helper
  run_as_root install -m 0644 "$payload_directory/usr/lib/udev/rules.d/70-redunar-hotkeys.rules" /usr/lib/udev/rules.d/70-redunar-hotkeys.rules
  run_as_root install -m 0644 "$payload_directory/usr/share/applications/com.redunar.Redunar.desktop" /usr/share/applications/com.redunar.Redunar.desktop
  run_as_root install -m 0644 "$payload_directory/usr/share/metainfo/com.redunar.Redunar.metainfo.xml" /usr/share/metainfo/com.redunar.Redunar.metainfo.xml
  run_as_root install -m 0644 "$payload_directory/usr/share/icons/hicolor/scalable/apps/com.redunar.Redunar.svg" /usr/share/icons/hicolor/scalable/apps/com.redunar.Redunar.svg
  for icon_size in 16 32 48 64 128 256 512 1024; do
    run_as_root install -m 0644 \
      "$payload_directory/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.Redunar.png" \
      "/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps/com.redunar.Redunar.png"
  done
  for notice in \
    LICENSE-Lucide.txt \
    LICENSE-Noto-Sans-Mono.txt \
    LICENSE-libc-APACHE.txt \
    LICENSE-libc-MIT.txt \
    LICENSE-Tauri-API-APACHE-2.0.txt \
    LICENSE-Tauri-API-MIT.txt \
    DEPENDENCY-LICENSES.md \
    THIRD-PARTY-NOTICES.md
  do
    run_as_root install -m 0644 \
      "$payload_directory/usr/share/doc/redunar/$notice" \
      "/usr/share/doc/redunar/$notice"
  done
  run_as_root install -m 0644 \
    "$payload_directory/usr/share/licenses/redunar/LICENSE" \
    /usr/share/licenses/redunar/LICENSE
  run_as_root install -m 0644 \
    "$payload_directory/usr/share/licenses/redunar/COPYRIGHT" \
    /usr/share/licenses/redunar/COPYRIGHT
  if command -v udevadm >/dev/null 2>&1; then
    run_as_root udevadm control --reload-rules || :
    run_as_root udevadm trigger --subsystem-match=input --sysname-match='event*' --property-match=ID_INPUT_KEYBOARD=1 --action=change || :
  fi
}

case "$distribution_family" in
  debian)
    command -v apt-get >/dev/null 2>&1 || fail 'apt-get is required on this distribution'
    run_as_root env DEBIAN_FRONTEND=noninteractive apt-get update
    # An explicit signed release installation also supports a version reset or
    # a maintainer-selected older tag. Keep normal dependency resolution; never
    # uninstall Redunar or remove its user state to make the version fit.
    set -- apt-get install -y
    if [ "$action" != update ]; then set -- "$@" --allow-downgrades; fi
    run_as_root env DEBIAN_FRONTEND=noninteractive "$@" "$asset_path"
    ;;
  fedora)
    if command -v dnf >/dev/null 2>&1; then
      run_as_root dnf install -y "$asset_path"
    elif command -v yum >/dev/null 2>&1; then
      run_as_root yum localinstall -y "$asset_path"
    else
      fail 'dnf or yum is required on this distribution'
    fi
    ;;
  arch)
    command -v pacman >/dev/null 2>&1 || fail 'pacman is required on this distribution'
    # This installer also runs through POSIX sh on Debian/Ubuntu. Keep each
    # package a literal argument without Bash arrays or an empty provider.
    set -- gtk3 webkit2gtk-4.1 libdrm libpulse opus ffmpeg gst-libav
    if ! pacman -Q pipewire-pulse >/dev/null 2>&1 && \
       ! pacman -Q pulseaudio >/dev/null 2>&1; then
      set -- "$@" pipewire-pulse
    fi
    run_as_root pacman -S --needed --noconfirm "$@"
    run_as_root pacman -U --needed --noconfirm "$asset_path"
    ;;
  suse)
    command -v zypper >/dev/null 2>&1 || fail 'zypper is required on this distribution'
    # Release RPMs are authenticated by the pinned-key SHA256SUMS signature and
    # exact package hash above, rather than an RPM-header OpenPGP signature.
    # Permit that one verified local RPM without changing system trust policy.
    set -- zypper --non-interactive install --no-recommends
    if [ "$action" != update ]; then set -- "$@" --oldpackage; fi
    run_as_root "$@" --allow-unsigned-rpm "$asset_path"
    ;;
esac

if [ "$action" = update ]; then
  say 'Redunar updated successfully. Restart Redunar and relaunch any game using its capture components.'
  wait_to_exit
  exit 0
fi
say 'Redunar installed successfully. Restart Redunar and relaunch any game using its capture components.'
say 'Start Redunar from the application menu or run redunar-tauri.'
