"""
Desktop & Browser Launcher for 8086 Live Hardware & Interfacing Studio.

Starts Uvicorn on port 8088 (or the next free port) and opens a native desktop
window via pywebview, automatically falling back to the default web browser
if pywebview cannot initialize or when `--browser` is passed.
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from backend.main import app


def find_free_port(start_port: int = 8088, max_tries: int = 30) -> int:
    for port in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"Could not find a free port starting at {start_port}")


def wait_for_server(url: str, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="8086 Live Hardware & Interfacing Studio Launcher")
    parser.add_argument("--port", type=int, default=8088, help="Preferred starting port (default: 8088)")
    parser.add_argument("--browser", action="store_true", help="Open in default web browser instead of pywebview")
    parser.add_argument("--headless", action="store_true", help="Run server only without opening a window")
    args = parser.parse_args()

    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    if not wait_for_server(url):
        print("ERROR: Backend server failed to start within timeout.", file=sys.stderr)
        sys.exit(1)

    print(f"8086 Live Hardware & Interfacing Studio running at {url}")

    if args.headless:
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server.should_exit = True
        return

    if not args.browser:
        try:
            import webview

            webview.create_window(
                "8086 Live Hardware & Interfacing Studio",
                url,
                width=1480,
                height=920,
                min_size=(1024, 680),
                background_color="#080c14",
            )
            webview.start()
            server.should_exit = True
            return
        except Exception as exc:
            print(f"pywebview unavailable ({exc}); falling back to default web browser...")

    webbrowser.open(url)
    print("Opened in default browser. Press Ctrl+C in this window to stop the server.")
    try:
        while thread.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.should_exit = True


if __name__ == "__main__":
    main()
