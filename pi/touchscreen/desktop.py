#!/usr/bin/env python3
"""Run the dashboard and its sensor service for one graphical session."""
from contextlib import closing, nullcontext
import json
import fcntl
import hmac
import os
import re
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer

import ipad_bridge
from esp_outputs import EspOutputs
import hardware
import trailmaps
from obd import Reader
from relays import RelayBank
from aircraft import AircraftReceiver
import server as sensors


class DesktopHandler(sensors.Handler):
    def live(self, heartbeat=False):
        data = sensors.snapshot()
        if self.server.ipad_mode:
            data.update(self.server.companion.sensors() if self.server.companion else
                        {"gps":{"status":"Waiting for iPad bridge"},"imu":{"status":"Waiting for iPad bridge"}})
        data.update(ipad_mode=self.server.ipad_mode, bridge_error=self.server.bridge_error,
                    relays=self.server.bank.snapshot(heartbeat and not self.server.ipad_mode), obd=self.server.obd.snapshot())
        return data

    def do_GET(self):
        if self.path == "/api/aircraft":
            self.send_json(dict(self.server.receiver.status(), gps=self.live()["gps"]))
        elif self.path == "/api/trail/maps":
            self.send_json(self.server.map_catalog.refresh())
        elif match := re.fullmatch(r"/api/trail/tile/([a-f0-9]{20})/(\d{1,2})/(\d{1,8})/(\d{1,8})", self.path):
            package = self.server.map_catalog.get(match[1])
            z, x, y = map(int, match.groups()[1:])
            try:
                tile = package.tile(z,x,y) if package and z <= 24 and max(x,y) < 2**z else None
            except trailmaps.PACKAGE_ERRORS:
                tile = None
            if tile:
                mime, body = tile
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "private, max-age=86400")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404, "Offline tile unavailable")
        elif self.path == "/api/status":
            self.send_json(self.live())
        elif self.path == "/api/hardware":
            with self.server.config_lock:
                self.send_json({"ports": hardware.ports(), "bauds": hardware.BAUDS,
                                "saved": self.server.cfg, "active": self.server.active_cfg,
                                "esp": self.server.bank.public_settings() if isinstance(self.server.bank,EspOutputs) else None})
        else:
            super().do_GET()

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        supplied = self.headers.get("X-Jeep-Session", "").encode()
        if self.headers.get("Origin") != origin or not hmac.compare_digest(
            supplied, self.server.session.encode()
        ):
            self.send_json({"error": "Open Jeep Command from the desktop icon."}, 403)
            return
        if self.path == "/api/desktop/close":
            self.server.bank.close()
            self.server.quit_event.set()
            self.send_json({"ok": True})
        elif self.path == "/api/ipad/invite":
            if self.server.companion:
                self.send_json(self.server.companion.invite())
            else:
                self.send_json({"error":self.server.bridge_error or "Run bash setup-ipad.sh and reopen Jeep Command"},409)
        elif self.path == "/api/relay" and self.server.ipad_mode:
            self.send_json({"error":"Use the paired iPad for the four light switches."},409)
        elif self.path == "/api/live":
            self.send_json(self.live(heartbeat=True))
        elif self.path == "/api/imu/zero":
            super().do_POST()
        elif self.path in ("/api/relay", "/api/all-off", "/api/obd-settings", "/api/esp-settings", "/api/aircraft"):
            try:
                if self.path == "/api/all-off":
                    result = self.server.bank.change()
                else:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 2048:
                        raise ValueError("Invalid settings or relay command")
                    data = json.loads(self.rfile.read(length))
                    if not isinstance(data, dict):
                        raise ValueError("Expected an object")
                    if self.path == "/api/aircraft":
                        result = self.server.receiver.change(data.get("enabled"))
                    elif self.path == "/api/esp-settings":
                        if not isinstance(self.server.bank,EspOutputs):
                            raise ValueError("Wireless controller is disabled in direct GPIO mode.")
                        result=self.server.bank.update_settings(data.get("address"),data.get("token"))
                    elif self.path == "/api/relay":
                        if type(data.get("channel")) is not int:
                            raise ValueError("Choose a relay channel")
                        result = self.server.bank.change(data["channel"], data.get("on"), data.get("revision"))
                    else:
                        with self.server.config_lock:
                            result = hardware.save_obd(data.get("port"), data.get("baud"))
                            self.server.cfg = result
                self.send_json(result)
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
            except (RuntimeError, OSError) as exc:
                self.send_json({"error": str(exc)}, 409)
        else:
            self.send_error(404)


def run_dashboard():
    browser = shutil.which("chromium") or shutil.which("chromium-browser")
    if not browser:
        raise RuntimeError("Install Chromium on Raspberry Pi OS with Desktop, then open Jeep Command again.")
    state = Path.home() / ".cache" / "jeep-command"
    state.mkdir(parents=True, exist_ok=True)
    with (state / "desktop.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # A second tap must not start another sensor service or kiosk.
        port = int(os.environ.get("JEEP_PORT", "8765"))
        imu_address = int(os.environ.get("JEEP_IMU_ADDRESS", "0x68"), 0)
        cfg = hardware.load()
        try:
            http = ThreadingHTTPServer(("127.0.0.1", port), DesktopHandler)
        except OSError as error:
            raise RuntimeError(f"Cannot open port {port}. Close the previous Jeep Command window and try again.\n{error}") from error

        mode_file = ipad_bridge.CONFIG.parent / "control-mode"
        mode = mode_file.read_text().strip() if mode_file.is_file() else "pi"
        if mode not in {"pi","ipad","gpio"}:
            raise ValueError("Unknown Jeep Command control mode")
        ipad_mode = mode=="ipad"
        with http, closing(RelayBank(cfg["relay_pins"]) if mode=="gpio" else EspOutputs()) as bank, closing(AircraftReceiver()) as receiver:
            http.receiver = receiver
            http.map_catalog = trailmaps.Catalog()
            http.bank = bank
            http.config_lock = threading.Lock()
            http.cfg = http.active_cfg = cfg
            http.obd = Reader(cfg["obd_port"], cfg["obd_baud"])
            if cfg["obd_port"] == "off":
                http.obd.update("USB OBD disabled in Settings")
            else:
                threading.Thread(target=http.obd.run, daemon=True).start()
            http.session = secrets.token_urlsafe(32)
            http.quit_event = threading.Event()
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, lambda *_: http.quit_event.set())
            http.ipad_mode = ipad_mode
            http.companion = None
            http.bridge_error = ""
            with ipad_bridge.serve(http) if ipad_mode else nullcontext():
                if not http.ipad_mode:
                    threading.Thread(target=sensors.gps_worker, args=("127.0.0.1", 2947), daemon=True).start()
                    threading.Thread(target=sensors.imu_worker, args=(1, imu_address), daemon=True).start()
                worker = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
                worker.start()
                profile = Path.home() / ".local/share/jeep-command-live-browser"
                url = f"http://127.0.0.1:{http.server_port}/#desktop={http.session}&view={'trail' if http.ipad_mode else 'home'}"
                try:
                    with subprocess.Popen([
                        browser, "--kiosk", "--no-first-run", "--no-default-browser-check",
                        "--password-store=basic",  # Local dashboard uses no website logins.
                        "--disable-session-crashed-bubble", "--disable-background-mode",
                        f"--user-data-dir={profile}", f"--app={url}"
                    ]) as window:
                        try:
                            while window.poll() is None and not http.quit_event.wait(0.15):
                                bank.watchdog()
                            if window.returncode and not http.quit_event.is_set():
                                raise RuntimeError("Chromium closed unexpectedly. Open Jeep Command from the Pi desktop.")
                        finally:
                            bank.close()
                            if window.poll() is None:
                                window.terminate()
                                try:
                                    window.wait(timeout=5)
                                except subprocess.TimeoutExpired:
                                    window.kill()
                finally:
                    http.shutdown()
                    worker.join()


if __name__ == "__main__":
    try:
        run_dashboard()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Jeep Command: {exc}", file=sys.stderr)
        if shutil.which("zenity"):
            subprocess.run(["zenity", "--error", "--title=Jeep Command", "--text", str(exc)])
        elif shutil.which("xmessage"):
            subprocess.run(["xmessage", "-center", str(exc)])
        sys.exit(1)
