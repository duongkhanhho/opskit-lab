#!/usr/bin/env bash
# Create or destroy the OrbStack lab for opskit-lab: web01, db01, backup01.
#
#   scripts/orb-lab.sh create    # create missing machines, install sshd, authorize your key
#   scripts/orb-lab.sh destroy   # delete the three machines (their files are lost)
#
# Runs on the Mac. PUBKEY=/path/to/key.pub overrides ~/.ssh/id_ed25519.pub.
# Safe to run again: existing machines are kept, packages and keys are not duplicated.
set -euo pipefail

MACHINES=(web01 db01 backup01)
DISTRO=ubuntu:noble
PUBKEY=${PUBKEY:-$HOME/.ssh/id_ed25519.pub}
LAB_USER=$(id -un) # OrbStack creates a Linux user with the same name as the macOS user

# Runs as root inside each machine, from stdin. Arguments: user, public key, packages.
# shellcheck disable=SC2016  # single-quoted on purpose: expanded inside the machine
SETUP='
set -euo pipefail
user=$1 key=$2
shift 2
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openssh-server rsync python3 python3-apt "$@" >/dev/null
systemctl enable --now ssh

home=$(getent passwd "$user" | cut -d: -f6)
group=$(id -gn "$user")
install -d -m 0700 -o "$user" -g "$group" "$home/.ssh"
auth=$home/.ssh/authorized_keys
touch "$auth"
grep -qxF "$key" "$auth" || printf "%s\n" "$key" >>"$auth"
# sshd ignores authorized_keys that other users can write.
chown "$user:$group" "$auth"
chmod 0600 "$auth"
'

# web01 also gets test data for backups: 200 files of 50 KB in /srv/data.
# shellcheck disable=SC2016  # single-quoted on purpose: expanded inside the machine
WEB_DATA='
set -euo pipefail
mkdir -p /srv/data
for i in $(seq -w 1 200); do
  f=/srv/data/file$i.bin
  [ -e "$f" ] || head -c 51200 /dev/urandom >"$f"
done
'

log() { printf '[orb-lab] %s\n' "$*" >&2; }

exists() { orb info "$1" >/dev/null 2>&1; }

create() {
  [[ -r $PUBKEY ]] || { log "public key not found: $PUBKEY (set PUBKEY=...)"; exit 1; }
  local key name packages
  key=$(<"$PUBKEY")
  for name in "${MACHINES[@]}"; do
    if exists "$name"; then
      log "$name: exists"
    else
      log "$name: creating ($DISTRO)"
      orb create "$DISTRO" "$name"
    fi
    packages=()
    # nginx on web01, so the lab has a service whose port 80 is expected.
    [[ $name == web01 ]] && packages=(nginx)
    log "$name: installing ${packages[*]:-base packages} and sshd, authorizing $PUBKEY"
    # ${a[@]+"${a[@]}"}: an empty array is "unbound" under set -u in macOS bash 3.2.
    orb -m "$name" -u root bash -s -- "$LAB_USER" "$key" ${packages[@]+"${packages[@]}"} <<<"$SETUP"
  done
  log "web01: test data in /srv/data"
  orb -m web01 -u root bash -s <<<"$WEB_DATA"
  log "done: try 'ssh web01.orb.local hostname'"
}

destroy() {
  local name
  for name in "${MACHINES[@]}"; do
    if exists "$name"; then
      log "$name: deleting"
      orb delete -f "$name"
    fi
  done
}

case ${1:-} in
  create) create ;;
  destroy) destroy ;;
  *)
    echo "usage: $0 create|destroy" >&2
    exit 2
    ;;
esac
