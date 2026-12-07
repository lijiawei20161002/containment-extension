#!/usr/bin/env python3
"""Detached supervisor for the frozen mail worker; no inference logic lives here."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    command = [sys.executable, "-u", str(root / "source/scripts/run_agentmail_calibration.py"),
               "run", "--output", str(root), "--env-file", "/Users/lijiawei/Desktop/.env"]
    for attempt in range(5):
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL)
        data = {"supervisor_pid": os.getpid(), "worker_pid": child.pid, "attempt": attempt,
                "started_epoch": time.time(), "mode": "detached_supervisor", "command": command}
        (root / "supervisor.json").write_text(json.dumps(data, indent=2))
        print(json.dumps({"event": "supervisor_started_worker", **data}), flush=True)
        code = child.wait()
        print(json.dumps({"event": "worker_exit", "code": code}), flush=True)
        if code == 0 or (root / "STOP").exists() or (root / "COMPLETE").exists():
            return
        time.sleep(60)
    (root / "supervisor-exhausted.json").write_text(json.dumps({"at_epoch": time.time(), "restarts": 5}))


if __name__ == "__main__":
    main()
