"""
Standalone detached server launcher for Windows.
Keeps the FastAPI portal running independently after closing Antigravity or terminals.
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT_DIR / "venv" / "Scripts" / "python.exe"
LOG_DIR = ROOT_DIR / "logs"
LOG_FILE = LOG_DIR / "portal.log"
PID_FILE = ROOT_DIR / "portal.pid"
URL = "http://127.0.0.1:8000/health"


def is_running() -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(URL, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> int:
    if is_running():
        print("Portal is already running at http://127.0.0.1:8000/")
        return 0

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_handle = open(LOG_FILE, "a", encoding="utf-8")

    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW

    proc = subprocess.Popen(
        [
            str(VENV_PYTHON),
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=str(ROOT_DIR),
        stdout=log_handle,
        stderr=log_handle,
        stdin=subprocess.DEVNULL,
        creationflags=creation_flags,
        close_fds=True,
    )

    PID_FILE.write_text(str(proc.pid), encoding="utf-8")

    for _ in range(40):
        if is_running():
            print(f"Portal started independently (PID {proc.pid}) at http://127.0.0.1:8000/")
            return 0
        if proc.poll() is not None:
            print(f"Server exited early with code {proc.returncode}. Check {LOG_FILE}")
            return 1
        time.sleep(0.5)

    print(f"Server started (PID {proc.pid}) but health check timed out. Check {LOG_FILE}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
