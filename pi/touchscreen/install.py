#!/usr/bin/env python3
"""Upgrade the installed seven-inch Pi desktop app, preserving map packages and settings."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root=Path.home()/".local/share/jeep-command"
source=Path(__file__).resolve().parent
if os.geteuid()==0:
    raise SystemExit("Run as your normal Pi desktop user.")
if not all((root/n).is_file() for n in ("aircraft.py","relays.py","obd.py","map-assets/flock.js","index.html","desktop.py")):
    raise SystemExit("Install the full updated Jeep_Command_Pi_Desktop.zip first, then run its setup-ipad.sh.")
lockfile=Path.home()/".cache/jeep-command/desktop.lock"
lockfile.parent.mkdir(parents=True,exist_ok=True)
with lockfile.open("a") as lock:
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Close Jeep Command on the Pi and run the installer again.")
    updates={name:(source/name).read_bytes() for name in ("desktop.py","esp_outputs.py","ipad_bridge.py","setup-ipad.sh")}
    for name,patch in json.loads((source/"touchscreen.json").read_text()).items():
        data=(root/name).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        if digest==patch["updated"]:
            continue
        if digest!=patch["original"]:
            raise SystemExit("This touchscreen version differs. Use the full updated Pi ZIP to preserve compatible map and hardware code.")
        lines=data.decode().splitlines(keepends=True)
        for start,end,replacement in reversed(patch["changes"]):
            lines[start:end]=[replacement]
        data="".join(lines).encode()
        if hashlib.sha256(data).hexdigest()!=patch["updated"]:
            raise SystemExit("Update integrity check failed for "+name)
        updates[name]=data
    for name,data in updates.items():
        stage=(root/name).with_suffix(".ipad-update")
        stage.write_bytes(data)
        stage.replace(root/name)
    subprocess.run(["bash",str(root/"setup-ipad.sh"),*sys.argv[1:]],check=True)
