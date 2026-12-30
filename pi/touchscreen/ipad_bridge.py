"""Private HTTPS companion to the loopback touchscreen service."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import ipaddress
import json
import math
from pathlib import Path
import secrets
import ssl
import threading
import time

ORIGIN = "https://tfernandez1985.github.io"
CONFIG = Path.home() / ".config/jeep-command/ipad"
NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def private_ip(value):
    ip = ipaddress.IPv4Address(value)
    if not any(ip in subnet for subnet in NETWORKS):
        raise ValueError("Use the Pi address on your private Wi-Fi network")
    return str(ip)


def numeric(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


class Companion:
    def __init__(self, desktop, address, clock=time.monotonic):
        self.desktop = desktop
        self.address = address
        self.clock = clock
        self.lock = threading.RLock()
        self.code = self.token = ""
        self.deadline = self.tries = 0
        self.seen = self.gps_until = self.tilt_until = -math.inf
        self.gps = self.tilt = {}

    def local_info(self):
        with self.lock:
            return {"url": self.address, "connected": self.clock()-self.seen < 5}

    def invite(self):
        with self.lock:
            self.code = f"{secrets.randbelow(10**8):08d}"
            self.deadline = self.clock()+120
            self.tries = 5
            return dict(self.local_info(), code=self.code, seconds=120)

    def end_session(self):
        with self.lock:
            acknowledged = self.desktop.bank.release() if self.token else True
            self.code = self.token = ""
            self.seen = self.gps_until = self.tilt_until = -math.inf
            return acknowledged

    def pair(self, code):
        if (not self.code or self.clock() >= self.deadline or self.tries <= 0):
            raise PermissionError("Tap Pair iPad on the Pi for a new code")
        self.tries -= 1
        if not isinstance(code, str) or not hmac.compare_digest(self.code.encode(), code.encode()):
            raise PermissionError("Incorrect pairing code")
        self.end_session()
        self.token = secrets.token_urlsafe(32)
        return {"token": self.token}

    def take_sensors(self, data):
        now = self.clock()
        self.gps_until = self.tilt_until = -math.inf
        gps, tilt = data.get("gps"), data.get("tilt")
        if (isinstance(gps, dict) and numeric(gps.get("age"), 0, 30)
                and numeric(gps.get("latitude"), -90, 90) and numeric(gps.get("longitude"), -180, 180)):
            self.gps = {k:gps[k] for k in ("latitude", "longitude")}
            self.gps.update(status="iPad GPS", fix=2)
            for key, low, high in [("accuracy_m",0,100000), ("elevation_ft",-2000,100000),
                                   ("course_deg",0,360), ("speed_mph",0,1500)]:
                if numeric(gps.get(key), low, high):
                    self.gps[key] = gps[key]
            self.gps_until = now + 30 - gps["age"]
        if (isinstance(tilt, dict) and numeric(tilt.get("age"),0,3)
                and all(numeric(tilt.get(k),-180,180) for k in ("pitch_deg","roll_deg"))):
            self.tilt = {k:tilt[k] for k in ("pitch_deg","roll_deg")}
            self.tilt["status"] = "iPad tilt"
            self.tilt_until = now + 3 - tilt["age"]

    def sensors(self):
        with self.lock:
            now = self.clock()
            linked = now-self.seen < 5
            return {"gps": self.gps.copy() if linked and now < self.gps_until else {"status":"Waiting for iPad GPS"},
                    "imu": self.tilt.copy() if linked and now < self.tilt_until else {"status":"Waiting for iPad tilt"}}

    def dispatch(self, path, data, auth):
        with self.lock:
            if path == "/ipad/pair":
                return self.pair(data.get("code"))
            if not self.token or not hmac.compare_digest(auth.encode(), ("Bearer "+self.token).encode()):
                raise PermissionError("Pair this dashboard on the Pi touchscreen")
            if path == "/ipad/live":
                self.take_sensors(data)
                self.seen = self.clock()
                return {"relays":self.desktop.bank.snapshot(True), "obd":self.desktop.obd.snapshot()}
            if path == "/ipad/relay":
                if type(data.get("channel")) is not int:
                    raise ValueError("Choose a relay channel from 1 to 4")
                return self.desktop.bank.change(data["channel"],data.get("on"),data.get("revision"))
            if path == "/ipad/all-off":
                return self.desktop.bank.change()
            if path == "/ipad/aircraft":
                if "enabled" in data:
                    return self.desktop.receiver.change(data["enabled"])
                return self.desktop.receiver.status()
            if path == "/ipad/disconnect":
                confirmed = self.end_session()
                return {"ok":True, "off_confirmed":confirmed}
            raise KeyError(path)


class PrivateHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status, data):
        body = json.dumps(data, allow_nan=False).encode() if data is not None else b""
        self.send_response(status)
        if self.headers.get("Origin") == ORIGIN:
            self.send_header("Access-Control-Allow-Origin", ORIGIN)
            self.send_header("Access-Control-Allow-Methods","POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers","Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Private-Network","true")
        self.send_header("Vary","Origin")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        allowed = self.headers.get("Origin") == ORIGIN
        self.reply(204 if allowed else 403, None)

    def do_GET(self):
        self.reply(200 if self.path == "/" else 404, {"service":"Jeep Command iPad bridge"})

    def do_POST(self):
        if self.headers.get("Origin") != ORIGIN:
            self.reply(403,{"error":"Open the Jeep Command GitHub Pages dashboard"})
            return
        try:
            n = int(self.headers.get("Content-Length","0"))
            if self.headers.get_content_type() != "application/json" or not 0 < n <= 3072:
                raise ValueError("Expected a small JSON object")
            data = json.loads(self.rfile.read(n))
            if not isinstance(data,dict):
                raise ValueError("Expected a JSON object")
            result = self.server.companion.dispatch(self.path,data,self.headers.get("Authorization",""))
            self.reply(200, result)
        except PermissionError as exc:
            self.reply(401,{"error":str(exc)})
        except (ValueError,UnicodeError,RecursionError) as exc:
            self.reply(400,{"error":"Invalid dashboard input" if not isinstance(exc, ValueError) else str(exc)[:160]})
        except (RuntimeError,OSError) as exc:
            self.reply(409,{"error":str(exc)})
        except KeyError:
            self.reply(404,{"error":"Unknown endpoint"})

    def log_message(self,*args):
        pass


class PrivateServer(ThreadingHTTPServer):
    # Do the TLS handshake in the request thread, with a bounded timeout.
    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(5)
        try:
            return self.tls.wrap_socket(conn,server_side=True,do_handshake_on_connect=False),address
        except BaseException:
            conn.close()
            raise


@contextmanager
def serve(desktop):
    config = CONFIG / "address"
    desktop.companion = None
    desktop.bridge_error = ""
    server = None
    if config.is_file():
        try:
            host = private_ip(config.read_text().strip())
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.minimum_version = ssl.TLSVersion.TLSv1_2
            tls.load_cert_chain(CONFIG / "server.pem")
            server = PrivateServer((host,8443), PrivateHandler)
            server.tls = tls
            desktop.companion = server.companion = Companion(desktop,f"https://{host}:8443")
            worker = threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
        except (ValueError,OSError) as exc:
            desktop.bridge_error = f"iPad bridge unavailable: {exc}. Check Wi-Fi and rerun setup-ipad.sh."
    try:
        yield
    finally:
        if server:
            server.shutdown()
            server.server_close()
            worker.join()
            desktop.companion.end_session()
