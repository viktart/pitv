#!/usr/bin/env bash
# Pi TV uninstaller. Removes what pi/install.sh added; asks before deleting user data.
#
#   pi/uninstall.sh [--dry-run] [--purge-config] [--purge-packages]
#
#   --dry-run          print what would be removed
#   --purge-config     also delete ~/.config/pitv and ~/.local/state/pitv without asking
#   --purge-packages   apt purge the packages the installer added (asks for the sudo password)
# The Pi must be rebooted afterwards for group and module changes to disappear.
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=lib/common.sh
. "${SCRIPT_DIR}/lib/common.sh"

PURGE_CONFIG=0
PURGE_PACKAGES=0
for a in "$@"; do
  case "${a}" in
    --dry-run) DRY_RUN=1 ;;
    --purge-config) PURGE_CONFIG=1 ;;
    --purge-packages) PURGE_PACKAGES=1 ;;
    -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown option: ${a}" ;;
  esac
done

remove_file() { # remove_file <path> [--sudo]
  local f=$1 sudo_flag=${2:-}
  [ -e "${f}" ] || return 0
  announce "remove ${f}"
  [ "${DRY_RUN}" = 1 ] && return 0
  if [ "${sudo_flag}" = --sudo ]; then run_sudo rm -f "${f}"; else rm -f "${f}"; fi
}

UDIR="${HOME}/.config/systemd/user"

echo "==> units"
if have systemctl && [ "${DRY_RUN}" != 1 ]; then
  for u in pitv-ytdlp-update.timer pitv-session.target pitv-hub.service pitv-uxplay.service; do
    systemctl --user disable --now "${u}" >/dev/null 2>&1 || true
  done
fi
for f in "${UDIR}"/pitv-*.service "${UDIR}"/pitv-*.timer "${UDIR}"/pitv-*.target; do
  [ -e "${f}" ] && remove_file "${f}"
done
{ have systemctl && [ "${DRY_RUN}" != 1 ]; } && systemctl --user daemon-reload || true

echo "==> labwc marker blocks"
for f in "${HOME}/.config/labwc/autostart" "${HOME}/.config/labwc/rc.xml" "${HOME}/.config/labwc/environment"; do
  remove_block "${f}"
done

echo "==> browser extension hosts"
for f in "${HOME}/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/tv.pitv.page.json" \
  "${HOME}/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/tv.pitv.play.json" \
  "${HOME}/.local/share/pitv/pitv-page-host" "${HOME}/.config/pitv/browser-extension"; do
  remove_file "${f}"
done

echo "==> system files (sudo)"
for f in /etc/udev/rules.d/99-pitv-uinput.rules /etc/modules-load.d/pitv.conf /etc/avahi/services/pitv.service \
  /etc/apt/sources.list.d/brave-browser-release.sources; do
  if [ -e "${f}" ]; then
    [ "${DRY_RUN}" = 1 ] || need_sudo
    remove_file "${f}" --sudo
  fi
done
[ "${DRY_RUN}" = 1 ] || { have udevadm && run_sudo udevadm control --reload-rules || true; }

echo "==> Pi TV's own mpv (E04-S13; the system mpv and the build packages from 'mpv-deps' stay)"
for d in "${HOME}/.local/opt/mpv" "${HOME}/.cache/pitv/mpv-build"; do
  [ -d "${d}" ] || continue
  announce "delete ${d}"
  [ "${DRY_RUN}" = 1 ] || rm -rf "${d}"
done

echo "==> user data"
remove_data() {
  local d=$1
  [ -d "${d}" ] || return 0
  if [ "${PURGE_CONFIG}" = 1 ]; then
    announce "delete ${d}"; [ "${DRY_RUN}" = 1 ] || rm -rf "${d}"
  elif [ "${DRY_RUN}" = 1 ]; then
    announce "would ask before deleting ${d}"
  elif [ -t 0 ]; then
    printf '  Delete %s (pairings, config)? [y/N] ' "${d}"
    read -r ans
    case "${ans}" in y|Y|yes) rm -rf "${d}"; log "deleted ${d}" ;; *) log "kept ${d}" ;; esac
  else
    log "kept ${d} (not interactive; use --purge-config)"
  fi
}
remove_data "${HOME}/.config/pitv"
remove_data "${HOME}/.local/state/pitv"

if [ "${PURGE_PACKAGES}" = 1 ]; then
  echo "==> packages"
  # Only packages unlikely to be wanted elsewhere; the base desktop is never touched.
  PKGS=(flex-launcher wlrctl wtype wl-clipboard cec-utils uxplay scrcpy steamlink brave-browser vacuumtube)
  present=()
  for p in "${PKGS[@]}"; do pkg_installed "${p}" && present+=("${p}"); done
  if [ "${#present[@]}" -gt 0 ]; then
    announce "apt purge: ${present[*]}"
    [ "${DRY_RUN}" = 1 ] || { need_sudo; run_sudo apt-get purge -y "${present[@]}"; }
  fi
fi

echo
echo "Done. Reboot to drop the uinput module and the 'input' group membership (the group is left in place)."
