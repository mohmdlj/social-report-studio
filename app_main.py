"""Windows desktop launcher for Social Report Studio.

Starts the local FastAPI server on a random free loopback port (127.0.0.1) with a
cryptographic per-launch token and opens a native desktop window via pywebview (WebView2),
falling back cleanly to Chrome/Edge --app mode if WebView2 isn't available.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

# PyInstaller console=False sets sys.stdout and sys.stderr to None on Windows,
# which crashes uvicorn's logging formatter. Redirect safely to a local log file.
from config import APP_NAME, DATA_DIR

_LOG_PATH = DATA_DIR / "app.log"
if sys.stdout is None:
    sys.stdout = open(_LOG_PATH, "a", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = open(_LOG_PATH, "a", encoding="utf-8", buffering=1)

import uvicorn

from connectors.instagram import detect_browser_channel
from server.api import APP_TOKEN, app

_SERVER_ERROR: list[str] = []


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_ready(port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _SERVER_ERROR:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.12)
    return False


def _run_server(port: int) -> None:
    try:
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            log_config=None,
            use_colors=False,
        )
        server = uvicorn.Server(config)
        server.run()
    except Exception:
        tb = traceback.format_exc()
        _SERVER_ERROR.append(tb)
        try:
            sys.stderr.write(f"\n[Server Crash]\n{tb}\n")
        except Exception:
            pass


def _open_browser_app_fallback(url: str) -> None:
    ch = detect_browser_channel()
    exe = None
    if ch == "chrome":
        for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
            if os.path.exists(p):
                exe = p
                break
    elif ch == "msedge":
        for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
            if os.path.exists(p):
                exe = p
                break
    if exe:
        proc = subprocess.Popen([exe, f"--app={url}", "--window-size=1320,860"])
        proc.wait()
    else:
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


def main() -> None:
    port = _find_free_port()
    url = f"http://127.0.0.1:{port}/"
    os.environ["SRS_APP_TOKEN"] = APP_TOKEN

    server_thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    server_thread.start()
    ready = _wait_ready(port)

    if not ready:
        err_html = (
            "<html><body style='font-family:Segoe UI,sans-serif;padding:40px;color:#0F172A;'>"
            "<h2>Social Report Studio could not start its local engine</h2>"
            "<p>Please check the log file at:</p>"
            f"<pre>{_LOG_PATH}</pre>"
            f"<pre style='background:#FEF2F2;padding:12px;border-radius:8px;color:#991B1B;white-space:pre-wrap'>{(_SERVER_ERROR[0] if _SERVER_ERROR else 'Timed out waiting for local server.')}</pre>"
            "</body></html>"
        )
        try:
            import webview
            webview.create_window(APP_NAME, html=err_html, width=900, height=560)
            webview.start(debug=False)
            return
        except Exception:
            pass

    # Prefer native pywebview (Windows WebView2) window
    use_browser_flag = "--browser" in sys.argv
    if not use_browser_flag:
        try:
            import webview

            webview.create_window(
                APP_NAME,
                url,
                width=1360,
                height=880,
                min_size=(1020, 680),
                text_select=True,
            )
            webview.start(debug=False)
            return
        except Exception as e:
            print(f"[SocialReportStudio] Native WebView2 unavailable ({e}), falling back to browser app window.")

    _open_browser_app_fallback(url)


if __name__ == "__main__":
    main()
