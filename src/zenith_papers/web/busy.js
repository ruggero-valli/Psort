// The busy indicator, shared by all pages: a message (and, for background jobs, their progress) at the top.

let busyCount = 0;

function busyBox() {
  let box = document.getElementById("busy");
  if (!box) {
    box = document.createElement("div");
    box.id = "busy";
    box.setAttribute("role", "status");
    box.innerHTML = '<span class="spin"></span><span class="msg"></span><span class="bar hidden"><i></i></span>';
    document.body.append(box);
  }
  return box;
}

/** Show the busy indicator while `work` (an async function) runs, if it takes more than a moment. */
async function busy(message, work) {
  const box = busyBox();
  box.querySelector(".msg").textContent = message;
  box.querySelector(".bar").classList.add("hidden");
  busyCount++;
  const show = setTimeout(() => box.classList.add("on"), 250);
  try {
    return await work();
  } finally {
    clearTimeout(show);
    if (--busyCount === 0) box.classList.remove("on");
  }
}

/**
 * Follow a background job until it ends: `start` (async) starts it and returns {job: id}. Its stage and
 * progress replace the busy message. Returns the job's result, or throws its error.
 */
async function followJob(start) {
  const {job} = await start();
  return watchJob(job);
}

/** Show the progress of job `id` until it ends; its result, or throws its error. */
async function watchJob(id) {
  const box = busyBox(), msg = box.querySelector(".msg"), bar = box.querySelector(".bar");
  for (;;) {
    const r = await fetch(`/api/jobs/${id}`);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const j = await r.json();
    if (j.state === "done") return j.result;
    if (j.state === "error") throw new Error(j.error);
    msg.textContent = j.stage + (j.total ? ` · ${j.done} / ${j.total}${j.unit ? " " + j.unit : ""}` : "") + "…";
    bar.classList.remove("hidden");
    bar.classList.toggle("unknown", !j.total);          // no total yet (waiting for arXiv): a moving bar
    bar.firstChild.style.width = j.total ? `${Math.round(100 * j.done / j.total)}%` : "";
    await new Promise((res) => setTimeout(res, 400));
  }
}

/** A message that stays at the top until closed; `link` = [text, href], or a node, adds a link after it. */
function notice(text, link) {
  document.getElementById("notice")?.remove();
  const box = document.createElement("div");
  box.id = "notice";
  box.setAttribute("role", "status");
  box.append(text);
  if (link instanceof Node) box.append(" ", link);
  else if (link) {
    const a = document.createElement("a");
    a.href = link[1];
    a.textContent = link[0];
    box.append(" ", a);
  }
  const close = document.createElement("button");
  close.textContent = "×";
  close.title = "Close";
  close.onclick = () => box.remove();
  box.append(close);
  document.body.append(box);
}

const JOB_TITLES = {list: "Preparing a new list…", import: "Importing a bibliography…", train: "Retraining the model…"};

/** Jobs started from another page (which was left meanwhile): show their progress here, and their outcome.
 *  Background jobs (models, embed: no page waits for them) are left out. */
async function resumeJobs() {
  let running = [];
  try { running = (await (await fetch("/api/jobs")).json()).jobs; } catch (e) { return; }
  for (const j of running.filter((j) => j.kind in JOB_TITLES)) {
    busy(JOB_TITLES[j.kind] || "Working…", () => watchJob(j.id)).then((r) => {
      if (j.kind === "list" && r.list) {
        if (location.pathname === "/") location.href = "/?list=" + r.list.id;
        else notice("✓ Your new list is ready.", ["Open it", "/?list=" + r.list.id]);
      } else if (j.kind === "list") {
        notice("No new papers in those announcements" + (r.hidden_seen ? " that you have not rated already." : "."));
      } else if (j.kind === "import") {
        notice(`✓ ${r.in_library} papers added from ${r.name}.`);
      } else if (j.kind === "train") {
        notice("✓ The model is retrained.");
      }
    }, (e) => noticeError(e.message));
  }
}

document.addEventListener("DOMContentLoaded", resumeJobs);
