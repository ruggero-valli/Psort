"""Zenith in its own window: the server runs in this process on a localhost port, and a native web view
(pywebview: WebKitGTK on Linux, WKWebView on macOS, WebView2 on Windows) shows its pages. Closing the main
window ends Zenith.

The pages call the `Api` below through window.pywebview.api (see web/desktop.js): Zenith's own pages open in
the same window, other links in the system browser, files are saved through a Save dialog. The window title
follows the page's.
"""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from . import paths

class Api:
    """Called from the pages. Attributes starting with _ are not exposed to JavaScript."""

    def __init__(self, base):
        self._base = base                               # http://127.0.0.1:<port>

    def open_external(self, url):
        if urllib.parse.urlsplit(str(url)).scheme in ("http", "https"):
            webbrowser.open(url)

    def show_log(self):
        """Show zenith.log in the system's file manager. {"path"} or {"error"}."""
        import subprocess

        from . import logs
        log = logs.path()
        if log is None:
            return {"error": "Zenith keeps no log in this mode"}
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(log)] if log.exists() else ["open", str(log.parent)])
            elif sys.platform == "win32":
                subprocess.Popen(["explorer", f"/select,{log}" if log.exists() else str(log.parent)])
            else:
                subprocess.Popen(["xdg-open", str(log.parent)])
        except OSError as e:
            return {"error": str(e)}
        return {"path": str(log)}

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
        name = m.group(1) if m else "zenith-export"
        window = webview.active_window() or webview.windows[0]
        chosen = window.create_file_dialog(webview.FileDialog.SAVE, directory=str(Path.home()),
                                           save_filename=name)
        if not chosen:
            return None
        target = Path(chosen if isinstance(chosen, str) else chosen[0])
        target.write_bytes(data)
        return {"path": str(target)}


# The same address on every start: what the pages keep in the window's storage (the position in each list, the
# welcome page seen) belongs to the address, port included. Above Linux's range for outgoing connections.
PORT = 61209


def listen(port=PORT):
    """A socket listening on localhost: on `port`, or on any free port if that one is taken (another Zenith)."""
    sock = socket.socket()
    if sys.platform != "win32":     # a port left by the previous run is free again at once (Windows: not needed,
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)    # and there it would share a port in use)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        sock.close()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
    return sock


def start_server():
    """Start the server in a daemon thread on localhost; return its base URL once it answers."""
    import uvicorn

    from . import server
    sock = listen()
    port = sock.getsockname()[1]
    # log_config=None: uvicorn's default logging needs a console (there is none in a Windows GUI app).
    srv = uvicorn.Server(uvicorn.Config(server.app, log_config=None, access_log=False))
    threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True).start()
    for _ in range(600):
        if srv.started:
            return f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("the Zenith server did not start within 30 s")


SELFTEST_FILE = Path(tempfile.gettempdir()) / "zenith-selftest.txt"

# Run in the page: (check name, JavaScript returning true when it passes).
PAGE_CHECKS = [
    ("/", "welcome page for a new user", "location.pathname === '/welcome' && "
                                          "document.querySelectorAll('.categories input').length >= 7"),
    ("/settings", "settings page", "document.getElementById('datadir').textContent.length > 0"),
    ("/training", "training data page", "document.querySelectorAll('#lists tr').length >= 2"),
    ("/stats", "stats page", "document.body.innerText.length > 100"),
]


def selftest(window, base, result):
    """The installed app works: its libraries load, the pages reach the in-process server. Results in
    `result` (ok, checks); closes the window at the end."""
    checks = result["checks"] = []
    print("selftest: window started", flush=True)
    window.events.loaded.wait(60)
    print("selftest: first page loaded", flush=True)                       # the window is up and has shown its first page

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:500]})

    try:
        import numpy, onnxruntime, tokenizers  # noqa: E401,F401
        print("selftest: libraries imported", flush=True)
        check("libraries", True, f"onnxruntime {onnxruntime.__version__}, {onnxruntime.get_available_providers()}")
    except Exception:
        check("libraries", False, traceback.format_exc())
    try:                                         # HTTPS works (certificates found): arXiv and the models
        import urllib.request
        with urllib.request.urlopen("https://github.com/ruggero-valli/Zenith", timeout=30) as r:
            check("https", r.status == 200, r.status)
    except Exception:
        check("https", False, traceback.format_exc())
    for path, name, js in PAGE_CHECKS:
        try:
            window.load_url(base + path)
            ok = False
            for _ in range(60):
                time.sleep(0.25)
                try:
                    ok = window.evaluate_js(f"document.readyState === 'complete' && ({js})")
                except Exception:
                    ok = False
                if ok:
                    break
            check(name, ok, "" if ok else window.evaluate_js("location.href + ' ' + document.body.innerText.slice(0, 300)"))
        except Exception:
            check(name, False, traceback.format_exc())
    result["ok"] = all(c["ok"] for c in checks)
    window.destroy()


def run(debug=False, selftest_mode=False):
    """Open the main window; returns when it is closed (with selftest_mode: after the checks; returns True
    if they passed). The data folder is paths.data_dir()."""
    folder = paths.data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("linux"):
        # WebKitGTK's DMA-BUF renderer shows a blank window on some GPUs (often NVIDIA).
        os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    import webview
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    base = start_server()
    if not selftest_mode:
        from . import server
        server.start_background_work()       # models not downloaded yet: from now, while the user sets up
    # the window's storage: test mode's own, as its list numbers are those of the copy
    webview_dir = (paths.test_dir(folder) if os.environ.get("ZENITH_TEST") == "1" else folder) / "webview"
    print(f"server at {base}; pywebview {getattr(webview, '__version__', '?')}", flush=True)
    api = Api(base)
    window = webview.create_window("Zenith", base + "/", js_api=api, width=1200, height=900, min_size=(600, 400),
                                   maximized=not selftest_mode, text_select=True, zoomable=True)
    window.events.loaded += lambda: window.set_title(window.evaluate_js("document.title") or "Zenith")
    # The window icon matters on Linux only (macOS and Windows take the app's). Windows would need an .ico;
    # on Linux a PNG (an SVG needs a pixbuf loader that may be missing).
    icon = Path(__file__).with_name("web") / "logo.png" if sys.platform.startswith("linux") else None
    result = {"ok": False}
    webview.start(selftest if selftest_mode else None, (window, base, result) if selftest_mode else None,
                  debug=debug, private_mode=False, storage_path=str(webview_dir), icon=icon and str(icon))
    print("window closed", flush=True)
    if selftest_mode:
        SELFTEST_FILE.write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result["ok"]
