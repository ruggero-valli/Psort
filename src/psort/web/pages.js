// Shared helpers for the sub pages (reading list, history, stats).
const LOGO = '<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M8 54L22 42 33 46 44 28 54 12" fill="none" stroke="#2f5fb3" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><circle cx="8" cy="54" r="3.4" fill="currentColor" opacity=".4"/><circle cx="22" cy="42" r="4" fill="currentColor" opacity=".55"/><circle cx="33" cy="46" r="3.6" fill="currentColor" opacity=".5"/><circle cx="44" cy="28" r="4.8" fill="currentColor" opacity=".75"/><path d="M54 2.5l3.4 7 7.7 1.1-5.6 5.4 1.3 7.7-6.8-3.6-6.8 3.6 1.3-7.7-5.6-5.4 7.7-1.1z" fill="#e0a800"/></svg>';

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.filter((k) => k !== null && k !== undefined));
  return e;
}

/** The top bar, laid out like the paper view's: logo (home) on the left, the pages on the right. */
function nav(here) {
  const b = el("a", {className: "brand", href: "/", title: "Home"});
  b.innerHTML = LOGO + "Psort";
  b.querySelector("svg").classList.add("logo");
  const links = el("nav", {className: "toplinks"});
  for (const [href, label] of [["/reading", "Reading list"], ["/history", "History"], ["/stats", "Stats"], ["/training", "Training data"]])
    links.append(el("a", {href, textContent: label, className: href === here ? "here" : ""}));
  document.body.prepend(el("header", {id: "topbar"}, b, el("span", {className: "spacer"}), links));
}

function paperUrl(p) {
  return p.is_arxiv ? `https://arxiv.org/abs/${p.id}` : (p.doi ? `https://doi.org/${p.doi}` : "#");
}

function shortAuthors(a) {
  return a.length > 6 ? a.slice(0, 6).join(", ") + " et al." : a.join(", ");
}

function math(node) {
  if (window.renderMathInElement)
    renderMathInElement(node, {delimiters: [{left: "$", right: "$", display: false}], throwOnError: false});
}

async function post(url, body) {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"},
                              body: body === undefined ? undefined : JSON.stringify(body)});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

/** Show the busy indicator while `work` (an async function) runs, if it takes more than a moment. */
let busyCount = 0;
async function busy(message, work) {
  let box = document.getElementById("busy");
  if (!box) {
    box = document.createElement("div");
    box.id = "busy";
    box.setAttribute("role", "status");
    box.innerHTML = '<span class="spin"></span><span class="msg"></span>';
    document.body.append(box);
  }
  box.querySelector(".msg").textContent = message;
  busyCount++;
  const show = setTimeout(() => box.classList.add("on"), 250);
  try {
    return await work();
  } finally {
    clearTimeout(show);
    if (--busyCount === 0) box.classList.remove("on");
  }
}

/** Download a file made by the server (the indicator shows while it is being prepared). */
async function download(url, message) {
  if (inDesktopApp()) {                          // the app window has no downloads: a Save dialog instead
    await busy(message, () => desktopSave(url));
    return;
  }
  await busy(message, async () => {
    const r = await fetch(url);
    if (!r.ok) throw new Error(await r.text());
    const name = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || "download";
    const a = el("a", {href: URL.createObjectURL(await r.blob()), download: name});
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  });
}
