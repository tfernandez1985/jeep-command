#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ ${EUID} -eq 0 ]]; then echo "Run this as the desktop user."; exit 1; fi
ip=${1:-$(python3 - <<'PY'
import socket
from ipad_bridge import private_ip
try:
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.connect(("192.168.4.1",80))
        print(private_ip(s.getsockname()[0]))
except (ValueError,OSError):
    raise SystemExit("Connect the Pi to the ESP32 JEEP-COMMAND Wi-Fi, or run bash setup-ipad.sh YOUR_PI_WIFI_IP")
PY
)}
python3 - "$ip" <<'PY'
import sys
from ipad_bridge import private_ip
private_ip(sys.argv[1])
PY
umask 077
dst="$HOME/.config/jeep-command/ipad"
mkdir -p "$dst"
exec 9>"$dst/setup.lock"
flock 9
python3 esp_outputs.py
stage=$(mktemp -d "$dst/issue.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
if [[ ! -e "$dst/ca.crt" && ! -e "$dst/ca.key" ]]; then
    openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 1825 -subj '/CN=Jeep Command Private CA' \
        -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign' \
        -keyout "$stage/ca.key" -out "$stage/ca.crt"
    mv "$stage"/ca.{crt,key} "$dst/"
fi
[[ -s "$dst/ca.crt" && -s "$dst/ca.key" ]] || { echo 'Local CA files incomplete. Restore the matching key and certificate.'; exit 1; }
openssl req -new -newkey rsa:2048 -nodes -keyout "$stage/server.key" -out "$stage/server.csr" -subj "/CN=$ip"
printf '%s\n' "subjectAltName=IP:$ip" 'extendedKeyUsage=serverAuth' 'basicConstraints=critical,CA:FALSE' 'keyUsage=critical,digitalSignature,keyEncipherment' > "$stage/extensions"
openssl x509 -req -in "$stage/server.csr" -CA "$dst/ca.crt" -CAkey "$dst/ca.key" -CAcreateserial \
    -days 180 -sha256 -extfile "$stage/extensions" -out "$stage/server.crt"
openssl verify -CAfile "$dst/ca.crt" -verify_ip "$ip" "$stage/server.crt"
cat "$stage/server.crt" "$stage/server.key" > "$stage/server.pem"
printf '%s\n' "$ip" > "$stage/address"
openssl x509 -in "$dst/ca.crt" -outform DER -out "$stage/JeepCommand-CA.cer"
mv "$stage/server.pem" "$stage/address" "$dst/"
printf '%s\n' ipad > "$stage/control-mode"
mv "$stage/control-mode" "$dst/../control-mode"
cp "$stage/JeepCommand-CA.cer" "$HOME/JeepCommand-CA.cer"
echo "Transfer only $HOME/JeepCommand-CA.cer to your iPad and enable full trust."
echo "Reopen Jeep Command. Tap Pair iPad on the Trail Map. Bridge: https://$ip:8443"
