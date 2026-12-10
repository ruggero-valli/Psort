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
  const box = busyBox(), msg = box.querySelector(".msg"), bar = box.querySelector(".bar");
  for (;;) {
    const r = await fetch(`/api/jobs/${job}`);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const j = await r.json();
    if (j.state === "done") return j.result;
    if (j.state === "error") throw new Error(j.error);
    msg.textContent = j.stage + (j.total ? ` · ${j.done} / ${j.total}` : "") + "…";
    bar.classList.remove("hidden");
    bar.classList.toggle("unknown", !j.total);          // no total yet (waiting for arXiv): a moving bar
    bar.firstChild.style.width = j.total ? `${Math.round(100 * j.done / j.total)}%` : "";
    await new Promise((res) => setTimeout(res, 400));
  }
}
