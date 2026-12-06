#!/usr/bin/env bash
# Démonstration sur des services de test déjà liés à 127.0.0.1.
set -euo pipefail
export LC_ALL=C

if [[ $# != 2 || ! $1 =~ ^[0-9]+$ || ! $2 =~ ^[0-9]+$ ]]; then
  printf '%s\n' 'Usage: bash tests/check_private_ssh.sh PORT_WEB PORT_API' >&2
  exit 1
fi
web_port=$1
api_port=$2
account=$(id -un)
if ! sshd_binary=$(command -v sshd); then
  printf '%s\n' 'Le binaire OpenSSH sshd est requis pour ce test' >&2
  exit 1
fi
tmp=$(mktemp -d "$HOME/.lifepilot-ssh.XXXXXX")
sshd_pid=
cleanup() {
  if [[ -S "$tmp/control" ]]; then
    ssh -F /dev/null -p "$ssh_port" -l "$account" -S "$tmp/control" -O exit 127.0.0.1 >/dev/null 2>&1 || true
  fi
  if [[ -n "$sshd_pid" ]]; then
    kill "$sshd_pid" 2>/dev/null || true
    wait "$sshd_pid" 2>/dev/null || true
  fi
  rm -rf "$tmp"
}
trap cleanup EXIT

# Les trois ports du banc d'essai sont distincts et réservés à la boucle locale.
read -r ssh_port forwarded_web forwarded_api < <(python3 - <<'PY'
import socket
from contextlib import ExitStack

with ExitStack() as stack:
    sockets = [stack.enter_context(socket.socket()) for _ in range(3)]
    for sock in sockets:
        sock.bind(("127.0.0.1", 0))
    print(*(sock.getsockname()[1] for sock in sockets))
PY
)
ssh-keygen -q -t ed25519 -N '' -f "$tmp/host"
ssh-keygen -q -t ed25519 -N '' -f "$tmp/client"
printf '[127.0.0.1]:%s %s\n' "$ssh_port" "$(cat "$tmp/host.pub")" > "$tmp/known_hosts"
cat > "$tmp/sshd_config" <<CONFIG
Port $ssh_port
ListenAddress 127.0.0.1
HostKey "$tmp/host"
PidFile none
UsePAM no
AuthorizedKeysFile "$tmp/client.pub"
AllowUsers $account
CONFIG
sed -e "s/^Match User lifepilot-tunnel$/Match User $account/" \
    -e "s/127\.0\.0\.1:3000 127\.0\.0\.1:8000/127.0.0.1:$web_port 127.0.0.1:$api_port/" \
    docs/examples/lifepilot-tunnel.sshd.conf >> "$tmp/sshd_config"

"$sshd_binary" -t -f "$tmp/sshd_config"
"$sshd_binary" -D -e -f "$tmp/sshd_config" > "$tmp/server.log" 2>&1 &
sshd_pid=$!
for _ in {1..50}; do
  if grep -q 'Server listening on' "$tmp/server.log"; then break; fi
  if ! kill -0 "$sshd_pid" 2>/dev/null; then cat "$tmp/server.log" >&2; exit 1; fi
  sleep 0.1
done

client=(ssh -F /dev/null -p "$ssh_port" -i "$tmp/client" -l "$account"
  -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
  -o "UserKnownHostsFile=$tmp/known_hosts" -o GlobalKnownHostsFile=/dev/null
  -o ConnectTimeout=5 -o ExitOnForwardFailure=yes)
if ! "${client[@]}" -fNT -M -S "$tmp/control" \
  -L "127.0.0.1:$forwarded_web:127.0.0.1:$web_port" \
  -L "127.0.0.1:$forwarded_api:127.0.0.1:$api_port" 127.0.0.1; then
  cat "$tmp/server.log" >&2
  exit 1
fi

web_status=$(curl --noproxy '*' -fsS --max-time 10 -o /dev/null -w '%{http_code}' \
  "http://127.0.0.1:$forwarded_web/login")
test "$web_status" = 200
curl --noproxy '*' -fsS --max-time 10 "http://127.0.0.1:$forwarded_api/health" |
  python3 -c 'import json, sys; assert json.load(sys.stdin)["status"] == "ok"'

expect_refusal() {
  local error=$1
  shift
  if timeout 10 "${client[@]}" "$@" > "$tmp/refusal.log" 2>&1; then
    printf '%s\n' 'Une demande SSH interdite a été autorisée' >&2
    exit 1
  fi
  grep -Ei "$error" "$tmp/refusal.log"
}

# Le démon de test est joignable, mais son port est hors de PermitOpen.
expect_refusal 'administratively prohibited' -W "127.0.0.1:$ssh_port" 127.0.0.1
expect_refusal 'remote port forwarding failed' -NT -R "127.0.0.1:0:127.0.0.1:$api_port" 127.0.0.1
expect_refusal 'open failed|session request failed' 127.0.0.1 true
printf '%s\n' 'Tunnel SSH, accès Web/API et refus des redirections supplémentaires vérifiés'
