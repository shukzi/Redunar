# Bash exempts inverted commands from errexit. Only grep status 1 proves
# absence. Read all inputs so an early match cannot hide a read error.
require_absent() {
  local reason=$1 status
  shift
  if grep "$@" >/dev/null; then
    printf 'Release check failed. %s\n' "$reason" >&2
    return 1
  else
    status=$?
    if (( status != 1 )); then
      printf 'Release check incomplete (grep status %d). %s\n' "$status" "$reason" >&2
      return "$status"
    fi
  fi
}

check_helper_wording() {
  require_absent 'Remove the obsolete helper authorization message.' \
    -rF 'restricted helper was not authorized' "$1" "$2"
}

check_installer_placeholders() {
  require_absent 'Replace all publication placeholders in the installer.' \
    -E '@REDUNAR_(GITHUB_REPOSITORY|RELEASE_PUBLIC_KEY_PEM|CONFIGURATION_HELPER)@' "$1"
}

check_rpm_exclusions() {
  require_absent 'Require FFmpeg files and capabilities instead of package names.' \
    -E '^ffmpeg(-free|-libs)?([[:space:]]|$)' <<<"$1" || return $?
  require_absent 'The RPM must not conflict with or obsolete FFmpeg or libavcodec.' \
    -Ei 'ffmpeg|libavcodec' <<<"$2" || return $?
  require_absent 'Remove privileged commands and Steam references from RPM scripts.' \
    -Ei 'pkexec|polkit|steam|/usr/bin/sudo' <<<"$3"
}

check_opensuse_requirements() {
  local requirement
  for requirement in gtk3 libwebkit2gtk-4_1-0 libdrm2 /usr/bin/parec /usr/bin/pactl libopus0 gstreamer-plugins-libav udev \
    /usr/lib64/gstreamer-1.0/libgstautodetect.so /usr/lib64/gstreamer-1.0/libgstpulseaudio.so; do
    grep -Fxq "$requirement" <<<"$1" || {
      printf 'Release check failed. openSUSE RPM is missing dependency %s\n' "$requirement" >&2
      return 1
    }
  done
  require_absent 'The openSUSE RPM must not require Fedora codec capabilities.' -F 'libavcodec-freeworld' <<<"$1"
}
