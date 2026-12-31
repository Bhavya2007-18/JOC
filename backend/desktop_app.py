"""Standalone Windows Desktop Launcher for JOC — The Sentinel Engine.

Starts the embedded FastAPI/Uvicorn backend on an available loopback port and
opens the React UI inside a native pywebview desktop window (with automatic
Edge/Chrome --app window fallback when WebView2/pywebview is unavailable).
"""

from __future__ import annotations

import multiprocessing as mp
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser


if getattr(sys, "frozen", False):
    BACKEND_DIR = Path(sys._MEIPASS)
else:
    BACKEND_DIR = Path(__file__).resolve().parent

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _ensure_stdio() -> None:
    """Redirect stdout/stderr to persistent log file when running with console=False."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from utils.paths import get_persistent_path

    log_path = get_persistent_path("desktop.log", "logs")
    stream = open(log_path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _pick_port(preferred: int = 8000, host: str = "127.0.0.1") -> int:
    """Bind preferred port if free; otherwise pick an OS-assigned loopback port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, preferred))
            return preferred
        except OSError:
            pass

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _wait_for_server(status_url: str, timeout: float = 20.0) -> bool:
    """Poll the embedded FastAPI status endpoint until ready."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(status_url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


class DesktopWindowAPI:
    """JavaScript bridge exposed at `window.pywebview.api` for header window controls."""

    def __init__(self) -> None:
        self._window = None
        self._maximized = False

    def attach(self, window) -> None:
        self._window = window

    def minimize(self) -> None:
        if self._window is not None:
            self._window.minimize()

    def toggle_maximize(self) -> None:
        if self._window is None:
            return
        if self._maximized and hasattr(self._window, "restore"):
            self._window.restore()
            self._maximized = False
        elif hasattr(self._window, "maximize"):
            self._window.maximize()
            self._maximized = True

    def close(self) -> None:
        if self._window is not None:
            self._window.destroy()


def _find_chromium_app_browser() -> str | None:
    """Locate Edge or Chrome on Windows for chromeless --app fallback."""
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _open_ui(app_url: str) -> None:
    """Open native pywebview window; fall back to Edge/Chrome --app or default browser."""
    try:
        import webview  # type: ignore

        api = DesktopWindowAPI()
        window = webview.create_window(
            title="JOC — The Sentinel Engine",
            url=app_url,
            width=1440,
            height=900,
            min_size=(1024, 700),
            background_color="#080B12",
            text_select=True,
            js_api=api,
        )
        api.attach(window)
        webview.start(debug=False)
        return
    except Exception as exc:
        print(f"[JOC Desktop] pywebview unavailable ({exc}); using browser app-window fallback.")

    browser_exe = _find_chromium_app_browser()
    if browser_exe:
        proc = subprocess.Popen([browser_exe, f"--app={app_url}", "--window-size=1440,900"])
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
        return

    webbrowser.open(app_url)
    print(f"[JOC Desktop] Running at {app_url}. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        return


def main() -> None:
    _ensure_stdio()

    import uvicorn
    import main as main_module
    from security.security_monitor import stop_monitor

    host = "127.0.0.1"
    port = _pick_port(preferred=8000, host=host)
    app_url = f"http://{host}:{port}"

    config = uvicorn.Config(
        app=main_module.app,
        host=host,
        port=port,
        log_level="warning",
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None

    server_thread = threading.Thread(target=server.run, name="joc-uvicorn-server", daemon=True)
    server_thread.start()

    if not _wait_for_server(f"{app_url}/api/status", timeout=20.0):
        print("[JOC Desktop] Warning: backend readiness check timed out; opening window anyway.")

    try:
        _open_ui(app_url)
    finally:
        server.should_exit = True
        try:
            main_module.monitor.stop()
        except Exception:
            pass
        try:
            stop_monitor()
        except Exception:
            pass
        server_thread.join(timeout=3.0)


if __name__ == "__main__":
    mp.freeze_support()
    main()
