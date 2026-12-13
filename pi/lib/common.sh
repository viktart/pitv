#!/usr/bin/env bash
# Shared helpers for pi/install.sh and the other pi/ scripts.
# Source this file; do not execute it. Compatible with bash 3.2 (macOS) so that
# the helpers can be unit-tested on the Mac (pi/tests/run.sh).
#
# Conventions
#   * Every mutating helper honours DRY_RUN=1 (print the change, do nothing).
#   * Every mutating helper calls mark_changed when it changes (or would change)
#     something; a step with no mark_changed calls reports "already done".
#   * sudo is only used through run_sudo, which steps call explicitly.

# shellcheck disable=SC2034  # variables are consumed by the sourcing script
PITV_MARK_BEGIN='# >>> pitv >>>'
PITV_MARK_END='# <<< pitv <<<'

: "${DRY_RUN:=0}"
: "${PITV_STATE_DIR:=${HOME}/.local/state/pitv}"
: "${PITV_LOG_FILE:=${PITV_STATE_DIR}/install.log}"
STEP_CHANGED=0
SUDO_READY=0

_ts() { date '+%Y-%m-%dT%H:%M:%S%z'; }

_log_file() {
  [ "${DRY_RUN}" = 1 ] && return 0
  mkdir -p "$(dirname "${PITV_LOG_FILE}")" 2>/dev/null || return 0
  printf '%s %s\n' "$(_ts)" "$*" >>"${PITV_LOG_FILE}" 2>/dev/null || true
}

log()  { printf '  %s\n' "$*"; _log_file "INFO  $*"; }
warn() { printf '  warning: %s\n' "$*" >&2; _log_file "WARN  $*"; }
die()  { printf 'error: %s\n' "$*" >&2; _log_file "ERROR $*"; exit 1; }

# Print a planned change in dry-run mode, otherwise log it.
announce() {
  if [ "${DRY_RUN}" = 1 ]; then printf '  [dry-run] %s\n' "$*"; else log "$*"; fi
}

mark_changed() { STEP_CHANGED=1; }

have() { command -v "$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------- sudo -----

# Ask for the sudo password once (interactive). Safe to call repeatedly.
need_sudo() {
  [ "${DRY_RUN}" = 1 ] && return 0
  [ "${SUDO_READY}" = 1 ] && return 0
  if sudo -n true 2>/dev/null; then SUDO_READY=1; return 0; fi
  if [ ! -t 0 ]; then
    die "sudo needs a password and there is no terminal. Run the installer yourself in a terminal on the Pi (or via 'ssh -t pitv')."
  fi
  log "sudo password required for system changes"
  sudo -v || die "sudo authentication failed"
  SUDO_READY=1
}

run_sudo() {
  if [ "${DRY_RUN}" = 1 ]; then printf '  [dry-run] sudo %s\n' "$*"; return 0; fi
  need_sudo
  _log_file "SUDO  $*"
  sudo "$@"
}

# ------------------------------------------------------------ files --------

# file_matches <path> <content-file>: 0 if path exists and has identical bytes.
file_matches() {
  [ -f "$1" ] && cmp -s "$1" "$2"
}

# ensure_file <dest> <src> [mode] [--sudo]
# Install <src> at <dest> when missing or different.
ensure_file() {
  local dest=$1 src=$2 mode=${3:-0644} use_sudo=${4:-}
  if file_matches "${dest}" "${src}"; then return 0; fi
  mark_changed
  announce "write ${dest}"
  [ "${DRY_RUN}" = 1 ] && return 0
  # `install -D` is GNU-only; mkdir -p keeps the helper usable on macOS tests.
  if [ "${use_sudo}" = "--sudo" ]; then
    run_sudo mkdir -p "$(dirname "${dest}")"
    run_sudo install -m "${mode}" "${src}" "${dest}"
  else
    mkdir -p "$(dirname "${dest}")"
    install -m "${mode}" "${src}" "${dest}"
  fi
}

# ensure_symlink <link> <target> [--sudo]
# Points <link> at <target> (absolute); a no-op when it already does.
ensure_symlink() {
  local link=$1 target=$2 use_sudo=${3:-}
  if [ -L "${link}" ] && [ "$(readlink "${link}")" = "${target}" ]; then return 0; fi
  mark_changed
  announce "link ${link} -> ${target}"
  [ "${DRY_RUN}" = 1 ] && return 0
  if [ "${use_sudo}" = "--sudo" ]; then
    run_sudo ln -sfn "${target}" "${link}"
  else
    mkdir -p "$(dirname "${link}")"
    ln -sfn "${target}" "${link}"
  fi
}

# render_template <src> <out> VAR=value ...
# Replaces @VAR@ placeholders. Values must not contain '|' or newlines.
render_template() {
  local src=$1 out=$2 pair key val
  shift 2
  cp "${src}" "${out}"
  for pair in "$@"; do
    key=${pair%%=*}
    val=${pair#*=}
    # escape sed replacement metacharacters
    val=$(printf '%s' "${val}" | sed -e 's/[\\&|]/\\&/g')
    sed -e "s|@${key}@|${val}|g" "${out}" >"${out}.tmp" && mv "${out}.tmp" "${out}"
  done
  if grep -q '@[A-Z_][A-Z_]*@' "${out}"; then
    die "unreplaced placeholder in ${src}: $(grep -o '@[A-Z_][A-Z_]*@' "${out}" | sort -u | tr '\n' ' ')"
  fi
}

# ensure_rendered <dest> <template> [mode] [--sudo] -- VAR=value ...
ensure_rendered() {
  local dest=$1 tmpl=$2 mode=$3 use_sudo=$4
  shift 5
  local tmp
  tmp=$(mktemp)
  render_template "${tmpl}" "${tmp}" "$@"
  ensure_file "${dest}" "${tmp}" "${mode}" "${use_sudo}"
  rm -f "${tmp}"
}

# ------------------------------------------------------ marker blocks ------

# Print <file> with the pitv marker block removed (stdout).
_strip_block() {
  awk -v b="${PITV_MARK_BEGIN}" -v e="${PITV_MARK_END}" '
    $0 == b { skip = 1; next }
    $0 == e { skip = 0; next }
    !skip   { print }
  ' "$1"
}

# ensure_block <file> <content-file>
# Keeps exactly one "# >>> pitv >>>" ... "# <<< pitv <<<" block in <file> with the
# given content. Text outside the block is never touched. Creates the file if
# needed. The block is appended at the end when it does not exist yet.
# Same idea for XML files (labwc rc.xml): keeps one "<!-- >>> pitv >>> -->" ... "<!-- <<< pitv <<< -->" block
# just before the closing tag <root-close>. Text outside the block is never touched. The file must already exist.
ensure_xml_block() {
  local file=$1 content=$2 close=$3 new
  [ -f "${file}" ] || { warn "${file} does not exist; skipping"; return 0; }
  new=$(mktemp)
  awk -v c="${content}" -v close_tag="${close}" -v b="<!-- >>> pitv >>> -->" -v e="<!-- <<< pitv <<< -->" '
    function emit(   line) { print b; while ((getline line < c) > 0) print line; close(c); print e }
    $0 == b { skip = 1; if (!done) { emit(); done = 1 } ; next }
    $0 == e { skip = 0; next }
    skip    { next }
    !done && index($0, close_tag) { emit(); done = 1 }
    { print }
  ' "${file}" >"${new}"
  if cmp -s "${file}" "${new}"; then rm -f "${new}"; return 0; fi
  mark_changed
  announce "update marker block in ${file}"
  if [ "${DRY_RUN}" = 1 ]; then rm -f "${new}"; return 0; fi
  cp -p "${file}" "${file}.pitv-bak" 2>/dev/null || true
  cat "${new}" >"${file}"
  rm -f "${new}"
}

ensure_block() {
  local file=$1 content=$2 new current
  new=$(mktemp)
  if [ -f "${file}" ]; then
    if grep -qxF "${PITV_MARK_BEGIN}" "${file}"; then
      # replace in place, keeping the block's position
      awk -v b="${PITV_MARK_BEGIN}" -v e="${PITV_MARK_END}" -v c="${content}" '
        $0 == b { print; while ((getline line < c) > 0) print line; close(c); skip = 1; next }
        $0 == e { skip = 0; print; next }
        !skip   { print }
      ' "${file}" >"${new}"
    else
      cp "${file}" "${new}"
      # make sure the previous content ends with a newline before appending
      [ -s "${new}" ] && [ -n "$(tail -c1 "${new}")" ] && printf '\n' >>"${new}"
      { printf '%s\n' "${PITV_MARK_BEGIN}"; cat "${content}"; printf '%s\n' "${PITV_MARK_END}"; } >>"${new}"
    fi
    current=${file}
  else
    { printf '%s\n' "${PITV_MARK_BEGIN}"; cat "${content}"; printf '%s\n' "${PITV_MARK_END}"; } >"${new}"
    current=/dev/null
  fi
  if cmp -s "${current}" "${new}"; then rm -f "${new}"; return 0; fi
  mark_changed
  announce "update marker block in ${file}"
  if [ "${DRY_RUN}" = 1 ]; then rm -f "${new}"; return 0; fi
  mkdir -p "$(dirname "${file}")"
  [ -f "${file}" ] && cp -p "${file}" "${file}.pitv-bak" 2>/dev/null || true
  cat "${new}" >"${file}"
  rm -f "${new}"
}

# remove_block <file>: used by uninstall (E14).
remove_block() {
  local file=$1 new
  [ -f "${file}" ] || return 0
  grep -qxF "${PITV_MARK_BEGIN}" "${file}" || return 0
  mark_changed
  announce "remove marker block from ${file}"
  [ "${DRY_RUN}" = 1 ] && return 0
  new=$(mktemp)
  _strip_block "${file}" >"${new}"
  cat "${new}" >"${file}"
  rm -f "${new}"
}

# ------------------------------------------------------------- apt ---------

pkg_installed() {
  dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'
}

# apt_install_if_missing pkg...  (needs sudo only when something is missing)
apt_install_if_missing() {
  local missing=() p
  for p in "$@"; do
    if [ "${DRY_RUN}" = 1 ] && ! have dpkg-query; then missing+=("${p}"); continue; fi
    pkg_installed "${p}" || missing+=("${p}")
  done
  [ "${#missing[@]}" -eq 0 ] && return 0
  mark_changed
  announce "apt install: ${missing[*]}"
  [ "${DRY_RUN}" = 1 ] && return 0
  run_sudo apt-get install -y --no-install-recommends "${missing[@]}" \
    || die "apt could not install: ${missing[*]} (check the package name on Debian Trixie and your apt sources)"
}

# ------------------------------------------------------------- downloads ---

sha256_of() {
  if have sha256sum; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

# fetch_verified <url> <sha256> <dest>: download over HTTPS and keep the file only if its SHA-256 matches.
# Returns 1 (and leaves no file) on a failed download or a mismatch, with a warning saying which.
fetch_verified() {
  local url=$1 want=$2 dest=$3 got
  if ! curl -fsSL --proto '=https,file' --max-time 300 -o "${dest}" "${url}"; then
    rm -f "${dest}"; warn "download failed: ${url}"; return 1
  fi
  got=$(sha256_of "${dest}")
  if [ "${got}" != "${want}" ]; then
    rm -f "${dest}"; warn "checksum mismatch for ${url}: expected ${want}, got ${got}"; return 1
  fi
}

# ------------------------------------------------------------- misc --------

# user_in_group <user> <group>
user_in_group() {
  id -nG "$1" 2>/dev/null | tr ' ' '\n' | grep -qx "$2"
}

# yaml_get <file> <dotted.key>: minimal reader for the installer's seed config
# (two-level maps, scalar values). Prints the value or nothing.
yaml_get() {
  local file=$1 key=$2 top sub
  top=${key%%.*}
  sub=${key#*.}
  [ -f "${file}" ] || return 0
  awk -v top="${top}" -v sub_="${sub}" '
    /^[^ #][^:]*:/ { cur = $1; sub(/:$/, "", cur); next }
    cur == top {
      line = $0
      sub(/^[ \t]+/, "", line)
      split(line, kv, ":")
      if (kv[1] == sub_) {
        v = line; sub(/^[^:]*:[ \t]*/, "", v); sub(/[ \t]*#.*$/, "", v)
        gsub(/^"|"$/, "", v); print v; exit
      }
    }
  ' "${file}"
}

new_uuid() {
  if [ -r /proc/sys/kernel/random/uuid ]; then cat /proc/sys/kernel/random/uuid
  elif have uuidgen; then uuidgen | tr '[:upper:]' '[:lower:]'
  else python3 -c 'import uuid; print(uuid.uuid4())'
  fi
}
