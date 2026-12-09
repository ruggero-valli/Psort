"""Psort packaging prototype (R1).

One process: a FastAPI server on a free localhost port, in a background thread, and a pywebview window
showing its page. Closing the window ends the process. Checks what the real app depends on:
the native web view, a per-user data folder with SQLite, links opened in the system browser.

    psorthello              open the window
    psorthello --selftest   open the window, check that the page reached the API, write the result
                            to <data folder>/selftest.txt, exit 0 (ok) or 1 (failed)
"""
import json
import os
import platform
import socket
import sqlite3
import sys
import threading
import time
import traceback
import webbrowser
from importlib.metadata import PackageNotFoundError, version

import platformdirs
import uvicorn
import webview
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

APP_NAME = "psort-hello"
ARXIV_URL = "https://arxiv.org/list/astro-ph/new"


def data_dir():
    d = platformdirs.user_data_path(APP_NAME, appauthor=False)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _version(pkg):
    try:
        return version(pkg)
    except PackageNotFoundError:
        return "?"


PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Psort Hello</title>
<style>
 body { font: 15px/1.5 system-ui, sans-serif; margin: 2em; color: #222; }
 code { background: #eee; padding: 0 .3em; }
 table td { padding: .1em 1em .1em 0; }
</style></head>
<body>
<h1>Psort Hello</h1>
<p id="status">Contacting the server…</p>
<table id="info"></table>
<p><a href="ARXIV" target="_blank">astro-ph/new (link)</a> ·
   <button onclick="fetch('/api/open-arxiv', {method: 'POST'})">astro-ph/new (button)</button></p>
<p>Both should open in your usual browser, not in this window.</p>
<script>
fetch('/api/info').then(r => r.json()).then(d => {
  document.getElementById('status').textContent = 'Server reached. Start number ' + d.starts + '.';
  const t = document.getElementById('info');
  for (const [k, v] of Object.entries(d)) {
    const tr = t.insertRow(); tr.insertCell().textContent = k; tr.insertCell().textContent = v;
  }
  document.title = 'ok ' + d.starts;
}).catch(e => {
  document.getElementById('status').textContent = 'Server not reached: ' + e;
  document.title = 'failed';
});
</script>
</body></html>
""".replace("ARXIV", ARXIV_URL)


def make_api():
    api = FastAPI()

    @api.get("/", response_class=HTMLResponse)
    def index():
        return PAGE

    @api.get("/api/info")
    def info():
        db = data_dir() / "hello.sqlite"
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE IF NOT EXISTS starts (t TEXT)")
        con.execute("INSERT INTO starts VALUES (datetime('now'))")
        con.commit()
        n = con.execute("SELECT count(*) FROM starts").fetchone()[0]
        con.close()
        return {
            "starts": n,
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "pywebview": _version("pywebview"),
            "web view": webview.guilib.renderer if webview.guilib else "?",
            "data folder": str(data_dir()),
            "frozen": getattr(sys, "frozen", False) or "briefcase" in sys.executable.lower(),
        }

    @api.post("/api/open-arxiv")
    def open_arxiv():
        webbrowser.open(ARXIV_URL)
        return {"ok": True}

    return api


def start_server():
    """Serve on a free localhost port in a daemon thread; return the URL once it accepts requests."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    # log_config=None: uvicorn's default logging writes to sys.stdout, which is None in a Windows GUI app.
    server = uvicorn.Server(uvicorn.Config(make_api(), log_config=None, access_log=False))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    for _ in range(200):
        if server.started:
            return f"http://127.0.0.1:{port}/"
        time.sleep(0.05)
    raise RuntimeError("server did not start within 10 s")


def selftest(window, result):
    """Wait until the page has fetched /api/info (it sets the title), then close the window."""
    try:
        window.events.loaded.wait(30)
        title = ""
        for _ in range(100):
            title = window.evaluate_js("document.title") or ""
            if title.startswith(("ok", "failed")):
                break
            time.sleep(0.2)
        result["ok"] = title.startswith("ok")
        result["title"] = title
        result["info"] = window.evaluate_js("document.getElementById('info').innerText")
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        window.destroy()


def main():
    if sys.stdout is None:  # Windows GUI app: no console
        sys.stdout = sys.stderr = open(data_dir() / "log.txt", "w", encoding="utf-8")
    if sys.platform.startswith("linux"):
        # WebKitGTK's DMA-BUF renderer shows a blank window on some GPUs (often NVIDIA).
        os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    test = "--selftest" in sys.argv
    result = {"ok": False}
    try:
        url = start_server()
        window = webview.create_window("Psort Hello", url, width=900, height=650)
        if test:
            webview.start(selftest, (window, result))
        else:
            webview.start()
    except Exception:
        result["error"] = traceback.format_exc()
        if not test:
            raise
    if test:
        text = json.dumps(result, indent=2)
        (data_dir() / "selftest.txt").write_text(text, encoding="utf-8")
        print(text, flush=True)
        os._exit(0 if result["ok"] else 1)
    os._exit(0)  # don't wait for the server thread


if __name__ == "__main__":
    main()
