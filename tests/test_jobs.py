"""Background jobs: the same results as the direct endpoints, with progress; errors become messages."""
import threading
import time

from zenith_papers import jobs


def follow(client, r, timeout=20):
    assert r.status_code == 200, r.text
    jid = r.json()["job"]
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["state"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_new_list_job(client):
    j = follow(client, client.post("/api/jobs/list", json={"date_from": "2026-11-02", "date_to": "2026-11-06"}))
    assert j["state"] == "done" and j["kind"] == "list"
    L = j["result"]
    assert sorted(it["id"] for it in L["items"]) == sorted(client.world.arxiv)
    assert client.get("/api/options").json()["last_list"]["id"] == L["list"]["id"]


def test_job_errors_are_messages(client):
    j = follow(client, client.post("/api/jobs/list", json={"date_from": "2026-11-07", "date_to": "2026-11-08"}))
    assert j["state"] == "error" and j["error"] == "no announcements in that range"
    j = follow(client, client.post("/api/jobs/import?name=x.bib", content=b"nothing in here"))
    assert j["state"] == "error" and "no usable entries in x.bib" in j["error"]
    assert client.get("/api/jobs/99999").status_code == 404


def test_train_and_import_jobs(client, monkeypatch):
    from zenith_papers import fetch, server
    L = follow(client, client.post("/api/jobs/list", json={"date_from": "2026-11-02", "date_to": "2026-11-06"}))["result"]
    for it, v in zip(L["items"][:6], (4, 3, 1, 1, 2, 1)):
        client.post("/api/vote", json={"list_id": L["list"]["id"], "paper_id": it["id"], "vote": v,
                                       "position": it["position"]})
    j = follow(client, client.post("/api/jobs/train"))
    assert j["state"] == "done" and j["result"]["model"]["n_votes"] >= 5 and server.MODEL_FILE.exists()
    monkeypatch.setattr(fetch, "fetch_ids", lambda con, cfg, ids, progress=None: progress and progress(1, 1) or set())
    bib = "@article{a, title={Tidal locking}, author={Doe, Jane}, eprint={2301.00001}, year=2023}"
    j = follow(client, client.post("/api/jobs/import?name=mine.bib", content=bib.encode()))
    assert j["state"] == "done" and j["result"]["in_library"] == 1


def test_progress_is_reported_while_running():
    gate = threading.Event()

    def work(job):
        job.progress("Computing embeddings (bge)", 40, 150)
        gate.wait(5)
        return {"ok": True}

    job = jobs.start("test", work)
    time.sleep(0.1)
    d = job.as_dict()
    assert (d["state"], d["stage"], d["done"], d["total"]) == ("running", "Computing embeddings (bge)", 40, 150)
    gate.set()
    for _ in range(100):
        if job.state == "done":
            break
        time.sleep(0.02)
    assert job.result == {"ok": True}


def test_running_jobs_are_listed_and_a_second_list_follows_the_first(client, monkeypatch):
    from zenith_papers import server
    release, calls = threading.Event(), []

    def slow(req, progress):
        calls.append(req)
        progress("Downloading the specter2 model", 12, 221, unit="MB")
        release.wait(10)
        return {"list": None}
    monkeypatch.setattr(server, "make_list", slow)
    first = client.post("/api/jobs/list", json={"last": 1}).json()["job"]
    second = client.post("/api/jobs/list", json={"last": 3}).json()["job"]
    assert second == first and len(calls) <= 1
    t0 = time.time()
    while not calls and time.time() - t0 < 5:
        time.sleep(0.02)
    (j,) = client.get("/api/jobs").json()["jobs"]           # what a page opened meanwhile sees
    assert (j["id"], j["kind"], j["done"], j["total"], j["unit"]) == (first, "list", 12, 221, "MB")
    release.set()
    assert follow(client, type("R", (), {"status_code": 200, "json": lambda self: {"job": first}})())["state"] == "done"
    assert client.get("/api/jobs").json()["jobs"] == []


def test_background_work_downloads_missing_models(client, monkeypatch):
    from zenith_papers import embed, server
    monkeypatch.setattr(embed, "missing_files", lambda name: {})
    assert server.start_background_work() is None             # all there: nothing to do
    monkeypatch.setattr(embed, "missing_files", lambda name: {"model.onnx": (1, "x")})
    fetched, embedded = [], []

    def ensure(name, progress=None):
        fetched.append(name)
        progress(1, 2)
        if name == "bge":                                     # meanwhile the welcome page switches SPECTER2 off
            server.CFG["embedding"] = {"specter2": False}
    monkeypatch.setattr(embed, "ensure_files", ensure)
    monkeypatch.setattr(server, "embed_new", lambda c, progress: embedded.append(1))
    monkeypatch.setitem(server.CFG, "embedding", {"specter2": True})
    job = server.start_background_work()
    j = follow(client, type("R", (), {"status_code": 200, "json": lambda self: {"job": job.id}})())
    assert j["state"] == "done" and j["kind"] == "models"
    assert fetched == ["bge"] and embedded == [1]


def test_import_job_starts_computing_embeddings(client, monkeypatch):
    from zenith_papers import fetch, server
    monkeypatch.setattr(fetch, "fetch_ids", lambda con, cfg, ids, progress=None: set())
    ran = threading.Event()
    monkeypatch.setattr(server, "embed_new", lambda c, progress=None, ids=(): ran.set())
    bib = "@article{a, title={Tidal locking}, author={Doe, Jane}, eprint={2301.00001}, year=2023}"
    j = follow(client, client.post("/api/jobs/import?name=mine.bib", content=bib.encode()))
    assert j["state"] == "done" and ran.wait(5)


def test_a_list_waiting_for_the_embeddings_shows_their_progress(client, monkeypatch):
    from zenith_papers import ranker, server
    monkeypatch.setattr(server.embed, "embed_missing", lambda *a, **kw: None)
    ranker._lock.acquire()                                    # a background job is computing embeddings
    gate = threading.Event()
    bg = jobs.start("embed", lambda job: (job.progress("Computing embeddings (bge)", 5, 9), gate.wait(5)))
    seen = []
    waiter = threading.Thread(target=server.embed_new, args=(None, lambda *a, **kw: seen.append(a)))
    waiter.start()
    time.sleep(0.8)
    ranker._lock.release()
    waiter.join(5)
    gate.set()
    assert ("Computing embeddings (bge)", 5, 9, "") in seen and bg.kind == "embed"
