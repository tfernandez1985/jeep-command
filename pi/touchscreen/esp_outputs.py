"""Drive the installed ESP32 lighting firmware. Only the active dashboard renews its heartbeat."""
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from ipad_bridge import CONFIG, private_ip
from relays import TIMEOUT

SETTINGS = CONFIG / "esp.json"


def configure():
    try:
        prior = json.loads(SETTINGS.read_text())
    except FileNotFoundError:
        prior = {}
    default = prior.get("address","192.168.4.1")
    address = private_ip(input(f"ESP32 IP address [{default}]: ").strip() or default)
    secret = getpass.getpass("Existing ESP32 controller token (hidden; Enter keeps saved token): ") or prior.get("token","")
    save_settings(address,secret)


def save_settings(address,secret):
    if not isinstance(address,str):
        raise ValueError("Enter the controller's private IPv4 address")
    address=private_ip(address.strip())
    if not isinstance(secret,str) or not re.fullmatch(r"[!-~]{12,128}",secret):
        raise ValueError("Enter the existing ESP32 controller token (12–128 printable characters)")
    SETTINGS.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=SETTINGS.parent,delete=False) as out:
        stage=Path(out.name)
        try:
            json.dump({"address":address,"token":secret},out)
        except BaseException:
            stage.unlink(missing_ok=True)
            raise
    try:
        stage.replace(SETTINGS)
    finally:
        stage.unlink(missing_ok=True)
    return {"address":address,"token":secret}



class EspOutputs:
    def __init__(self):
        self.lock = threading.RLock()
        self.last_seen = self.updated = None
        self.revision = 0
        self.states = None
        self.supported = [True,True,True,False]
        self.initialized = self.owned = self.closed = False
        self.status = "Waiting for Jeep Command"
        self.config = {}
        try:
            self.config = json.loads(SETTINGS.read_text())
            private_ip(self.config["address"])
            if not re.fullmatch(r"[!-~]{12,128}",self.config["token"]):
                raise ValueError()
        except (OSError,KeyError,TypeError,ValueError):
            self.config = {}
            self.status = "Open Settings to connect the ESP32"

    def public_settings(self):
        with self.lock:
            return {"address":self.config.get("address","192.168.4.1"),
                    "has_token":bool(self.config.get("token"))}

    def update_settings(self,address,secret):
        with self.lock:
            if self.closed:
                raise RuntimeError("Dashboard is closing")
            if secret=="" and address==self.config.get("address"):
                secret=self.config.get("token","")
            if self.owned:
                self._stop()
            self.config=save_settings(address,secret)
            self._fail("Connecting to ESP32")
            return self.public_settings()

    def _request(self,path,body=None,probe=False):
        conn=http.client.HTTPConnection(self.config["address"],timeout=.75)
        try:
            headers={"Authorization":"Bearer "+self.config["token"]}
            payload=None
            if body is not None:
                headers["Content-Type"]="application/json"
                # The installed sketch compares this canonical JSON byte for byte.
                payload=json.dumps(body,separators=(",",":"))
            conn.request("GET" if body is None else "POST","/api/"+path,payload,headers)
            resp=conn.getresponse()
            raw=resp.read(4097)
            if probe and resp.status==400:
                return None
            if resp.status==401:
                raise RuntimeError("ESP32 rejected its token. Check the controller token in Settings.")
            if resp.status!=200 or len(raw)>4096:
                raise RuntimeError(f"ESP32 returned HTTP {resp.status}")
            outputs=json.loads(raw).get("outputs")
            if not isinstance(outputs,list) or len(outputs) not in (4,8) or not all(type(v) is bool for v in outputs):
                raise ValueError("Unexpected ESP32 output state")
            return outputs[:4]
        except (OSError,http.client.HTTPException,ValueError,AttributeError) as exc:
            raise RuntimeError("ESP32 unavailable. Check JEEP-COMMAND Wi-Fi, its IP and token.") from exc
        finally:
            conn.close()

    def _set(self,states):
        if self.states!=states:
            self.revision+=1
        self.states=states
        self.updated=time.monotonic()
        self.status="ESP32 connected" if self.supported[3] else "ESP32 connected · fourth output unassigned in firmware"

    def _fail(self,problem):
        if self.states is not None:
            self.revision+=1
        self.states=self.updated=None
        self.initialized=False
        self.status=str(problem)

    def _stop(self):
        self.last_seen=None
        acknowledged=True
        try:
            if self.owned and self.config:
                self._set(self._request("all-off",{}))
        except RuntimeError as exc:
            self._fail(exc)
            acknowledged=False
        finally:
            self.owned=self.initialized=False
        return acknowledged

    def watchdog(self):
        with self.lock:
            if self.last_seen is not None and time.monotonic()-self.last_seen>=TIMEOUT:
                self._stop()
                self._fail("Dashboard heartbeat expired")

    def snapshot(self,heartbeat=False):
        with self.lock:
            self.watchdog()
            if heartbeat and self.config and not self.closed:
                self.last_seen=time.monotonic()
                try:
                    if not self.initialized:
                        # Establish a known OFF state. Probe the fourth channel only
                        # after the existing controller confirms that all are off.
                        self.owned=True
                        states=self._request("all-off",{})
                        if any(states):
                            raise RuntimeError("ESP32 did not confirm all outputs off")
                        fourth=self._request("relay",{"channel":3,"on":False},probe=True)
                        self.supported[3]=fourth is not None
                        self.initialized=True
                        self._set(fourth or states)
                    else:
                        self._set(self._request("state"))
                except RuntimeError as exc:
                    self._fail(exc)
            known=self.states is not None and self.updated is not None and time.monotonic()-self.updated<3.5
            return {"ready":known,"states":list(self.states) if known else None,
                    "supported":self.supported.copy(),"backend":"esp32","pins":[],
                    "status":self.status,"revision":self.revision}

    def change(self,channel=None,enabled=None,revision=None):
        with self.lock:
            self.watchdog()
            if self.closed or not self.config:
                raise RuntimeError(self.status)
            if channel is not None:
                if type(channel) is not int or not 1<=channel<=4 or type(enabled) is not bool or type(revision) is not int:
                    raise ValueError("Invalid light command")
                if not self.supported[channel-1]:
                    raise ValueError("This channel is unassigned in the ESP32 firmware")
                if not self.initialized or not self.snapshot()["ready"] or revision!=self.revision:
                    raise RuntimeError("Refresh ESP32 state and tap again")
            try:
                states=(self._request("all-off",{}) if channel is None else
                        self._request("relay",{"channel":channel-1,"on":enabled}))
                if (channel is None and any(states)) or (channel is not None and states[channel-1]!=enabled):
                    raise RuntimeError("ESP32 did not confirm the requested output")
                self._set(states)
                self.revision+=1
                return self.snapshot()
            except RuntimeError as exc:
                self._fail(exc)
                raise

    def release(self):
        with self.lock:
            return self._stop()

    def close(self):
        with self.lock:
            if not self.closed:
                self._stop()
                self.closed=True


if __name__=="__main__":
    configure()
