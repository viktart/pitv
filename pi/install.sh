#!/usr/bin/env bash
# Pi TV installer. Idempotent: safe to re-run; a second run changes nothing.
#
#   pi/install.sh [--only step[,step]] [--skip step[,step]] [--dry-run] [--dev] [--list]
#
# Runs as the desktop user. sudo is used only inside the steps that need it
# (packages, launcher, uinput, display, avahi, ...) and the password is asked once up front.
# System changes live only in this script (CLAUDE.md). Edits to user files go
# inside "# >>> pitv >>>" marker blocks so uninstall can remove them.
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "${SCRIPT_DIR}/.." && pwd)

# shellcheck source=lib/common.sh
. "${SCRIPT_DIR}/lib/common.sh"

# Ordered list of steps. Later epics append here.
STEPS=(config packages launcher uv deno ytdlp hub uinput session units cli mpv tls display audio avahi brave brave-extension mirroring streaming vacuumtube)
# Opt-in steps: a plain run skips them; `--only <step>` runs them (E13-S09).
OPTIN_STEPS=(retro-games mpv-deps mpv-build)
ALL_STEPS=("${STEPS[@]}" "${OPTIN_STEPS[@]}")
# Steps that call sudo (so we can ask for the password once, up front).
SUDO_STEPS=(packages launcher cli uinput display avahi brave vacuumtube retro-games mpv-deps)

ONLY=""
SKIP=""
DEV=0

usage() {
  sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  printf '\nSteps (in order): %s\nOpt-in (only with --only): %s\n' "${STEPS[*]}" "${OPTIN_STEPS[*]}"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY=${2:?--only needs a value}; shift 2 ;;
    --skip) SKIP=${2:?--skip needs a value}; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --dev) DEV=1; shift ;;
    --list) printf '%s\n' "${ALL_STEPS[@]}"; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done
export DRY_RUN

# Where the units point. Canonical deployed path is ~/pitv; --dev uses this checkout.
if [ "${DEV}" = 1 ]; then PITV_ROOT=${REPO_ROOT}; else PITV_ROOT=${HOME}/pitv; fi

csv_has() { case ",$1," in *",$2,"*) return 0 ;; *) return 1 ;; esac; }

validate_names() {
  local list=$1 n s ok
  [ -z "${list}" ] && return 0
  for n in ${list//,/ }; do
    ok=0
    for s in "${ALL_STEPS[@]}"; do [ "${s}" = "${n}" ] && ok=1; done
    [ "${ok}" = 1 ] || die "unknown step '${n}' (see --list)"
  done
}
validate_names "${ONLY}"
validate_names "${SKIP}"

is_optin() { local o; for o in "${OPTIN_STEPS[@]}"; do [ "$o" = "$1" ] && return 0; done; return 1; }

step_selected() {
  local s=$1
  # an opt-in step runs only when named in --only
  if is_optin "${s}" && { [ -z "${ONLY}" ] || ! csv_has "${ONLY}" "${s}"; }; then return 1; fi
  if [ -n "${ONLY}" ] && ! csv_has "${ONLY}" "${s}"; then return 1; fi
  if [ -n "${SKIP}" ] && csv_has "${SKIP}" "${s}"; then return 1; fi
  return 0
}

# ------------------------------------------------------------ preflight ----

preflight() {
  [ "$(id -u)" -ne 0 ] || die "run as the desktop user, not root (sudo is used where needed)"
  if [ "${DRY_RUN}" = 1 ]; then return 0; fi
  # PITV_TEST_MODE lets pi/tests/run.sh exercise the user-level steps on a Mac.
  if [ "${PITV_TEST_MODE:-0}" = 1 ]; then return 0; fi
  [ "$(uname -s)" = Linux ] || die "this installer targets Raspberry Pi OS (Linux); use --dry-run on other systems"
  if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    case "${ID:-}" in debian|raspbian) ;; *) warn "unexpected OS '${ID:-?}': tested on Raspberry Pi OS (Debian 13 Trixie)" ;; esac
    [ "${VERSION_CODENAME:-}" = trixie ] || warn "OS codename is '${VERSION_CODENAME:-?}', expected trixie"
  fi
  [ "$(uname -m)" = aarch64 ] || warn "architecture is $(uname -m); expected aarch64 (Raspberry Pi 5, 64-bit OS)"
  if [ "${PITV_ROOT}" != "${REPO_ROOT}" ]; then
    warn "running from ${REPO_ROOT}, but units will point at ${PITV_ROOT} (use --dev to point at this checkout)"
  fi
}

# ----------------------------------------------------------------- steps ---

# config: seed ~/.config/pitv/config.yaml with a stable hub id. The hub fills in
# every other default on first run (E02-S02), so only identity lives here.
step_config() {
  local cfg="${HOME}/.config/pitv/config.yaml" tmp
  if [ -f "${cfg}" ] && [ -n "$(yaml_get "${cfg}" hub.id)" ]; then return 0; fi
  if [ -f "${cfg}" ]; then
    warn "${cfg} exists without hub.id; leaving it for the hub to complete"
    return 0
  fi
  tmp=$(mktemp)
  cat >"${tmp}" <<EOF
# ~/.config/pitv/config.yaml: seeded by pi/install.sh. Missing keys use defaults.
hub:
  id: "$(new_uuid)"
  name: "Pi TV"
  port: 8765
EOF
  ensure_file "${cfg}" "${tmp}" 0644
  rm -f "${tmp}"
}

# packages: apt dependencies. Names verified against Debian 13 "Trixie" on the Pi (2026-12-08); mirroring packages are optional, see step_mirroring.
PACKAGES=(
  mpv wtype wlrctl v4l-utils grim wl-clipboard jq curl
  libnotify-bin gir1.2-gtk-4.0 python3-gi
  gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0
  python3-yaml avahi-daemon pipewire-bin wireplumber
)
step_packages() {
  apt_install_if_missing "${PACKAGES[@]}"
}

# launcher (E06-S01): Flex Launcher, the TV home screen the hub starts and supervises. Pinned to the release verified on
# the Pi (2.2, the latest as of 2026-12-13); the .deb is checked against its SHA-256 before apt sees it. Any installed
# version is kept, so a newer one the owner installed by hand is not downgraded.
FLEX_LAUNCHER_VERSION=2.2
FLEX_LAUNCHER_URL="https://github.com/complexlogic/flex-launcher/releases/download/v${FLEX_LAUNCHER_VERSION}/flex-launcher_${FLEX_LAUNCHER_VERSION}_arm64.deb"
FLEX_LAUNCHER_SHA256=3142b6a6818eb42f0e53a83983cfcb612802a6c4f32d76082888e59ba61e4e36
step_launcher() {
  pkg_installed flex-launcher && return 0
  mark_changed
  announce "install Flex Launcher ${FLEX_LAUNCHER_VERSION} (arm64 .deb from github.com/complexlogic/flex-launcher, SHA-256 checked)"
  [ "${DRY_RUN}" = 1 ] && return 0
  local tmp
  tmp=$(mktemp -d)
  chmod 0755 "${tmp}"   # apt reads local .debs as the _apt user
  if ! fetch_verified "${FLEX_LAUNCHER_URL}" "${FLEX_LAUNCHER_SHA256}" "${tmp}/flex-launcher.deb"; then
    rm -rf "${tmp}"; die "could not get Flex Launcher; the TV would have no home screen"
  fi
  chmod 0644 "${tmp}/flex-launcher.deb"
  run_sudo apt-get install -y "${tmp}/flex-launcher.deb" || { rm -rf "${tmp}"; die "apt could not install Flex Launcher"; }
  rm -rf "${tmp}"
}

step_uv() {
  if have uv || [ -x "${HOME}/.local/bin/uv" ]; then return 0; fi
  mark_changed
  announce "install uv (official installer) to ~/.local/bin"
  [ "${DRY_RUN}" = 1 ] && return 0
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh
  [ -x "${HOME}/.local/bin/uv" ] || die "uv installation failed"
}

step_deno() {
  if have deno || [ -x "${HOME}/.deno/bin/deno" ]; then return 0; fi
  mark_changed
  announce "install Deno (official installer) to ~/.deno/bin"
  [ "${DRY_RUN}" = 1 ] && return 0
  curl -fsSL https://deno.land/install.sh | sh -s -- --no-modify-path -y
  [ -x "${HOME}/.deno/bin/deno" ] || die "deno installation failed"
}

# yt-dlp nightlies are published to PyPI as pre-releases. `--prerelease-package
# yt-dlp=allow` lets uv pick them for yt-dlp only (not its dependencies) and is
# stored in the tool receipt, so a plain `uv tool upgrade yt-dlp` keeps following
# nightlies (verified with uv 0.13, 2026-12-07; a ">=…dev0" specifier is NOT enough).
step_ytdlp() {
  local uvbin=uv
  have uv || uvbin="${HOME}/.local/bin/uv"
  export PATH="${HOME}/.local/bin:${HOME}/.deno/bin:${PATH}"
  if have yt-dlp && "${uvbin}" tool list 2>/dev/null | grep -q '^yt-dlp '; then
    :
  else
    mark_changed
    announce "uv tool install --prerelease-package yt-dlp=allow yt-dlp[default]"
    [ "${DRY_RUN}" = 1 ] && return 0
    "${uvbin}" tool install --prerelease-package yt-dlp=allow 'yt-dlp[default]'
  fi
  [ "${DRY_RUN}" = 1 ] && return 0
  # Informational: yt-dlp -v prints "JS runtimes: deno-x.y.z" when Deno is found.
  if ! yt-dlp -v 2>&1 | grep -qi 'js runtimes:.*deno'; then
    warn "yt-dlp does not report Deno as JS runtime; YouTube extraction may fail (check ~/.deno/bin is on PATH)"
  fi
}

# hub (E02): the hub's Python environment in ${PITV_ROOT}/hub/.venv, from the committed uv.lock. tools/deploy.sh also
# runs this after every quick deploy; doing it here makes install.sh complete on its own (on ~/pitv, or a clone with --dev).
step_hub() {
  local dir="${PITV_ROOT}/hub" uvbin=uv
  have uv || uvbin="${HOME}/.local/bin/uv"
  local args=(sync --frozen --no-dev --extra linux)
  if [ ! -f "${dir}/pyproject.toml" ]; then
    [ "${DRY_RUN}" = 1 ] || die "${dir}/pyproject.toml not found: copy the repo to ${PITV_ROOT} (tools/deploy.sh) or run install.sh --dev from a clone"
  elif (cd "${dir}" && "${uvbin}" "${args[@]}" --check) >/dev/null 2>&1; then
    return 0   # --check changes nothing, so it also runs in a dry run
  fi
  mark_changed
  announce "uv ${args[*]} in ${dir}"
  [ "${DRY_RUN}" = 1 ] && return 0
  (cd "${dir}" && "${uvbin}" "${args[@]}") || die "uv sync failed in ${dir}"
}

step_uinput() {
  ensure_file /etc/udev/rules.d/99-pitv-uinput.rules "${SCRIPT_DIR}/udev/99-pitv-uinput.rules" 0644 --sudo
  ensure_file /etc/modules-load.d/pitv.conf "${SCRIPT_DIR}/udev/pitv-modules.conf" 0644 --sudo
  local user
  user=$(id -un)
  if ! user_in_group "${user}" input; then
    mark_changed
    announce "add ${user} to group input (takes effect at next login/reboot)"
    run_sudo usermod -aG input "${user}"
  fi
  if [ "${STEP_CHANGED}" = 1 ]; then
    run_sudo udevadm control --reload-rules
    run_sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput || true
    run_sudo modprobe uinput || warn "could not load the uinput module now (it will load at boot)"
  fi
}

step_session() {
  ensure_block "${HOME}/.config/labwc/autostart" "${SCRIPT_DIR}/labwc/autostart.block"
  # flat pointer acceleration for the virtual pointer (E05-S01); labwc re-reads rc.xml on SIGHUP
  ensure_xml_block "${HOME}/.config/labwc/rc.xml" "${SCRIPT_DIR}/labwc/rc-pitv.xml.block" "</openbox_config>"
  if [ "${STEP_CHANGED}" = 1 ] && [ "${DRY_RUN}" != 1 ] && pgrep -x labwc >/dev/null 2>&1; then
    pkill -HUP -x labwc || true
  fi
}

# cli: `pitvctl` on the PATH. The hub's quick actions and the launcher tiles run `pitvctl ...`; the user link covers those
# (the hub unit's PATH has ~/.local/bin), the /usr/local/bin link makes `ssh pitv pitvctl ...` work (non-interactive PATH).
step_cli() {
  local target="${PITV_ROOT}/hub/.venv/bin/pitvctl"
  ensure_symlink "${HOME}/.local/bin/pitvctl" "${target}"
  ensure_symlink /usr/local/bin/pitvctl "${target}" --sudo
}

# mpv: defaults and TV remote keys, inside marker blocks so a user's own mpv settings stay untouched (E04-S02).
step_mpv() {
  ensure_block "${HOME}/.config/mpv/mpv.conf" "${SCRIPT_DIR}/mpv/mpv.conf.block"
  ensure_block "${HOME}/.config/mpv/input.conf" "${SCRIPT_DIR}/mpv/input.conf.block"
}

# mpv-deps / mpv-build (E04-S13, ADR-021, opt-in): Pi TV's own mpv 0.42, because Trixie keeps 0.40, which neither waits for
# YouTube's available_at nor splits streams into Range requests (ADR-020). Built from pinned commits against the Raspberry Pi
# FFmpeg (HEVC hardware decode stays), with libplacebo as a static meson subproject (Trixie's 7.349 is too old; the system copy
# stays for FFmpeg). Installed into ~/.local/opt/mpv; the system mpv is untouched and the hub falls back to it when this is
# missing. `mpv-deps` needs sudo (apt); `mpv-build` does not, so it can be re-run over SSH:
#   pi/install.sh --only mpv-deps,mpv-build
MPV_VERSION=v0.42.0
MPV_COMMIT=b0841e8c4d156b8403dc1876c4cbd9011eb583f3
LIBPLACEBO_VERSION=v7.387.0
LIBPLACEBO_COMMIT=275f7dea27924cdd34ab2e6c20e448b6bc4fab65
MPV_PREFIX=${HOME}/.local/opt/mpv
MPV_SRC=${HOME}/.cache/pitv/mpv-build
MPV_BUILD_DEPS=(
  build-essential git pkgconf meson ninja-build python3-jinja2
  libavcodec-dev libavformat-dev libavutil-dev libavfilter-dev libswresample-dev libswscale-dev
  libass-dev zlib1g-dev libluajit-5.1-dev libcurl4-openssl-dev liblcms2-dev libuchardet-dev
  libwayland-dev wayland-protocols libxkbcommon-dev libegl-dev libgbm-dev libdrm-dev libdisplay-info-dev
  libvulkan-dev libshaderc-dev libpipewire-0.3-dev libpulse-dev libasound2-dev libva-dev
)
# What Pi TV needs is "enabled" (meson fails loudly if a header is missing); X11 and the rest are off (ADR-001).
# VA-API: the Pi has no VA-API driver, but mpv compiles its libplacebo dmabuf interop only with this feature, and without it
# hardware-decoded HEVC is copied back to memory ("drm-copy") instead of shown directly ("drm", as with 0.40; ADR-021).
# cplugins off: no -rdynamic, so the binary exports only what a linked library asks for. That still includes the 64 libplacebo
# functions the system libavfilter imports for its libplacebo filter (GNU ld exports them even with --exclude-libs; checked on
# the Pi), so that filter would call the newer copy. Pi TV never uses it; mpv renders with its own libplacebo (ADR-021).
MPV_MESON_OPTS=(
  --buildtype=release --wrap-mode=nodownload --force-fallback-for=libplacebo
  -Dlibmpv=false -Dcplugins=disabled -Dtests=false -Dmanpage-build=disabled -Dhtml-build=disabled -Dpdf-build=disabled
  -Dlua=luajit -Dlibcurl=enabled -Dlcms2=enabled -Dzlib=enabled
  -Dwayland=enabled -Degl-wayland=enabled -Ddmabuf-wayland=enabled -Degl=enabled -Dgl=enabled -Dvulkan=enabled
  -Ddrm=enabled -Dgbm=enabled -Degl-drm=enabled
  -Dpipewire=enabled -Dpulse=enabled -Dalsa=enabled
  -Dx11=disabled -Dx11-clipboard=disabled -Degl-x11=disabled -Dgl-x11=disabled -Dxv=disabled
  -Dvaapi=enabled -Dvaapi-drm=enabled -Dvaapi-wayland=enabled -Dvaapi-x11=disabled
  -Dvdpau=disabled -Dcuda-hwaccel=disabled -Dcuda-interop=disabled
  -Dcaca=disabled -Dsixel=disabled -Dsdl2-video=disabled -Dsdl2-audio=disabled -Dsdl2-gamepad=disabled
  -Djack=disabled -Dopenal=disabled -Dsndio=disabled -Doss-audio=disabled
  -Dcdda=disabled -Ddvbin=disabled -Ddvdnav=disabled -Dlibbluray=disabled -Dlibarchive=disabled
  -Djavascript=disabled -Dvapoursynth=disabled -Drubberband=disabled -Dlibavdevice=disabled
  -Dlibplacebo:vulkan=enabled -Dlibplacebo:opengl=enabled -Dlibplacebo:shaderc=enabled -Dlibplacebo:glslang=disabled
  -Dlibplacebo:lcms=enabled -Dlibplacebo:libdovi=disabled -Dlibplacebo:demos=false -Dlibplacebo:tests=false
  -Dlibplacebo:bench=false
)
step_mpv_deps() {
  apt_install_if_missing "${MPV_BUILD_DEPS[@]}"
}

# checkout_pinned <url> <tag> <commit> <dir> [--recursive]: a shallow clone of <tag> whose HEAD must be <commit>.
checkout_pinned() {
  local url=$1 tag=$2 commit=$3 dir=$4 rec=()
  [ "${5:-}" = --recursive ] && rec=(--recurse-submodules --shallow-submodules)
  if [ "$(git -C "${dir}" rev-parse HEAD 2>/dev/null)" = "${commit}" ]; then return 0; fi
  rm -rf "${dir}"
  git -c advice.detachedHead=false clone --quiet --depth 1 --branch "${tag}" "${rec[@]}" "${url}" "${dir}" || die "could not clone ${url} ${tag}"
  [ "$(git -C "${dir}" rev-parse HEAD)" = "${commit}" ] || die "${url} ${tag} is not the pinned commit ${commit}; not building it"
}

step_mpv_build() {
  local digest want stamp="${MPV_PREFIX}/.pitv-build"
  if have sha256sum; then digest=$(printf '%s\n' "${MPV_MESON_OPTS[@]}" | sha256sum); else digest=$(printf '%s\n' "${MPV_MESON_OPTS[@]}" | shasum -a 256); fi
  want="mpv=${MPV_COMMIT} libplacebo=${LIBPLACEBO_COMMIT} options=${digest:0:16}"  # new pins or options: build again
  if [ -x "${MPV_PREFIX}/bin/mpv" ] && [ "$(cat "${stamp}" 2>/dev/null)" = "${want}" ]; then return 0; fi
  mark_changed
  announce "build mpv ${MPV_VERSION} with libplacebo ${LIBPLACEBO_VERSION} into ${MPV_PREFIX} (a few minutes on a Pi 5)"
  [ "${DRY_RUN}" = 1 ] && return 0
  local p missing=()
  for p in "${MPV_BUILD_DEPS[@]}"; do pkg_installed "${p}" || missing+=("${p}"); done
  [ "${#missing[@]}" -eq 0 ] || die "build dependencies missing (${missing[*]}): run pi/install.sh --only mpv-deps first (it uses sudo)"
  mkdir -p "${MPV_SRC}"
  checkout_pinned https://github.com/mpv-player/mpv.git "${MPV_VERSION}" "${MPV_COMMIT}" "${MPV_SRC}/mpv"
  mkdir -p "${MPV_SRC}/mpv/subprojects"
  checkout_pinned https://code.videolan.org/videolan/libplacebo.git "${LIBPLACEBO_VERSION}" "${LIBPLACEBO_COMMIT}" \
    "${MPV_SRC}/mpv/subprojects/libplacebo" --recursive
  local build="${MPV_SRC}/build" stage="${MPV_SRC}/stage"
  rm -rf "${build}" "${stage}"
  (cd "${MPV_SRC}/mpv" && meson setup "${build}" --prefix="${MPV_PREFIX}" "${MPV_MESON_OPTS[@]}") >"${MPV_SRC}/setup.log" 2>&1 \
    || die "meson setup failed; see ${MPV_SRC}/setup.log"
  meson compile -C "${build}" >"${MPV_SRC}/compile.log" 2>&1 || die "mpv did not compile; see ${MPV_SRC}/compile.log"
  meson install -C "${build}" --destdir "${stage}" >"${MPV_SRC}/install.log" 2>&1 || die "meson install failed; see ${MPV_SRC}/install.log"
  "${stage}${MPV_PREFIX}/bin/mpv" --no-config --version >/dev/null || die "the new mpv does not start; the old one is kept"
  # swap in one step, so a player that is running keeps its files and a failed build never leaves half an install
  printf '%s\n' "${want}" >"${stage}${MPV_PREFIX}/.pitv-build"
  rm -rf "${MPV_PREFIX}.old"
  if [ -e "${MPV_PREFIX}" ]; then mv "${MPV_PREFIX}" "${MPV_PREFIX}.old"; fi
  mkdir -p "$(dirname "${MPV_PREFIX}")"
  mv "${stage}${MPV_PREFIX}" "${MPV_PREFIX}"
  rm -rf "${MPV_PREFIX}.old" "${build}" "${stage}"
  log "$("${MPV_PREFIX}/bin/mpv" --no-config --version | head -1)"
}

step_units() {
  local udir="${HOME}/.config/systemd/user" f name
  for f in "${SCRIPT_DIR}"/systemd/*.target "${SCRIPT_DIR}"/systemd/*.service "${SCRIPT_DIR}"/systemd/*.timer; do
    [ -e "${f}" ] || continue
    name=$(basename "${f}")
    ensure_rendered "${udir}/${name}" "${f}" 0644 "" -- "PITV_ROOT=${PITV_ROOT}"
  done
  have systemctl || return 0
  if [ "${STEP_CHANGED}" = 1 ] && [ "${DRY_RUN}" != 1 ]; then
    systemctl --user daemon-reload
  fi
  if [ "${DRY_RUN}" != 1 ] && [ -d "${udir}" ]; then
    # The timer has no WantedBy dependency on the session; enable it (idempotent).
    if ! systemctl --user is-enabled pitv-ytdlp-update.timer >/dev/null 2>&1; then
      mark_changed
      systemctl --user enable --now pitv-ytdlp-update.timer || warn "could not enable the yt-dlp timer (no user bus? run again from the desktop session)"
    fi
  fi
}

# display: no screen blanking (FR-TV-09). The command is recorded in the epic notes.
step_display() {
  local stamp="${PITV_STATE_DIR}/display-blanking-disabled"
  [ -e "${stamp}" ] && return 0
  if ! have raspi-config; then
    if [ "${DRY_RUN}" = 1 ]; then mark_changed; announce "raspi-config nonint do_blanking 1"; else warn "raspi-config not found; disable screen blanking manually"; fi
    return 0
  fi
  mark_changed
  announce "raspi-config nonint do_blanking 1 (disable screen blanking)"
  [ "${DRY_RUN}" = 1 ] && return 0
  run_sudo raspi-config nonint do_blanking 1
  mkdir -p "${PITV_STATE_DIR}" && : >"${stamp}"
}

# audio: make the HDMI sink the default (user-level, WirePlumber). Best effort.
step_audio() {
  if ! have wpctl; then
    [ "${DRY_RUN}" = 1 ] || warn "wpctl not found (installed by the packages step)"
    return 0
  fi
  local status hdmi_id default_id
  status=$(wpctl status 2>/dev/null || true)
  hdmi_id=$(printf '%s\n' "${status}" | awk '/Sinks:/{s=1;next} /Sources:|Filters:|Streams:/{s=0} s && /[Hh][Dd][Mm][Ii]/ {gsub(/[*│├└─ ]/,"",$0); sub(/\..*/,"",$0); print; exit}')
  default_id=$(printf '%s\n' "${status}" | awk '/Sinks:/{s=1;next} /Sources:|Filters:|Streams:/{s=0} s && /\*/ {gsub(/[│├└─ *]/,"",$0); sub(/\..*/,"",$0); print; exit}')
  if [ -z "${hdmi_id}" ]; then warn "no HDMI audio sink found (is the TV on and connected?)"; return 0; fi
  [ "${hdmi_id}" = "${default_id}" ] && return 0
  mark_changed
  announce "set default sink to HDMI (id ${hdmi_id})"
  [ "${DRY_RUN}" = 1 ] || wpctl set-default "${hdmi_id}"
}

# Pre-generates the self-signed certificate (ECDSA P-256, 10 years) when hub.tls is true, so the first TLS start does not
# have to. The hub creates the same files itself if they are missing. Idempotent: never replaces an existing pair.
step_tls() {
  local cfg="${HOME}/.config/pitv/config.yaml" cert="${PITV_STATE_DIR}/hub-cert.pem" key="${PITV_STATE_DIR}/hub-key.pem"
  if [ "$(yaml_get "${cfg}" hub.tls)" != "true" ]; then
    log "hub.tls is off; no certificate needed"
    return 0
  fi
  if [ -f "${cert}" ] && [ -f "${key}" ]; then
    log "certificate already present"
    return 0
  fi
  if [ "${DRY_RUN}" = 1 ]; then
    log "[dry-run] would generate ${cert}"
    return 0
  fi
  have openssl || die "openssl is required for hub.tls"
  mkdir -p "${PITV_STATE_DIR}"
  ( umask 077 && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 -subj "/CN=pitv" \
    -keyout "${key}" -out "${cert}" 2>/dev/null )
  STEP_CHANGED=1
  log "generated ${cert}"
}

step_avahi() {
  local cfg="${HOME}/.config/pitv/config.yaml" name id port ver
  name=$(yaml_get "${cfg}" hub.name); name=${name:-Pi TV}
  id=$(yaml_get "${cfg}" hub.id)
  port=$(yaml_get "${cfg}" hub.port); port=${port:-8765}
  ver=$(grep -m1 '^version' "${REPO_ROOT}/hub/pyproject.toml" 2>/dev/null | sed 's/.*"\(.*\)".*/\1/' || true)
  ver=${ver:-0.0.0}
  if [ -z "${id}" ]; then
    if [ "${DRY_RUN}" = 1 ]; then id="(generated-by-config-step)"; else die "hub.id missing in ${cfg}; run the config step first"; fi
  fi
  ensure_rendered /etc/avahi/services/pitv.service "${SCRIPT_DIR}/avahi/pitv.service.in" 0644 --sudo -- \
    "HUB_NAME=${name}" "PORT=${port}" "HUB_ID=${id}" "VERSION=${ver}"
  if [ "${STEP_CHANGED}" = 1 ]; then
    # Avahi watches /etc/avahi/services itself; a reload is a harmless nudge.
    run_sudo systemctl reload avahi-daemon || run_sudo systemctl restart avahi-daemon || warn "could not reload avahi-daemon"
  fi
}

# brave (E13-S01): Brave's official apt repository with its signed keyring, then default browser.
BRAVE_KEYRING=/usr/share/keyrings/brave-browser-archive-keyring.gpg
BRAVE_LIST=/etc/apt/sources.list.d/brave-browser-release.sources
step_brave() {
  if ! pkg_installed brave-browser; then
    mark_changed
    announce "add Brave apt repository and install brave-browser"
    if [ "${DRY_RUN}" != 1 ]; then
      need_sudo
      [ -s "${BRAVE_KEYRING}" ] || run_sudo curl -fsSLo "${BRAVE_KEYRING}" https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg
      printf 'Types: deb\nURIs: https://brave-browser-apt-release.s3.brave.com/\nSuites: stable\nComponents: main\nSigned-By: %s\nArchitectures: arm64\n' "${BRAVE_KEYRING}" \
        | run_sudo tee "${BRAVE_LIST}" >/dev/null
      run_sudo apt-get update
      run_sudo apt-get install -y brave-browser || die "could not install brave-browser (is the Brave arm64 repository reachable?)"
    fi
  fi
  have xdg-settings || return 0
  [ "${DRY_RUN}" = 1 ] && return 0
  if [ "$(xdg-settings get default-web-browser 2>/dev/null)" != "brave-browser.desktop" ] && [ -e /usr/share/applications/brave-browser.desktop ]; then
    mark_changed
    announce "set Brave as the default browser"
    xdg-settings set default-web-browser brave-browser.desktop || warn "could not set the default browser"
  fi
}

# brave-extension (E13-S11): the "Pi TV" extension's two native-messaging hosts ("Play on TV" and the page-video bridge). No
# sudo. The hub loads the extension into Brave with --load-extension (it reads the folder from the marker file), so the id in
# allowed_origins follows from the folder's path.
extension_id() { # Chromium's id of an unpacked extension: the first 32 hex digits of SHA-256 of its path, 0-f written as a-p
  local hex
  if have sha256sum; then hex=$(printf '%s' "$1" | sha256sum); else hex=$(printf '%s' "$1" | shasum -a 256); fi
  printf '%s' "${hex:0:32}" | tr '0-9a-f' 'a-p'
}
step_brave_extension() {
  local ext="${PITV_ROOT}/pi/native-host/extension" hosts="${HOME}/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts"
  local wrapper="${HOME}/.local/share/pitv/pitv-page-host" marker="${HOME}/.config/pitv/browser-extension" id tmp
  # in --dry-run the files may not be deployed yet
  if [ -d "${ext}" ]; then ext=$(cd "${ext}" && pwd -P); elif [ "${DRY_RUN}" != 1 ]; then warn "no extension folder at ${ext}"; return 0; fi
  id=$(extension_id "${ext}")
  ensure_rendered "${wrapper}" "${SCRIPT_DIR}/native-host/pitv-page-host.sh.in" 0755 "" -- "PITV_ROOT=${PITV_ROOT}"
  ensure_rendered "${hosts}/tv.pitv.page.json" "${SCRIPT_DIR}/native-host/tv.pitv.page.json.in" 0644 "" -- \
    "HOST_PATH=${wrapper}" "EXTENSION_ID=${id}"
  ensure_rendered "${hosts}/tv.pitv.play.json" "${SCRIPT_DIR}/native-host/tv.pitv.play.json.in" 0644 "" -- \
    "HOST_PATH=${PITV_ROOT}/pi/native-host/pitv-play-host.py" "EXTENSION_ID=${id}"
  tmp=$(mktemp)
  printf '%s\n' "${ext}" >"${tmp}"
  ensure_file "${marker}" "${tmp}" 0644
  rm -f "${tmp}"
  if [ "${STEP_CHANGED}" = 1 ]; then
    log "the hub now loads the extension when it starts Brave: close Brave once. A copy loaded by hand in brave://extensions can be removed."
  fi
}

# mirroring (E12): UxPlay (AirPlay receiver), scrcpy and adb (Android; scrcpy is not in Trixie, so Android mirroring stays unavailable until it is installed another way). Optional packages: a missing one is a warning.
step_mirroring() {
  local p missing=()
  for p in uxplay scrcpy adb; do
    pkg_installed "${p}" && continue
    if [ "${DRY_RUN}" = 1 ] || apt-cache show "${p}" >/dev/null 2>&1; then missing+=("${p}"); else warn "package ${p} not available in apt; install it manually (docs/epics/E12)"; fi
  done
  [ "${#missing[@]}" -eq 0 ] || apt_install_if_missing "${missing[@]}"
}

# streaming (E13-S04/S05): Steam Link from apt. Moonlight needs Moonlight's own apt repository, whose setup script
# pipes to a root shell, so it is left to the owner (docs/owner-todo.md).
step_streaming() {
  apt_install_if_missing steamlink || warn "steamlink could not be installed (enable armhf multiarch? see E13-S04)"
  have moonlight || warn "moonlight-qt not installed: follow https://github.com/moonlight-stream/moonlight-docs/wiki/Installing-Moonlight-Qt (Raspberry Pi) once"
}

# vacuumtube (E13-S03): VacuumTube ships a Linux arm64 .deb (checked 2026-12-08, v2.1.1). It is Electron, so it is only
# installed as an on-demand tile, never an always-on component. The release API gives the asset URL; no checksum is
# published for the .deb, so the download is HTTPS-only and the tile stays optional.
step_vacuumtube() {
  pkg_installed vacuumtube && return 0
  mark_changed
  announce "download and install the VacuumTube arm64 .deb from github.com/shy1132/VacuumTube releases"
  [ "${DRY_RUN}" = 1 ] && return 0
  local api url tmp
  api=$(curl -fsSL https://api.github.com/repos/shy1132/VacuumTube/releases/latest) || { warn "could not reach the VacuumTube release API"; return 0; }
  url=$(printf '%s' "${api}" | grep -Eo 'https://[^"]+VacuumTube-arm64\.deb' | head -1)
  [ -n "${url}" ] || { warn "no VacuumTube arm64 .deb in the latest release; the YouTube tile will open youtube.com/tv in Brave instead (see E13-S03)"; return 0; }
  tmp=$(mktemp -d)
  curl -fsSL -o "${tmp}/vacuumtube.deb" "${url}" || { warn "VacuumTube download failed"; rm -rf "${tmp}"; return 0; }
  run_sudo apt-get install -y "${tmp}/vacuumtube.deb" || warn "VacuumTube install failed"
  rm -rf "${tmp}"
}

# retro-games (E13-S09, opt-in: `install.sh --only retro-games`): RetroArch and a few libretro cores from Debian, and the ES-DE
# arm64 AppImage (the frontend; no Debian package exists). Not yet verified on the Pi (the spike needs the owner's gamepad and a Wayland
# check), so the AppImage URL and its SHA-256 are given by you, not guessed: take them from the ES-DE release page (arm64 AppImage,
# v3.4.1 or newer) and run
#   PITV_ESDE_URL=https://.../ES-DE_aarch64.AppImage PITV_ESDE_SHA256=<hex> pi/install.sh --only retro-games
# Nothing from this stack is always on; the tile (pi/config/apps.retro-games.example.yaml) starts it on demand.
ESDE_DIR=${HOME}/.local/opt/es-de
step_retro_games() {
  local p opt=()
  apt_install_if_missing retroarch libretro-core-info
  # cores that exist in Debian Trixie (8/16-bit systems and handhelds); a PlayStation core is not packaged there
  for p in libretro-gambatte libretro-mgba libretro-snes9x libretro-nestopia libretro-genesisplusgx libretro-bsnes-mercury-balanced; do
    pkg_installed "${p}" && continue
    if [ "${DRY_RUN}" = 1 ] || apt-cache show "${p}" >/dev/null 2>&1; then opt+=("${p}"); else warn "package ${p} not available in apt"; fi
  done
  [ "${#opt[@]}" -eq 0 ] || apt_install_if_missing "${opt[@]}"
  if [ -x "${ESDE_DIR}/ES-DE.AppImage" ]; then return 0; fi
  mark_changed
  announce "install the ES-DE arm64 AppImage into ${ESDE_DIR}"
  [ "${DRY_RUN}" = 1 ] && return 0
  if [ -z "${PITV_ESDE_URL:-}" ] || [ -z "${PITV_ESDE_SHA256:-}" ]; then
    warn "set PITV_ESDE_URL and PITV_ESDE_SHA256 to the ES-DE arm64 AppImage from its release page (it is checked before it is installed), then run this step again"
    STEP_CHANGED=0
    return 0
  fi
  local tmp got
  tmp=$(mktemp -d)
  curl -fsSL -o "${tmp}/ES-DE.AppImage" "${PITV_ESDE_URL}" || { warn "ES-DE download failed"; rm -rf "${tmp}"; return 0; }
  if have sha256sum; then got=$(sha256sum "${tmp}/ES-DE.AppImage" | cut -d' ' -f1); else got=$(shasum -a 256 "${tmp}/ES-DE.AppImage" | cut -d' ' -f1); fi
  if [ "${got}" != "${PITV_ESDE_SHA256}" ]; then warn "ES-DE checksum mismatch (got ${got}); not installed"; rm -rf "${tmp}"; return 0; fi
  mkdir -p "${ESDE_DIR}"
  mv "${tmp}/ES-DE.AppImage" "${ESDE_DIR}/ES-DE.AppImage"
  chmod 0755 "${ESDE_DIR}/ES-DE.AppImage"
  rm -rf "${tmp}"
}

# ------------------------------------------------------------------ main ---

main() {
  preflight
  [ "${DRY_RUN}" = 1 ] && printf 'DRY RUN: nothing will be changed\n'
  log "Pi TV installer: root=${PITV_ROOT} steps=${ONLY:-all} skip=${SKIP:-none}"

  # Ask for sudo once, up front, if any selected step needs it.
  local s t need=0
  for s in "${ALL_STEPS[@]}"; do
    step_selected "${s}" || continue
    for t in "${SUDO_STEPS[@]}"; do [ "${t}" = "${s}" ] && need=1; done
  done
  [ "${need}" = 1 ] && need_sudo

  local changed_steps=() unchanged_steps=()
  for s in "${ALL_STEPS[@]}"; do
    step_selected "${s}" || continue
    printf '==> %s\n' "${s}"
    STEP_CHANGED=0
    "step_${s//-/_}"
    if [ "${STEP_CHANGED}" = 1 ]; then changed_steps+=("${s}"); printf '    %s: changed\n' "${s}"
    else unchanged_steps+=("${s}"); printf '    %s: already done\n' "${s}"; fi
  done

  printf '\nSummary: changed=[%s] already-done=[%s]\n' "${changed_steps[*]:-}" "${unchanged_steps[*]:-}"
  if [ "${DRY_RUN}" != 1 ] && [ "${#changed_steps[@]}" -gt 0 ] && csv_has "$(IFS=,; echo "${changed_steps[*]}")" uinput; then
    printf 'Note: group membership (input) takes effect after the next login; reboot when convenient.\n'
  fi
}

main "$@"
