"""Long tasks (a new list, a bibliography import, retraining) run in a background thread and report their
progress; the pages poll GET /api/jobs/<id> and show it.

    job = jobs.start("list", work, args...)    # work(job, *args) -> result (JSON-able)
    job.progress("Computing embeddings", 40, 150)
"""
import itertools
import threading
import time
import traceback

KEEP = 50                                # finished jobs kept for polling

_jobs = {}
_ids = itertools.count(1)
_lock = threading.Lock()


class Job:
    def __init__(self, kind):
        self.id = next(_ids)
        self.kind = kind
        self.state = "running"           # running | done | error
        self.stage, self.done, self.total = "Starting", 0, 0
        self.result = self.error = None
        self.started = time.time()

    def progress(self, stage, done=0, total=0):
        self.stage, self.done, self.total = stage, done, total

    def as_dict(self):
        return {"id": self.id, "kind": self.kind, "state": self.state, "stage": self.stage,
                "done": self.done, "total": self.total, "result": self.result, "error": self.error,
                "seconds": round(time.time() - self.started, 1)}


def start(kind, work, *args):
    """Run work(job, *args) in a daemon thread; return the job at once."""
    job = Job(kind)
    with _lock:
        _jobs[job.id] = job
        for old in sorted(_jobs)[:-KEEP]:
            if _jobs[old].state != "running":
                del _jobs[old]

    def run():
        try:
            job.result = work(job, *args)
            job.state = "done"
        except Exception as e:
            # HTTPException carries a message for the user in .detail
            job.error = getattr(e, "detail", None) or f"{type(e).__name__}: {e}"
            if not hasattr(e, "detail"):
                traceback.print_exc()
            job.state = "error"

    threading.Thread(target=run, name=f"psort-{kind}-{job.id}", daemon=True).start()
    return job


def get(job_id):
    return _jobs.get(job_id)


def no_progress(*args, **kw):
    """Stand-in for job.progress when a task runs without a job (command line, synchronous endpoints)."""
