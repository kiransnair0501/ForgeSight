from __future__ import annotations

import logging
import os
import socket
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser


def _configure_data_directory() -> Path:
    local_app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    data_dir = Path(os.getenv("FORGESIGHT_DATA_DIR", local_app_data / "ForgeSight"))
    storage_dir = data_dir / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("APP_ENV", "production")
    os.environ.setdefault("FORGESIGHT_COMPUTE_THREADS", "2")
    os.environ.setdefault("STORAGE_ROOT", str(storage_dir))
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{(data_dir / 'forgesight.db').as_posix()}")
    return data_dir


def _available_port() -> int:
    for port in range(8765, 8790):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            try:
                candidate.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("No free local port is available for ForgeSight.")


def _open_when_ready(url: str) -> None:
    for _ in range(80):
        try:
            with urlopen(f"{url}/health", timeout=0.5):
                webbrowser.open(url)
                return
        except (OSError, URLError):
            time.sleep(0.25)
    logging.error("ForgeSight did not become ready at %s", url)


def main() -> None:
    data_dir = _configure_data_directory()
    logging.basicConfig(
        filename=data_dir / "forgesight.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    port = _available_port()
    url = f"http://127.0.0.1:{port}"
    print(f"ForgeSight is starting at {url}")
    print(f"Data and drawings are stored in {data_dir}")
    print("Keep this window open while using ForgeSight. Press Ctrl+C to stop.")

    if os.getenv("FORGESIGHT_OPEN_BROWSER", "1") != "0":
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()

    import cv2
    import uvicorn
    from app.core.config import desktop_compute_threads
    from app.main import app

    cv2.setNumThreads(desktop_compute_threads() or 1)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
