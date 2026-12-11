"""The log (zenith.log) and the problem reports made from it."""
import logging
import sys
import threading
from pathlib import Path

import pytest

from zenith_papers import __version__, jobs, logs


@pytest.fixture
def logging_to(tmp_path, monkeypatch):
    """logs.setup() on a folder of its own; the logging configuration as it was afterwards."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(logs, "_file", [None])
    yield logs.setup(tmp_path / "data", "app")
    for h in root.handlers[len(handlers):]:
        h.close()
    root.handlers[:], root.level = handlers, level


def test_the_log_starts_with_version_and_system(logging_to):
    logging.getLogger("zenith_papers.test").info("an event")
    text = logging_to.read_text()
    assert f"Zenith {__version__} started (app) on " in text and "Python " in text and "an event" in text
    assert logs.path() == logging_to


def test_job_errors_are_logged_with_their_traceback(logging_to):
    def fail(job):
        raise ZeroDivisionError("oops")
    job = jobs.start("train", fail)
    for _ in range(100):
        if job.state != "running":
            break
        threading.Event().wait(0.02)
    text = logging_to.read_text()
    assert job.state == "error" and f"job train {job.id} failed" in text and "Traceback" in text


def test_report_has_error_version_and_log_without_the_home_folder(logging_to):
    logging.getLogger("zenith_papers.test").warning("could not read %s", Path.home() / "papers.bib")
    rep = logs.report("HTTP Error 429: Too Many Requests\nmore", "/training", ["language models: int8"])
    assert rep["title"] == "Error: HTTP Error 429: Too Many Requests"
    t = rep["text"]
    assert "HTTP Error 429" in t and f"Zenith {__version__} on" in t and "- Page: /training" in t
    assert "language models: int8" in t and "could not read ~" in t and str(Path.home()) not in t


def test_the_log_stays_small(logging_to, monkeypatch):
    handler = next(h for h in logging.getLogger().handlers if getattr(h, "baseFilename", "") == str(logging_to))
    handler.maxBytes = 2000
    for k in range(200):
        logging.getLogger("zenith_papers.test").info("line %d %s", k, "x" * 50)
    assert logging_to.stat().st_size <= 2000 and logging_to.with_name("zenith.log.1").exists()
    assert len(logs.tail(10).splitlines()) == 10 and "line 199" in logs.tail(10)


def test_report_and_log_endpoints(client, logging_to):
    r = client.post("/api/report", json={"message": "something broke", "page": "/stats"})
    assert r.status_code == 200
    rep = r.json()
    assert "something broke" in rep["text"] and "language models: the int8 set, on the CPU" in rep["text"]
    assert rep["issues_url"].startswith("https://github.com/") and rep["log"] == str(logging_to)
    client.post("/api/log", json={"message": "TypeError: x is undefined", "page": "/stats"})
    assert "in the page /stats: TypeError: x is undefined" in client.get("/api/log").text


def test_device_setting(client):
    s = client.get("/api/settings").json()
    assert s["values"]["embedding"]["device"] == "auto" and s["device"]["device"] in ("cpu", "gpu")
    assert client.put("/api/settings", json={"embedding": {"device": "gpu"}}).status_code == 400
    assert client.put("/api/settings", json={"embedding": {"device": "cpu"}}).json()["device"]["set"] == "int8"
