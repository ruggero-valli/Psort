"""The app window's bridge (psort.app.Api), with a stand-in for pywebview: no window is opened."""
import sys
import types

import pytest

from psort import app


@pytest.fixture
def fake_webview(monkeypatch):
    wv = types.SimpleNamespace(created=[], dialogs=[], answer=None,
                               FileDialog=types.SimpleNamespace(SAVE="save"))

    class Window:
        def create_file_dialog(self, kind, directory="", save_filename=""):
            wv.dialogs.append((kind, save_filename))
            return wv.answer

    wv.windows = [Window()]
    wv.active_window = lambda: wv.windows[0]
    wv.create_window = lambda title, url, **kw: wv.created.append((title, url))
    monkeypatch.setitem(sys.modules, "webview", wv)
    return wv


@pytest.fixture
def api(client, monkeypatch):
    """An Api whose requests go to the test client instead of a real server."""
    import io
    import urllib.error

    class Response:
        def __init__(self, url):
            self.url = url

        def __enter__(self):
            r = client.get(self.url.removeprefix("http://psort"))
            if r.status_code >= 400:
                raise urllib.error.HTTPError(self.url, r.status_code, "error", r.headers, io.BytesIO(r.content))
            body = io.BytesIO(r.content)
            body.headers = r.headers
            return body

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(app.urllib.request, "urlopen", Response)
    return app.Api("http://psort")


def test_own_pages_open_in_new_windows(fake_webview):
    a = app.Api("http://127.0.0.1:5")
    a.open_page("/training")
    a.open_page("stats?x=1")
    assert fake_webview.created == [("Psort · Training data", "http://127.0.0.1:5/training"),
                                    ("Psort · Stats", "http://127.0.0.1:5/stats?x=1")]


def test_only_web_links_go_to_the_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(app.webbrowser, "open", opened.append)
    a = app.Api("http://127.0.0.1:5")
    for url in ("https://arxiv.org/pdf/2612.00001", "http://doi.org/x", "file:///etc/passwd", "javascript:1"):
        a.open_external(url)
    assert opened == ["https://arxiv.org/pdf/2612.00001", "http://doi.org/x"]


def test_save_asks_where_and_writes_the_file(fake_webview, api, tmp_path):
    fake_webview.answer = str(tmp_path / "ratings.csv")
    r = api.save("/api/export/ratings.csv")
    assert r == {"path": str(tmp_path / "ratings.csv")}
    assert fake_webview.dialogs == [("save", "psort-ratings.csv")]     # the server's file name is suggested
    assert (tmp_path / "ratings.csv").read_text().startswith("paper_id,tier,")


def test_save_cancelled_or_failed(fake_webview, api, tmp_path):
    assert api.save("/api/export/ratings.csv") is None                  # dialog cancelled: nothing written
    assert "error" in api.save("/api/nope")
