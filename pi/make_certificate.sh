#!/usr/bin/env bash
# Run on your own Pi. Private keys never leave the Pi.
set -euo pipefail
cd "$(dirname "$0")"
IP="${1:-}"
python3 - "$IP" <<'PY'
import ipaddress,sys
try:
    assert ipaddress.IPv4Address(sys.argv[1]).is_private
except (ValueError,AssertionError):sys.exit('Usage: bash make_certificate.sh YOUR_PI_PRIVATE_IP')
PY
umask 077
mkdir -p certs
cd certs
if [[ -e ca.key || -e ca.crt ]]; then
  [[ -f ca.key && -f ca.crt ]] || { echo "Incomplete CA pair. Restore it before proceeding."; exit 1; }
else
  openssl req -x509 -newkey rsa:3072 -sha256 -nodes -keyout ca.key -out ca.crt -days 1825 -subj '/CN=Jeep Command Local CA' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign'
fi
openssl req -new -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=$IP"
printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:%s\n' "$IP" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 365 -sha256 -extfile server.ext
openssl x509 -in ca.crt -outform DER -out JeepCommand-CA.cer
echo "Transfer ONLY certs/JeepCommand-CA.cer to your tablet. Keep ca.key and server.key private."
