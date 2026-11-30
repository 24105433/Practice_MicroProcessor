"""Launch the 8086 Interfacing Lab: uvicorn on a free local port + a native window (or the browser)."""
from __future__ import annotations

import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

HOST = "127.0.0.1"
DEFAULT_PORT = 8086
TITLE = "8086 Microprocessor & Interfacing Lab"


def free_port(preferred: int = DEFAULT_PORT) -> int:
    for port in [preferred, *range(preferred + 1, preferred + 50)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def wait_until_up(url: str, timeout: float = 20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=1) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.15)
    return False


def main() -> None:
    port = free_port()
    url = f"http://{HOST}:{port}"
    (ROOT / "exports").mkdir(exist_ok=True)
    config = uvicorn.Config("app.main:app", host=HOST, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    if not wait_until_up(url):
        print("Server failed to start.", file=sys.stderr)
        sys.exit(1)
    print(f"{TITLE} running at {url}")
    print(f"Exported .asm files: {ROOT / 'exports'}")

    use_browser = "--browser" in sys.argv
    if not use_browser:
        try:
            import webview  # pywebview

            webview.create_window(TITLE, url, width=1480, height=940, min_size=(1000, 680))
            webview.start()
            server.should_exit = True
            thread.join(timeout=5)
            return
        except Exception as exc:  # noqa: BLE001 - any GUI backend failure falls back to the browser
            print(f"Native window unavailable ({exc.__class__.__name__}: {exc}); opening your browser instead.")
    webbrowser.open(url)
    print("Press Ctrl+C to stop.")
    try:
        while thread.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
