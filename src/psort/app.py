"""Psort in its own window: the server runs in this process on a free localhost port, and a native web view
(pywebview: WebKitGTK on Linux, WKWebView on macOS, WebView2 on Windows) shows its pages. Closing the main
window ends Psort.

The pages call the `Api` below through window.pywebview.api (see web/desktop.js): Psort's own pages open in
new windows, other links in the system browser, files are saved through a Save dialog.
"""
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from . import paths

TITLES = {"/reading": "Reading list", "/history": "History", "/stats": "Stats", "/training": "Training data"}


class Api:
    """Called from the pages. Attributes starting with _ are not exposed to JavaScript."""

    def __init__(self, base):
        self._base = base                               # http://127.0.0.1:<port>

    def open_page(self, path):
        import webview
        path = "/" + str(path).lstrip("/")
        title = TITLES.get(urllib.parse.urlsplit(path).path, "Psort")
        webview.create_window(f"Psort · {title}", self._base + path, js_api=self, width=1100, height=850,
                              text_select=True, zoomable=True)

    def open_external(self, url):
        if urllib.parse.urlsplit(str(url)).scheme in ("http", "https"):
            webbrowser.open(url)

    def save(self, path):
        """Fetch the server's file at `path`, ask where to save it, write it. {"path"} or {"error"}; None if
        cancelled."""
        import webview
        try:
            with urllib.request.urlopen(self._base + "/" + str(path).lstrip("/")) as r:
                data = r.read()
                m = re.search(r'filename="([^"]+)"', r.headers.get("Content-Disposition", ""))
        except urllib.error.HTTPError as e:
            return {"error": e.read().decode(errors="replace") or str(e)}
        name = m.group(1) if m else "psort-export"
        window = webview.active_window() or webview.windows[0]
        chosen = window.create_file_dialog(webview.FileDialog.SAVE, directory=str(Path.home()),
                                           save_filename=name)
        if not chosen:
            return None
        target = Path(chosen if isinstance(chosen, str) else chosen[0])
        target.write_bytes(data)
        return {"path": str(target)}


def start_server():
    """Start the server in a daemon thread on a free localhost port; return its base URL once it answers."""
    import uvicorn

    from . import server
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    # log_config=None: uvicorn's default logging needs a console (there is none in a Windows GUI app).
    srv = uvicorn.Server(uvicorn.Config(server.app, log_config=None, access_log=False))
    threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True).start()
    for _ in range(600):
        if srv.started:
            return f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("the Psort server did not start within 30 s")


def run(debug=False):
    """Open the main window; returns when it is closed. The data folder is paths.data_dir()."""
    folder = paths.data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:                              # no console (Windows GUI app): log to the data folder
        sys.stdout = sys.stderr = open(folder / "psort.log", "a", encoding="utf-8", buffering=1)
    if sys.platform.startswith("linux"):
        # WebKitGTK's DMA-BUF renderer shows a blank window on some GPUs (often NVIDIA).
        os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    import webview
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    base = start_server()
    api = Api(base)
    webview.create_window("Psort", base + "/", js_api=api, width=1200, height=900, min_size=(600, 400),
                          text_select=True, zoomable=True)
    icon = Path(__file__).with_name("web") / "logo.png"     # SVG needs a pixbuf loader that may be missing
    webview.start(debug=debug, private_mode=False, storage_path=str(folder / "webview"), icon=str(icon))
