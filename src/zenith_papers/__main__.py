"""Command line: zenith-papers [--data-dir DIR] [<command> ...]

  (no command), app           open Zenith in its own window
  app --test [--reset-test]   the same, on a copy of the data (nothing reaches the real database)
  app --selftest, --selftest  check the installation (window, pages, libraries) on an empty data folder

  fetch --latest              latest announcement (new + cross-listed)
  fetch --last N              papers submitted in the last N days
  fetch --from D --to D       papers submitted in a date range (YYYY-MM-DD, inclusive)
  import [FILE] [--name N]    add a .bib / .ris file to your library (no FILE: zotero_library.jsonl
                              in the data folder)
  embed                       compute the missing embeddings (the models in use)
  train                       train the ranking model on your votes (also automatic in the UI)
  evaluate [--drop ...]       cross-validated comparison: learned model vs library similarity
  stats                       database summary
  export [FILE] [--no-embeddings]   back up everything into one .zenith file (to move to another computer)
  restore FILE                replace all data with a .zenith backup or a zenith.sqlite database
                              (the current data is saved first)

The data folder: --data-dir, else $ZENITH_DATA_DIR, else the per-user folder (see paths.py).
"""
import argparse
import os
import sys
from pathlib import Path
from datetime import timedelta

from . import config, db, fetch, imports, logs, paths


def _progress(done, total):
    print(f"\r  {done}/{total}", end="", file=sys.stderr, flush=True)
    if done >= total:
        print(file=sys.stderr)


def _selftest_file():
    import tempfile
    return Path(tempfile.gettempdir()) / "zenith-selftest.txt"


def cmd_fetch(con, cfg, a):
    if a.latest:
        ann, ids = fetch.fetch_latest(con, cfg, _progress)
        print(f"announcement {ann}: {len(ids)} papers (new + cross-listed)")
    else:
        if a.last:
            d_to = fetch.today_utc()
            d_from = d_to - timedelta(days=a.last - 1)
        else:
            if not (a.date_from and a.date_to):
                sys.exit("give --latest, --last N, or --from and --to")
            d_from, d_to = a.date_from, a.date_to
        n = fetch.fetch_range(con, cfg, d_from, d_to, progress=_progress)
        print(f"{d_from} .. {d_to}: {n} papers fetched" + ("" if n else " (already complete)"))
    db.merge_doi_duplicates(con)


def cmd_import(con, cfg, a):
    if a.file:
        rep = imports.import_file(con, cfg, a.file, name=a.name, complete=not a.no_complete, progress=_progress)
    else:
        rep = imports.run(con, cfg, cfg["data"]["dir"], complete=not a.no_complete, progress=_progress)
    missing = rep.pop("not_found_on_arxiv", [])
    for k, v in rep.items():
        print(f"  {k}: {v}")
    if missing:
        print(f"  not found on arXiv ({len(missing)}): {', '.join(missing[:20])}"
              + (" ..." if len(missing) > 20 else ""))


def cmd_export(con, cfg, a):
    from . import backup
    path = Path(a.file or backup.default_name())
    m = backup.export(con, path, embeddings=not a.no_embeddings)
    print(f"backup written to {path} ({path.stat().st_size / 1e6:.1f} MB): " +
          ", ".join(f"{v} {k}" for k, v in m["counts"].items()))


def cmd_restore(con, cfg, a):
    from . import backup, learn
    m = backup.read_manifest(a.file)
    print(f"backup of {m['created']} (Zenith {m['app_version']}): " +
          ", ".join(f"{v} {k}" for k, v in m["counts"].items()))
    if not a.yes and input("Replace ALL current data with it? The current data is saved first. [y/N] ").lower() != "y":
        sys.exit("nothing changed")
    con.close()
    backup.restore(a.file, cfg["data"]["db"], learn.model_path(cfg["data"]["db"]))
    print("restored" + ("" if m["embeddings"] else "; embeddings are recomputed when you next open a list"))


def cmd_embed(con, cfg, a):
    from . import embed

    def prog(stage, done, total, unit=""):
        print(f"\r  {stage}: {done}/{total} {unit}", end="", file=sys.stderr, flush=True)
        if done >= total:
            print(file=sys.stderr)

    d = embed.device()
    print(f"language models: the {d['set']} set, on the {d['device'].upper()}")
    for name, (n, secs) in embed.embed_missing(con, embed.active_models(cfg), progress=prog).items():
        rate = f" ({n / secs:.1f} papers/s)" if n and secs else ""
        print(f"{name}: embedded {n} papers in {secs:.1f} s{rate}")
        if n:
            logs.log.info("embed: %s, %d papers in %.1f s on the %s", name, n, secs, embed.device()["device"])
    if embed.device()["fallback"]:
        print(f"the GPU was not used: {embed.device()['fallback']} (see {logs.path()})")


def _sandbox(cfg, reset):
    """The test copy of the database (in the data folder's `test` folder): made from the real one if missing
    or with `reset`. Returns its folder."""
    import sqlite3

    from . import learn
    test_dir = paths.test_dir(cfg["data"]["dir"])
    test_db = paths.db_path(test_dir)
    if reset or not test_db.exists():
        test_dir.mkdir(parents=True, exist_ok=True)
        for f in test_dir.glob(paths.DB_NAME + "*"):
            f.unlink()
        learn.model_path(test_db).unlink(missing_ok=True)
        if Path(cfg["data"]["db"]).exists():
            src = sqlite3.connect(cfg["data"]["db"])
            dst = sqlite3.connect(test_db)
            src.backup(dst)          # consistent copy, even with WAL
            dst.close()
            src.close()
        print(f"TEST MODE: fresh copy of the database -> {test_db}")
    else:
        print(f"TEST MODE: using the existing copy {test_db} (--reset-test for a fresh one)")
    return test_dir


def cmd_app(con, cfg, a):
    from . import app
    if a.selftest:                                      # an empty data folder of its own
        import tempfile
        cfg["data"]["dir"] = tempfile.mkdtemp(prefix="zenith-selftest-")
    elif a.test:
        cfg["data"]["dir"] = str(_sandbox(cfg, a.reset_test))
        os.environ["ZENITH_TEST"] = "1"
    os.environ[paths.ENV] = cfg["data"]["dir"]          # the server (imported by app) reads it
    ok = app.run(debug=a.debug, selftest_mode=a.selftest)
    sys.stdout.flush()
    os._exit(0 if ok or not a.selftest else 1)   # at once: a normal exit can crash in GTK while the server runs


def cmd_train(con, cfg, a):
    from . import learn
    if learn.train(con, learn.model_path(cfg["data"]["db"]), cfg) is None:
        print("no votes yet: nothing to train")


def cmd_evaluate(con, cfg, a):
    from . import learn
    from . import embed
    models = tuple(a.models) if a.models else embed.active_models(cfg)
    r = learn.evaluate(con, drop=tuple(a.drop or ()), models=models)
    print(f"embedding models: {', '.join(models)}")
    fmt = lambda d: (f"stars in top 10 % {d['star_top10']:.2f} ± {d['star_top10_sd']:.2f} | "
                     f"star median pct {d['star_median']:.3f} | star AUC {d['star_auc']:.3f} | "
                     f"tier rho {d['tier_rho']:.3f} | pair acc {d['pair_acc']:.3f}")
    print(f"{'library only':14}", fmt(r["baseline"]))
    for C, d in r["model"].items():
        print(f"{'model C=' + str(C):14}", fmt(d))
    print(f"best C = {r['best_C']}  (± = spread over folds)")


def cmd_stats(con, cfg, a):
    q = lambda s: con.execute(s).fetchone()[0]
    n_all = q("SELECT COUNT(*) FROM papers")
    n_arxiv = q("SELECT COUNT(*) FROM papers WHERE origin = 'arxiv'")
    n_abs = q("SELECT COUNT(*) FROM papers WHERE abstract <> ''")
    print(f"papers:          {n_all}")
    print(f"  from arXiv:    {n_arxiv}")
    print(f"  with abstract: {n_abs}")
    for name, n, ex in con.execute("SELECT i.name, COUNT(l.paper_id), i.excluded_at FROM imports i "
                                   "LEFT JOIN library l ON l.import_id = i.id GROUP BY i.id"):
        print(f"library:         {n} from {name}" + (" (excluded)" if ex else ""))
    r = con.execute("SELECT MIN(day), MAX(day), COUNT(*) FROM fetched_days").fetchone()
    if r[2]:
        print(f"fetched days:    {r[2]} ({r[0]} .. {r[1]})")
    for m, n in con.execute("SELECT model, COUNT(*) FROM embeddings GROUP BY model"):
        print(f"embeddings {m + ':':9} {n}")
    print(f"votes:           {q('SELECT COUNT(*) FROM votes WHERE undone_at IS NULL')}")
    print(f"to read (stars): {q('SELECT COUNT(DISTINCT paper_id) FROM opens WHERE undone_at IS NULL')}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    selftest = "--selftest" in args
    on_default = not os.environ.get(paths.ENV) and not any(x.startswith("--data-dir") for x in args)
    moved = paths.adopt_psort_folder() if on_default and not selftest else None   # before anything creates Zenith's
    if selftest:   # keep everything it prints, on every OS
        import tempfile
        sys.stdout = sys.stderr = open(Path(tempfile.gettempdir()) / "zenith-selftest.log", "w",
                                       encoding="utf-8", buffering=1)
        print(f"zenith-papers {sys.argv!r} python {sys.version} executable {sys.executable}")
        import faulthandler
        faulthandler.enable(sys.stderr)                 # a crash in native code still leaves a trace
    no_console = sys.stdout is None          # the Windows app: what is printed goes to the log (below)
    if no_console:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    ap = argparse.ArgumentParser(prog="zenith-papers")
    ap.add_argument("--data-dir", help=f"data folder (default: ${paths.ENV} or {paths.default_data_dir()})")
    sub = ap.add_subparsers(dest="cmd")
    w = sub.add_parser("app", help="open Zenith in its own window (the default)")
    w.add_argument("--debug", action="store_true", help="allow the web inspector (right-click → Inspect)")
    w.add_argument("--test", action="store_true",
                   help="work on a copy of the data; nothing is recorded in the real database")
    w.add_argument("--reset-test", action="store_true", help="with --test: start from a fresh copy")
    w.add_argument("--selftest", action="store_true",
                   help=f"check the installation on an empty data folder; results in {_selftest_file()}")
    f = sub.add_parser("fetch", help="download papers from arXiv (the categories in Settings)")
    f.add_argument("--latest", action="store_true", help="the latest announcement (new + cross-listed)")
    f.add_argument("--last", type=int, metavar="N", help="papers submitted in the last N days")
    f.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", help="first submission day (with --to)")
    f.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", help="last submission day, inclusive")
    i = sub.add_parser("import", help="add a .bib / .ris file to your library")
    i.add_argument("file", nargs="?", help=".bib or .ris file")
    i.add_argument("--name", help="name of the import (default: the file name)")
    i.add_argument("--no-complete", action="store_true", help="don't fetch metadata from arXiv")
    sub.add_parser("embed", help="compute the missing embeddings (also automatic in the app)")
    sub.add_parser("train", help="retrain the ranking model on your ratings (also automatic in the app)")
    ev = sub.add_parser("evaluate", help="cross-validated: the learned model against library similarity alone")
    ev.add_argument("--drop", nargs="*", choices=["knn", "authors", "specter2", "bge"],
                    help="feature groups to leave out (ablation)")
    ev.add_argument("--models", nargs="+", choices=["specter2", "bge"],
                    help="embedding models to use (default: as in the settings)")
    sub.add_parser("stats", help="a summary of the database")
    x = sub.add_parser("export", help="back up all your data into one .zenith file")
    x.add_argument("file", nargs="?", help="default: zenith-backup-<date>.zenith")
    x.add_argument("--no-embeddings", action="store_true", help="smaller file; embeddings are recomputed later")
    r = sub.add_parser("restore", help="replace all your data with a .zenith backup or a zenith.sqlite")
    r.add_argument("file")
    r.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    ap.add_argument("--selftest", action="store_true", help="same as `app --selftest` (for the installers)")
    a = ap.parse_args(argv)
    if a.cmd is None:
        a.cmd, a.debug, a.test, a.reset_test = "app", False, False, False

    if a.data_dir:
        os.environ[paths.ENV] = str(Path(a.data_dir).expanduser().resolve())
    if not selftest:
        logs.setup(paths.data_dir(), " ".join(args) or "app", no_console=no_console)
        paths.adopt_psort_files(paths.data_dir())
    if moved:
        logs.log.info("moved Psort's data folder %s to %s", moved, paths.default_data_dir())
        print(f"moved Psort's data folder {moved} to {paths.default_data_dir()}")
    fetch.use_system_certificates()
    # the app opens its own connections (to the sandbox copy with --test): never open the real database
    # here, or a schema migration would run on it even in test mode.
    con = None if a.cmd == "app" else db.connect(paths.db_path())
    cfg = config.load(con)
    if con is not None:
        from . import embed
        embed.configure(cfg)
    {"app": cmd_app, "fetch": cmd_fetch, "import": cmd_import, "embed": cmd_embed,
     "train": cmd_train, "evaluate": cmd_evaluate, "stats": cmd_stats, "export": cmd_export,
     "restore": cmd_restore}[a.cmd](con, cfg, a)


if __name__ == "__main__":
    main()
