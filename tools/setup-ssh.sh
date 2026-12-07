#!/usr/bin/env bash
# One-time: key login to the Pi + `Host pitv` block in ~/.ssh/config (E03-S01).
# Usage: tools/setup-ssh.sh [user] [host]   (default host: pitv.local). Asks for the Pi password once.
set -euo pipefail

PI_USER=${1:-${USER}}
PI_HOST=${2:-pitv.local}
KEY="${HOME}/.ssh/id_ed25519"
CFG="${HOME}/.ssh/config"

mkdir -p "${HOME}/.ssh" && chmod 700 "${HOME}/.ssh"
[ -f "${KEY}" ] || ssh-keygen -t ed25519 -N '' -f "${KEY}"

if ! grep -qx '# >>> pitv >>>' "${CFG}" 2>/dev/null; then
  {
    printf '\n# >>> pitv >>>\n'
    printf 'Host pitv\n  HostName %s\n  User %s\n  ControlMaster auto\n  ControlPath ~/.ssh/cm-%%r@%%h:%%p\n  ControlPersist 10m\n' "${PI_HOST}" "${PI_USER}"
    printf '# <<< pitv <<<\n'
  } >>"${CFG}"
  echo "added Host pitv to ${CFG}"
else
  echo "Host pitv already in ${CFG}"
fi

if ssh -o BatchMode=yes -o ConnectTimeout=5 pitv true 2>/dev/null; then
  echo "key login already works"
else
  ssh-copy-id -i "${KEY}.pub" "${PI_USER}@${PI_HOST}"
fi
ssh -o BatchMode=yes pitv true && echo "OK: ssh pitv works without a password"
