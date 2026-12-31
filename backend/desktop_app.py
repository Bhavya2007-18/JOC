"""Standalone Windows Desktop Launcher for JOC — The Sentinel Engine.

Opens a native pywebview window with a start screen, starts the embedded
FastAPI/Uvicorn backend on an available loopback port behind it, then shows the
React UI (with automatic Edge/Chrome --app window fallback when
WebView2/pywebview is unavailable).
"""

from __future__ import annotations

import ctypes
import html
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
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
        # On Windows SO_REUSEADDR would "succeed" on a port another program is using.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host, preferred))
            return int(sock.getsockname()[1])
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


# Window colours, matching --bg and --text in frontend_new/src/index.css.
THEMES = {
    "dark": {"background": "#07191d", "text": "#f2efe6"},
    "light": {"background": "#e2ebe8", "text": "#0c2429"},
}

START_SCREEN = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0}
body{display:grid;place-content:center;justify-items:center;gap:28px;background:#07191d;color:#a9bcb9;font:15px "Segoe UI Variable Text","Segoe UI",sans-serif}
svg{animation:turn 60s linear infinite}
@keyframes turn{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){svg{animation:none}}
</style></head><body>
<svg width="112" height="112" viewBox="0 0 112 112" aria-hidden="true"><circle cx="56" cy="56" r="46" fill="none" stroke="#58e0c0" stroke-width="12" stroke-dasharray="1.6 3.217"/></svg>
<div role="status">Starting JOC</div>
</body></html>"""


START_FAILED_SCREEN = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0}
body{display:grid;place-content:center;background:#07191d;color:#a9bcb9;font:15px/1.6 "Segoe UI Variable Text","Segoe UI",sans-serif}
main{max-width:34rem;padding:2rem}h1{color:#f2efe6;font-size:26px;margin:0 0 8px}code{color:#f2efe6;overflow-wrap:anywhere}
</style></head><body><main><h1>JOC could not start</h1>
<p>Close this window and open JOC again. If it happens again, this is the reason:</p><p><code>{reason}</code></p></main></body></html>"""


def _colorref(hex_color: str) -> int:
    """#rrggbb -> the 0x00bbggrr integer Windows expects."""
    red, green, blue = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return red | green << 8 | blue << 16


def _paint_title_bar(hwnd: int, theme: str) -> None:
    """Match the native title bar to the app. Windows versions without support ignore it."""
    dark_mode, caption_color, text_color = 20, 35, 36
    colors = THEMES[theme]
    for attribute, value in (
        (dark_mode, int(theme == "dark")),
        (caption_color, _colorref(colors["background"])),
        (text_color, _colorref(colors["text"])),
    ):
        data = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), attribute, ctypes.byref(data), ctypes.sizeof(data)
        )


class DesktopWindowAPI:
    """JavaScript bridge exposed at `window.pywebview.api`."""

    def __init__(self) -> None:
        self._window = None

    def attach(self, window) -> None:
        self._window = window

    def set_theme(self, theme: str) -> None:
        if self._window is None or theme not in THEMES:
            return
        try:
            _paint_title_bar(self._window.native.Handle.ToInt64(), theme)
        except Exception as exc:
            print(f"[JOC Desktop] Could not colour the title bar: {exc}")

    def save_report(self, report: dict) -> bool:
        """Let the user choose where to save the report. False if they cancel."""
        if self._window is None:
            return False
        import webview  # type: ignore

        chosen = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=time.strftime("JOC report %Y-%m-%d.json"),
            file_types=("JSON file (*.json)",),
        )
        if not chosen:
            return False
        path = chosen if isinstance(chosen, str) else chosen[0]
        Path(path).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return True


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


def _load_app(window, start_server) -> None:
    """Replace the start screen with the app, or with the reason it did not start."""
    try:
        window.load_url(start_server())
    except Exception as exc:
        traceback.print_exc()
        window.load_html(START_FAILED_SCREEN.replace("{reason}", html.escape(f"{type(exc).__name__}: {exc}")))


def _open_ui(start_server) -> None:
    """Open the window at once and load the UI when the server is ready.

    ``start_server`` returns the app URL. Falls back to Edge/Chrome --app or the
    default browser when pywebview is unavailable.
    """
    try:
        import webview  # type: ignore

        api = DesktopWindowAPI()
        window = webview.create_window(
            title="JOC",
            html=START_SCREEN,
            width=1440,
            height=900,
            min_size=(1024, 700),
            background_color=THEMES["dark"]["background"],
            text_select=True,
            js_api=api,
        )
        api.attach(window)
        window.events.shown += lambda: api.set_theme("dark")
        webview.start(_load_app, (window, start_server), debug=False)
        return
    except Exception as exc:
        print(f"[JOC Desktop] pywebview unavailable ({exc}); using browser app-window fallback.")

    app_url = start_server()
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


class _Backend:
    """The embedded server. Imported late: loading it takes most of the start-up time."""

    def __init__(self) -> None:
        self._server = None
        self._thread = None
        self._url = None

    def start(self) -> str:
        """Start the server once and return its address."""
        if self._url:
            return self._url
        import uvicorn
        import main as main_module

        host = "127.0.0.1"
        port = _pick_port(preferred=8000, host=host)
        self._url = f"http://{host}:{port}"
        self._server = uvicorn.Server(
            uvicorn.Config(
                app=main_module.app,
                host=host,
                port=port,
                log_level="warning",
                log_config=None,
                access_log=False,
            )
        )
        self._server.install_signal_handlers = lambda: None
        self._thread = threading.Thread(target=self._server.run, name="joc-uvicorn-server", daemon=True)
        self._thread.start()

        if not _wait_for_server(f"{self._url}/api/status", timeout=20.0):
            print("[JOC Desktop] Warning: backend readiness check timed out; opening window anyway.")
        return self._url

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.should_exit = True
        import main as main_module
        from security.security_monitor import stop_monitor

        for stop in (main_module.monitor.stop, stop_monitor):
            try:
                stop()
            except Exception:
                pass
        self._thread.join(timeout=3.0)


def main() -> None:
    _ensure_stdio()
    backend = _Backend()
    try:
        _open_ui(backend.start)
    finally:
        backend.stop()


if __name__ == "__main__":
    mp.freeze_support()
    main()
