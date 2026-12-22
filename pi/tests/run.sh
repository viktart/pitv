#!/usr/bin/env bash
# Offline tests for pi/lib/common.sh and the user-level installer steps.
# Runs on macOS and Linux with no Pi: `pi/tests/run.sh`
# shellcheck disable=SC2015,SC2030,SC2031,SC1091  # subshell-scoped env and A&&B||C reporting are intentional
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PI_DIR=$(cd "${HERE}/.." && pwd)
FAILS=0
PASSES=0

ok()   { PASSES=$((PASSES + 1)); printf '  ok   %s\n' "$1"; }
fail() { FAILS=$((FAILS + 1)); printf '  FAIL %s\n' "$1"; }
check() { # check <description> <command...>
  local d=$1; shift
  if "$@" >/dev/null 2>&1; then ok "${d}"; else fail "${d}"; fi
}

SANDBOX=$(mktemp -d)
trap 'rm -rf "${SANDBOX}"' EXIT

# ---- common.sh helpers -------------------------------------------------
(
  export HOME="${SANDBOX}/home1"; mkdir -p "${HOME}"
  export PITV_LOG_FILE="${SANDBOX}/log"
  # shellcheck source=../lib/common.sh
  . "${PI_DIR}/lib/common.sh"

  f="${SANDBOX}/autostart"
  printf '/usr/bin/lwrespawn /usr/bin/wf-panel-pi\n/usr/bin/kanshi' >"${f}"   # no trailing newline
  blk="${SANDBOX}/block"; printf 'line one\nline two\n' >"${blk}"

  STEP_CHANGED=0; ensure_block "${f}" "${blk}"
  [ "${STEP_CHANGED}" = 1 ] || { echo "block not added"; exit 1; }
  grep -q '^/usr/bin/kanshi$' "${f}" || { echo "existing content damaged"; exit 1; }
  [ "$(grep -c '^# >>> pitv >>>$' "${f}")" = 1 ] || { echo "marker begin count"; exit 1; }

  before=$(cksum <"${f}")
  STEP_CHANGED=0; ensure_block "${f}" "${blk}"
  [ "${STEP_CHANGED}" = 0 ] || { echo "second ensure_block changed something"; exit 1; }
  [ "$(cksum <"${f}")" = "${before}" ] || { echo "file changed on no-op"; exit 1; }

  printf 'line one\nCHANGED\n' >"${blk}"
  STEP_CHANGED=0; ensure_block "${f}" "${blk}"
  [ "${STEP_CHANGED}" = 1 ] && grep -q CHANGED "${f}" && ! grep -q 'line two' "${f}" \
    || { echo "block not updated in place"; exit 1; }
  [ "$(grep -c '^# >>> pitv >>>$' "${f}")" = 1 ] || { echo "duplicate block"; exit 1; }

  remove_block "${f}"
  ! grep -q pitv "${f}" && grep -q kanshi "${f}" || { echo "remove_block"; exit 1; }
) && ok "marker blocks: add, idempotent, update in place, remove" || fail "marker blocks"

(
  export HOME="${SANDBOX}/home2"; mkdir -p "${HOME}"
  . "${PI_DIR}/lib/common.sh"
  printf 'a=@ONE@ b=@TWO@\n' >"${SANDBOX}/t.in"
  render_template "${SANDBOX}/t.in" "${SANDBOX}/t.out" 'ONE=x|y&z' 'TWO=2'
  [ "$(cat "${SANDBOX}/t.out")" = 'a=x|y&z b=2' ]
) && ok "render_template escapes sed metacharacters" || fail "render_template"

(
  export HOME="${SANDBOX}/home3"; mkdir -p "${HOME}"
  . "${PI_DIR}/lib/common.sh"
  printf 'a=@ONE@\n' >"${SANDBOX}/t2.in"
  ! (render_template "${SANDBOX}/t2.in" "${SANDBOX}/t2.out" 'TWO=2') 2>/dev/null
) && ok "render_template rejects unreplaced placeholders" || fail "render_template placeholders"

(
  . "${PI_DIR}/lib/common.sh"
  printf 'hub:\n  id: "abc-123"\n  name: "Pi TV"  # comment\n  port: 8765\nplayback:\n  max_height: 1080\n' >"${SANDBOX}/c.yaml"
  [ "$(yaml_get "${SANDBOX}/c.yaml" hub.id)" = abc-123 ]
  [ "$(yaml_get "${SANDBOX}/c.yaml" hub.name)" = "Pi TV" ]
  [ "$(yaml_get "${SANDBOX}/c.yaml" hub.port)" = 8765 ]
  [ "$(yaml_get "${SANDBOX}/c.yaml" playback.max_height)" = 1080 ]
  [ -z "$(yaml_get "${SANDBOX}/c.yaml" hub.missing)" ]
) && ok "yaml_get reads the seed config" || fail "yaml_get"

(
  export HOME="${SANDBOX}/home7"; mkdir -p "${HOME}"
  export PITV_LOG_FILE="${SANDBOX}/log"
  . "${PI_DIR}/lib/common.sh"
  printf 'payload\n' >"${SANDBOX}/src.bin"
  want=$(sha256_of "${SANDBOX}/src.bin")
  fetch_verified "file://${SANDBOX}/src.bin" "${want}" "${SANDBOX}/good.bin"
  cmp -s "${SANDBOX}/src.bin" "${SANDBOX}/good.bin" || { echo "matching download not kept"; exit 1; }
  ! fetch_verified "file://${SANDBOX}/src.bin" "0000${want#0000}x" "${SANDBOX}/bad.bin" 2>/dev/null || { echo "mismatch accepted"; exit 1; }
  [ ! -e "${SANDBOX}/bad.bin" ] || { echo "mismatched file left behind"; exit 1; }
  ! fetch_verified "file://${SANDBOX}/missing.bin" "${want}" "${SANDBOX}/gone.bin" 2>/dev/null || { echo "failed download accepted"; exit 1; }
  [ ! -e "${SANDBOX}/gone.bin" ] || { echo "failed download left a file"; exit 1; }
) && ok "fetch_verified keeps a matching file and drops a mismatch or failed download" || fail "fetch_verified"

# ---- installer: user-level steps are idempotent -------------------------
export PITV_TEST_MODE=1
H="${SANDBOX}/home4"; mkdir -p "${H}/.config/labwc"
printf '/usr/bin/kanshi\n' >"${H}/.config/labwc/autostart"
run_install() { HOME="${H}" PITV_LOG_FILE="${H}/install.log" "${PI_DIR}/install.sh" "$@"; }

run_install --only config,session,units >"${SANDBOX}/run1.txt" 2>&1 || { cat "${SANDBOX}/run1.txt"; fail "first install run"; }
check "first run changed config/session/units" grep -q 'changed=\[config session units\]' "${SANDBOX}/run1.txt"
check "config.yaml seeded with hub.id" grep -q 'id: "' "${H}/.config/pitv/config.yaml"
check "autostart block present, user lines kept" bash -c "grep -q 'systemctl --user start pitv-session.target' '${H}/.config/labwc/autostart' && grep -q kanshi '${H}/.config/labwc/autostart'"
check "units rendered (no placeholders left)" bash -c "! grep -rq '@PITV_ROOT@' '${H}/.config/systemd/user' && grep -q 'ExecStart=${H}/pitv/hub/.venv/bin/pitv-hub' '${H}/.config/systemd/user/pitv-hub.service'"

hash_tree() { (cd "${H}" && find .config -type f -print0 | sort -z | xargs -0 cksum); }
before=$(hash_tree)
run_install --only config,session,units >"${SANDBOX}/run2.txt" 2>&1 || { cat "${SANDBOX}/run2.txt"; fail "second install run"; }
after=$(hash_tree)
[ "${before}" = "${after}" ] && ok "second run leaves every file byte-identical" || fail "second run changed files"
check "second run reports everything already done" grep -q 'changed=\[\] already-done=\[config session units\]' "${SANDBOX}/run2.txt"

# ---- dry-run changes nothing ------------------------------------------------
H2="${SANDBOX}/home5"; mkdir -p "${H2}"
HOME="${H2}" "${PI_DIR}/install.sh" --dry-run >"${SANDBOX}/dry.txt" 2>&1 || { cat "${SANDBOX}/dry.txt"; fail "dry-run exit"; }
check "dry-run prints the plan" grep -q 'DRY RUN' "${SANDBOX}/dry.txt"
[ -z "$(find "${H2}" -type f 2>/dev/null)" ] && ok "dry-run created no files" || fail "dry-run wrote files"
check "dry-run plans the Flex Launcher install" grep -q 'install Flex Launcher' "${SANDBOX}/dry.txt"
check "dry-run plans the hub's uv sync" grep -q 'uv sync --frozen --no-dev --extra linux in' "${SANDBOX}/dry.txt"
check "hub environment comes after uv and before the pitvctl link" bash -c "'${PI_DIR}/install.sh' --list | tr '\n' ' ' | grep -q ' uv .* hub .* cli '"

check "unknown step is rejected" bash -c "! '${PI_DIR}/install.sh' --dry-run --only nope"
check "--list names the steps" bash -c "'${PI_DIR}/install.sh' --list | grep -qx uinput"

# ---- uninstall removes user-level changes and keeps data by default -------------
H3="${SANDBOX}/home6"; mkdir -p "${H3}/.config/systemd/user" "${H3}/.config/labwc" "${H3}/.config/pitv"
printf '[Unit]\n' >"${H3}/.config/systemd/user/pitv-hub.service"
printf 'keep me\n# >>> pitv >>>\nstuff\n# <<< pitv <<<\n' >"${H3}/.config/labwc/autostart"
printf 'x' >"${H3}/.config/pitv/config.yaml"
HOME="${H3}" "${PI_DIR}/uninstall.sh" </dev/null >"${SANDBOX}/un.txt" 2>&1 || { cat "${SANDBOX}/un.txt"; fail "uninstall exit"; }
[ ! -e "${H3}/.config/systemd/user/pitv-hub.service" ] && ok "uninstall removed the unit" || fail "unit still there"
! grep -q 'pitv >>>' "${H3}/.config/labwc/autostart" && grep -q 'keep me' "${H3}/.config/labwc/autostart" && ok "uninstall removed only the marker block" || fail "marker block handling"
[ -e "${H3}/.config/pitv/config.yaml" ] && ok "uninstall kept ~/.config/pitv without --purge-config" || fail "config deleted"
HOME="${H3}" "${PI_DIR}/uninstall.sh" --purge-config </dev/null >/dev/null 2>&1
[ ! -e "${H3}/.config/pitv" ] && ok "--purge-config deletes the config" || fail "purge-config"

# ---- opt-in steps (E13-S09): a plain run skips retro-games, --only runs it ------------------------------------
H3="${SANDBOX}/home-optin"; mkdir -p "${H3}"
HOME="${H3}" "${PI_DIR}/install.sh" --dry-run >"${SANDBOX}/optin-default.txt" 2>&1 || fail "default dry-run exit (opt-in)"
check "a plain run does not touch the opt-in retro-games step" bash -c "! grep -q 'retro-games' '${SANDBOX}/optin-default.txt'"
HOME="${H3}" "${PI_DIR}/install.sh" --dry-run --only retro-games >"${SANDBOX}/optin-only.txt" 2>&1 || fail "--only retro-games dry-run exit"
check "--only retro-games runs it and plans RetroArch" grep -q 'apt install: .*retroarch' "${SANDBOX}/optin-only.txt"
check "--only retro-games plans the ES-DE AppImage" grep -q 'ES-DE arm64 AppImage' "${SANDBOX}/optin-only.txt"
check "--list names the opt-in step" bash -c "'${PI_DIR}/install.sh' --list | grep -qx retro-games"
check "--only with another step does not run it" bash -c "! HOME='${H3}' '${PI_DIR}/install.sh' --dry-run --only config | grep -q retro-games"

# ---- mpv 0.42 build (E04-S13, opt-in): deps need sudo, the build does not ------------------------------------
check "a plain run does not build mpv" bash -c "! grep -qE 'mpv-(deps|build)' '${SANDBOX}/optin-default.txt'"
HOME="${H3}" "${PI_DIR}/install.sh" --dry-run --only mpv-deps,mpv-build >"${SANDBOX}/mpv-build.txt" 2>&1 || fail "--only mpv-deps,mpv-build dry-run exit"
check "mpv-deps plans the build packages" grep -q 'apt install: .*libavcodec-dev.*libcurl4-openssl-dev' "${SANDBOX}/mpv-build.txt"
check "mpv-build plans the pinned build into ~/.local/opt/mpv" grep -q "build mpv v0.42.0 with libplacebo v7.387.0 into ${H3}/.local/opt/mpv" "${SANDBOX}/mpv-build.txt"
check "mpv-deps comes before mpv-build" bash -c "'${PI_DIR}/install.sh' --list | tr '\n' ' ' | grep -q ' mpv-deps mpv-build'"
check "only mpv-deps asks for sudo" bash -c "grep -q '^SUDO_STEPS=.* mpv-deps' '${PI_DIR}/install.sh' && ! grep -q '^SUDO_STEPS=.*mpv-build' '${PI_DIR}/install.sh'"
check "mpv build turns X11 off (ADR-001)" grep -q -- '-Dx11=disabled' "${PI_DIR}/install.sh"
check "mpv build is not linked with -rdynamic (cplugins off)" grep -q -- '-Dcplugins=disabled' "${PI_DIR}/install.sh"
check "mpv build keeps VA-API on: it carries the zero-copy HEVC path (dmabuf interop)" bash -c "grep -q -- '-Dvaapi=enabled' '${PI_DIR}/install.sh' && grep -q 'libva-dev' '${PI_DIR}/install.sh'"
H7="${SANDBOX}/home-mpv"; mkdir -p "${H7}/.local/opt/mpv/bin" "${H7}/.cache/pitv/mpv-build"
printf '#!/bin/sh\n' >"${H7}/.local/opt/mpv/bin/mpv"
HOME="${H7}" "${PI_DIR}/uninstall.sh" </dev/null >"${SANDBOX}/un-mpv.txt" 2>&1 || { cat "${SANDBOX}/un-mpv.txt"; fail "uninstall exit (mpv)"; }
[ ! -e "${H7}/.local/opt/mpv" ] && [ ! -e "${H7}/.cache/pitv/mpv-build" ] && ok "uninstall removes Pi TV's own mpv and its build cache" || fail "mpv build left behind"


# ---- labwc rc.xml block must be well-formed XML (a "--" inside a comment made labwc reject the whole rc.xml and
# ---- show the red "Config errors detected" banner over the video, 2026-12-21) ---------------------------------
check "labwc rc block is well-formed XML (no '--' inside comments)" python3 -I -c \
  'import sys, xml.etree.ElementTree as ET; ET.fromstring("<r>" + open(sys.argv[1]).read() + "</r>")' "${PI_DIR}/labwc/rc-pitv.xml.block"

# ---- the page-video extension (E13-S11): manifests, wrapper and marker, without sudo ----------------------------
H8="${SANDBOX}/home-ext"; mkdir -p "${H8}/.config/pitv"
mkdir -p "${H8}/pitv/pi/native-host/extension"
HOME="${H8}" "${PI_DIR}/install.sh" --only brave-extension >"${SANDBOX}/ext1.txt" 2>&1 || { cat "${SANDBOX}/ext1.txt"; fail "brave-extension exit"; }
EXT_DIR=$(cd "${H8}/pitv/pi/native-host/extension" && pwd -P)
EXT_ID=$(python3 -I -c 'import hashlib,sys; print("".join(chr(97+int(c,16)) for c in hashlib.sha256(sys.argv[1].encode()).hexdigest()[:32]))' "${EXT_DIR}")
NMH="${H8}/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts"
check "both host manifests allow exactly the extension's id" bash -c "grep -q 'chrome-extension://${EXT_ID}/' '${NMH}/tv.pitv.page.json' && grep -q 'chrome-extension://${EXT_ID}/' '${NMH}/tv.pitv.play.json'"
check "the manifests are valid JSON with absolute host paths" python3 -I -c 'import json,sys,os; assert all(os.path.isabs(json.load(open(p))["path"]) for p in sys.argv[1:])' "${NMH}/tv.pitv.page.json" "${NMH}/tv.pitv.play.json"
check "the page host wrapper is executable and uses the hub's Python" bash -c "test -x '${H8}/.local/share/pitv/pitv-page-host' && grep -q '${H8}/pitv/hub/.venv/bin/python' '${H8}/.local/share/pitv/pitv-page-host'"
check "the marker tells the hub which folder to load" grep -qx "${EXT_DIR}" "${H8}/.config/pitv/browser-extension"
HOME="${H8}" "${PI_DIR}/install.sh" --only brave-extension >"${SANDBOX}/ext2.txt" 2>&1 || fail "brave-extension second run exit"
check "a second run changes nothing" grep -q 'changed=\[\] already-done=\[brave-extension\]' "${SANDBOX}/ext2.txt"
check "brave-extension needs no sudo" bash -c "! grep -q '^SUDO_STEPS=.*brave-extension' '${PI_DIR}/install.sh'"
HOME="${H8}" "${PI_DIR}/uninstall.sh" </dev/null >"${SANDBOX}/un-ext.txt" 2>&1 || { cat "${SANDBOX}/un-ext.txt"; fail "uninstall exit (extension)"; }
check "uninstall removes the manifests, the wrapper and the marker" bash -c "! ls '${NMH}'/tv.pitv.*.json '${H8}/.local/share/pitv/pitv-page-host' '${H8}/.config/pitv/browser-extension' >/dev/null 2>&1"

printf '\n%d passed, %d failed\n' "${PASSES}" "${FAILS}"
[ "${FAILS}" = 0 ]
