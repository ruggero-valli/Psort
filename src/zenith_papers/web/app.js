"use strict";

// Tiers: 1 not for me · 2 neutral · 3 interesting (votes) · 4 to read (= the star). A paper has one tier.
const STAR = 4;
const $ = (id) => document.getElementById(id);

const S = {
  list: null,       // list metadata
  items: [],        // papers in ranked order
  pos: 0,
  shownAt: 0,
  screen: "start",  // start | paper | done
  beforeSearch: null,  // list id to return to when a search is cancelled
};

// ------------------------------------------------------------------ API (serialised writes)

let queue = Promise.resolve();

async function call(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}

/** Writes go through one queue so the server sees them in order (views before later votes). */
function write(path, body) {
  const p = queue.then(() => call(path, body));
  queue = p.catch((e) => toast("⚠ " + e.message, 4000));
  return p;
}

// ------------------------------------------------------------------ helpers


function toast(msg, ms = 1200) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), ms);
}

function math(el) {
  if (window.renderMathInElement) {
    renderMathInElement(el, {
      delimiters: [{left: "$$", right: "$$", display: false}, {left: "$", right: "$", display: false}],
      throwOnError: false,
    });
  }
}

function fitTitle() {
  const box = $("titlebox"), h = $("title");
  let size = 28;
  h.style.fontSize = size + "px";
  while (h.scrollHeight > box.clientHeight && size > 15) {
    size -= 1;
    h.style.fontSize = size + "px";
  }
}

function show(screen) {
  S.screen = screen;
  for (const id of ["start", "paper", "done"]) $(id).classList.toggle("hidden", id !== screen);
  $("keys").classList.toggle("hidden", screen !== "paper");
}

function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  Object.assign(e, attrs);
  if (text !== undefined) e.textContent = text;
  return e;
}

const savedPos = (lid) => parseInt(localStorage.getItem("zenith.pos." + lid) || "-1", 10);
const savePos = () => S.list && localStorage.setItem("zenith.pos." + S.list.id, S.pos);

function urls(p) {
  if (p.is_arxiv) return {abs: `https://arxiv.org/abs/${p.id}`, pdf: `https://arxiv.org/pdf/${p.id}`};
  const doi = p.doi ? `https://doi.org/${p.doi}` : null;
  return {abs: doi, pdf: doi};
}

/**
 * Open a URL in a background tab by simulating a Ctrl+click (Cmd+click on macOS) on a temporary
 * link: browsers open modifier-clicked links without switching to them. Must run inside a user
 * action (key press or click). EXPERIMENTAL: if your browser ignores it, nothing opens.
 */
function openTab(url) {
  const a = el("a", {href: url, target: "_blank", rel: "noopener"}, ".");
  a.style.cssText = "position:fixed;left:-100px;top:0;";
  document.body.append(a);
  const mac = /Mac/.test(navigator.platform);
  a.dispatchEvent(new MouseEvent("click", {
    ctrlKey: !mac, metaKey: mac, bubbles: true, cancelable: true, view: window, button: 0,
  }));
  a.remove();
}

// ------------------------------------------------------------------ start screen

async function showStart() {
  leave();
  show("start");
  S.beforeSearch = null;
  setListInfo(null);
  $("progress").textContent = "";
  const opt = await call("/api/options");
  if (opt.fresh && !localStorage.getItem("zenith.welcomed")) {   // a new user: the welcome page first
    location.replace("/welcome");
    return;
  }
  $("version").textContent = `Zenith ${opt.version} · ${opt.categories.join(", ")}`;
  checkUpdate();
  const L = opt.listings;
  $("testbanner").classList.toggle("hidden", !opt.test_mode);
  const fmt = (d) => new Date(d.date + "T12:00").toLocaleDateString(undefined, {weekday: "short", day: "numeric", month: "short"});
  const sel = $("lastn");
  const prev = sel.value || "1";
  sel.replaceChildren();
  L.forEach((d, k) => {
    const n = k + 1;
    const range = n === 1 ? fmt(L[0]) : `${fmt(L[k])} – ${fmt(L[0])}`;
    const stored = L.slice(0, n).reduce((a, x) => a + x.n_papers, 0);
    sel.append(el("option", {value: String(n)},
      `${n === 1 ? "Last day" : `Last ${n} days`}  (${range}${stored ? ` · ${stored} papers` : ""})`));
  });
  sel.value = prev;
  if (!$("dto").value) {
    $("dto").value = L[0].date;
    $("dfrom").value = L[Math.min(4, L.length - 1)].date;
  }
  const r = $("resume");
  r.replaceChildren();
  if (opt.last_list) {
    const ll = opt.last_list;
    const what = ll.kind === "search" ? `search “${ll.query}”`
      : ll.date_from === ll.date_to ? `listing ${ll.date_from}` : `listings ${ll.date_from} – ${ll.date_to}`;
    const b = el("button", {}, `↻ Resume last list (${what})`);
    b.onclick = () => openList(ll.id);
    r.append(b);
  }
}

/** Say when a newer Zenith exists (asked once per start screen; silent when offline). */
async function checkUpdate() {
  try {
    const u = await call("/api/update");
    if (!u.newer) return;
    const box = $("update");
    box.replaceChildren("Zenith " + u.newer.version + " is available (you have " + u.current + "). ",
      el("a", {href: u.newer.url, target: "_blank", rel: "noopener"}, "Download it"),
      " — your data is kept when you install it.");
    box.classList.remove("hidden");
  } catch (e) { /* no update information */ }
}

async function newList(body) {
  body.include_seen = $("include-seen").checked;
  $("status").textContent = "Fetching from arXiv and ranking…";
  for (const id of ["go-last", "go-custom"]) $(id).disabled = true;
  try {
    const res = await busy("Fetching new papers from arXiv and ranking them…",
                           () => followJob(() => call("/api/jobs/list", body)));
    $("status").textContent = "";
    (res.warnings || []).forEach((w) => toast("⚠ " + w, 5000));
    if (!res.list) {
      $("status").textContent = res.hidden_seen
        ? `All ${res.hidden_seen} papers in those listings were already rated (tick “include” to see them again).`
        : "No papers found for those listings.";
      return;
    }
    if (res.hidden_seen) toast(`${res.hidden_seen} papers you already rated are hidden`, 3000);
    startList(res);
  } catch (e) {
    $("status").textContent = "⚠ " + e.message;
  } finally {
    for (const id of ["go-last", "go-custom"]) $(id).disabled = false;
  }
}

async function openList(id) {
  startList(await busy("Loading the list…", () => call(`/api/lists/${id}`)));
}

function listName(L) {
  return L.date_from === L.date_to ? `listing ${L.date_from}` : `listings ${L.date_from} – ${L.date_to}`;
}

function setListInfo(L) {
  $("listinfo").textContent = L ? listName(L) : "";
  const searching = !!(L && L.kind === "search");
  $("topsearch").classList.toggle("active", searching);
  $("topsearch").classList.toggle("hidden", !L);           // searching needs an open list
  $("search-cancel").classList.toggle("hidden", !searching);
  $("query").disabled = !L;
  $("query").value = searching ? L.query : "";
}

function startList(res) {
  S.list = res.list;
  S.items = res.items;
  const saved = savedPos(S.list.id);
  if (saved >= 0) S.pos = Math.min(saved, S.items.length);
  else {
    const viewed = new Set(res.viewed_positions || []);
    S.pos = 0;
    while (S.pos < S.items.length && viewed.has(S.pos)) S.pos++;
  }
  setListInfo(S.list);
  render();
}

// ------------------------------------------------------------------ paper view

function render() {
  savePos();
  if (S.pos >= S.items.length) return renderDone();
  show("paper");
  const p = S.items[S.pos];
  S.shownAt = performance.now();
  $("progress").textContent = `${S.pos + 1} / ${S.items.length}` + (S.list.kind === "search" ? " matches" : "");

  const t = $("title");
  t.textContent = p.title;
  math(t);
  fitTitle();

  const a = $("authors");
  a.replaceChildren();
  const MAX = 12;
  a.append(document.createTextNode(p.authors.slice(0, MAX).join(", ")));
  if (p.authors.length > MAX) {
    const more = el("span", {className: "more"}, ` … +${p.authors.length - MAX} more`);
    more.onclick = () => { a.textContent = p.authors.join(", "); };
    a.append(more);
  }

  const m = $("meta");
  m.replaceChildren();
  m.append(el("span", {}, p.id.startsWith("doi:") || p.id.startsWith("zot:") ? "" : p.id + "  "));
  const cats = [p.primary_category, ...(p.categories || []).filter((c) => c !== p.primary_category)].filter(Boolean);
  cats.forEach((c, k) => m.append(el("span", {className: "cat" + (k === 0 ? " primary" : "")}, c)));
  const bits = [p.announced && `announced ${p.announced}`, p.comments, p.journal_ref].filter(Boolean);
  if (bits.length) m.append(el("span", {}, "  " + bits.join(" · ")));
  math(m);

  const w = $("why");
  w.replaceChildren();
  const why = p.why || {};
  const kws = why.keywords || [];
  if (why.match) w.append(el("span", {}, `search match: ${why.match}` + (kws.length ? "  ·  " : "")));
  if (kws.length) {
    w.append(el("span", {}, "matches "));
    kws.forEach((k, i) => {
      w.append(el("b", {}, k));
      if (i < kws.length - 1) w.append(el("span", {}, ", "));
    });
  }
  if (why.author) {
    if (w.childNodes.length) w.append(el("span", {}, "  ·  "));
    w.append(el("b", {}, why.author.name));
    w.append(el("span", {}, `, co-author of ${why.author.n} papers in your library`));
  }
  if (why.similar_to && why.similar_to.title) {
    if (w.childNodes.length) w.append(el("span", {}, "  ·  "));
    w.append(el("span", {}, "similar to "));
    w.append(el("i", {}, why.similar_to.title.length > 90 ? why.similar_to.title.slice(0, 90) + "…" : why.similar_to.title));
  }
  math(w);

  renderState();

  const ab = $("abstract");
  ab.textContent = p.abstract || "(no abstract)";
  math(ab);
  window.scrollTo(0, 0);
}

/** Star, badges and the highlighted vote button: everything that changes without moving. */
function renderState() {
  const p = S.items[S.pos];
  const star = $("star");
  star.textContent = p.opened ? "★" : "☆";
  star.classList.toggle("on", !!p.opened);
  star.title = p.opened ? "To read (click to remove)  [s]" : "Mark as to read  [s]";

  const tier = p.opened ? STAR : p.vote;
  document.querySelectorAll("#keys button[data-v]").forEach((b) => {
    b.classList.toggle("selected", tier === parseInt(b.dataset.v, 10));
  });
  $("btn-prev").disabled = S.pos === 0;

  const b = $("badges");
  b.replaceChildren();
  if (p.library && p.library.length) b.append(el("span", {className: "badge"}, `in your ${p.library.join(" + ")} library`));
  // neutral on purpose: no colour and no original rank, to avoid biasing the vote
  if (p.explore) b.append(el("span", {className: "badge",
    title: "Shown to learn about papers the current ranking puts lower. Vote it like any other."}, "exploring"));
}

function renderDone() {
  show("done");
  $("progress").textContent = `${S.items.length} / ${S.items.length}`;
  const starred = S.items.filter((p) => p.opened).length;
  const votes = S.items.filter((p) => p.vote && !p.opened).length;
  $("done-summary").textContent = `${S.items.length} papers · ${starred} to read · ${votes} other votes.`;
}

/** Record the view of the current paper (with dwell time). */
function leave() {
  if (S.screen !== "paper" || !S.list || S.pos >= S.items.length) return;
  const p = S.items[S.pos];
  write("/api/view", {list_id: S.list.id, paper_id: p.id, position: S.pos,
                      dwell_ms: Math.round(performance.now() - S.shownAt)});
  S.screen = "leaving";
}

function undoVote(p) {
  const pending = p.votePromise || Promise.resolve(p.vote_id);
  pending.then((id) => id && write(`/api/vote/${id}/undo`, {}));
  p.vote = null;
  p.vote_id = null;
  p.votePromise = null;
}

/** Rate the paper and move on: 1–3 vote, 4 stars ("to read"). The tiers exclude each other (the server
 *  removes the star when voting). Choosing the tier the paper already has removes it (and stays). */
function vote(n) {
  const p = S.items[S.pos];
  const current = p.opened ? STAR : p.vote;
  if (n === current) {
    if (n === STAR) setStar(false);
    else undoVote(p);
    toast(n === STAR ? "removed from “to read”" : "vote removed");
    return renderState();
  }
  if (n === STAR) {
    setStar(true);
    return next();
  }
  // keep the promise: an undo may come before the server has answered
  p.votePromise = write("/api/vote", {list_id: S.list.id, paper_id: p.id, position: S.pos, vote: n})
    .then((r) => r.vote_id);
  p.vote = n;
  p.opened = false;
  next();
}

function next() {
  leave();
  S.pos++;
  render();
}

function prev() {
  if (S.pos === 0) return;
  leave();
  S.pos--;
  render();
}

function setStar(on) {
  const p = S.items[S.pos];
  if (!!p.opened === on) return;
  p.opened = on;
  if (on) write("/api/open", {paper_id: p.id, list_id: S.list.id, kind: "star"});
  else write(`/api/unopen/${p.id}`, {});
  renderState();
}

function openLink(kind) {
  const p = S.items[S.pos];
  const u = urls(p)[kind];
  if (!u) return toast("no link for this paper");
  openTab(u);
}

// ------------------------------------------------------------------ search

async function runSearch() {
  const q = $("query").value.trim();
  if (!S.list) return;
  if (!q) return S.list.kind === "search" ? cancelSearch() : undefined;
  // always search the original list, also when refining a search
  const base = (S.list.kind === "search" && S.beforeSearch) || S.list.id;
  $("query").blur();
  try {
    const res = await busy("Searching…", () => call("/api/search", {query: q, list_id: base}));
    if (!res.list) {
      toast(`no matches for “${q}” among ${res.n_searched} papers`, 2500);
      $("query").value = S.list.kind === "search" ? S.list.query : "";
      return;
    }
    leave();
    S.beforeSearch = base;
    localStorage.removeItem("zenith.pos." + res.list.id);
    startList(res);
    toast(`${res.items.length} of ${res.n_searched} papers match`, 2000);
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

async function cancelSearch() {
  leave();
  const back = S.beforeSearch;
  S.beforeSearch = null;
  if (back) await openList(back);
  else showStart();
}

// ------------------------------------------------------------------ keyboard

document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.repeat && e.target.id !== "query") {   // holding a key down acts only once
    e.preventDefault();
    return;
  }
  if (e.target.id === "query") {
    if (e.key === "Enter") runSearch();
    else if (e.key === "Escape") {
      if (S.list) $("query").value = S.list.kind === "search" ? S.list.query : "";
      e.target.blur();
    }
    return;
  }
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;

  if (S.screen === "done") {
    if (e.key === "ArrowLeft") { e.preventDefault(); S.pos = S.items.length; prev(); }
    return;
  }
  if (S.screen !== "paper") return;     // the start screen is mouse-driven

  if ("1234".includes(e.key) && e.key.length === 1) {
    e.preventDefault();
    return vote(parseInt(e.key, 10));
  }
  const act = {
    " ": next, ArrowRight: next, ArrowLeft: prev,
    p: () => openLink("pdf"), o: () => openLink("abs"),
    s: () => setStar(!S.items[S.pos].opened),
  }[e.key];
  if (act) {
    e.preventDefault();
    act();
  }
});

window.addEventListener("resize", () => S.screen === "paper" && fitTitle());
window.addEventListener("beforeunload", () => {
  if (S.screen === "paper" && S.list && S.pos < S.items.length) {
    const p = S.items[S.pos];
    navigator.sendBeacon("/api/view", new Blob([JSON.stringify({
      list_id: S.list.id, paper_id: p.id, position: S.pos,
      dwell_ms: Math.round(performance.now() - S.shownAt)})], {type: "application/json"}));
  }
});

/** KaTeX fonts use font-display:block and load on first use, which hides math for a moment
 *  (a visible flicker). Load all of them once, up front. */
function preloadMathFonts() {
  document.fonts.forEach((f) => { if (f.family.includes("KaTeX")) f.load().catch(() => {}); });
}

document.addEventListener("DOMContentLoaded", () => {
  preloadMathFonts();
  document.querySelector("#topbar .brand").onclick = showStart;
  $("home-link").onclick = (e) => { e.preventDefault(); showStart(); };
  $("go-last").onclick = () => newList({last: parseInt($("lastn").value, 10)});
  $("go-custom").onclick = () => newList({date_from: $("dfrom").value, date_to: $("dto").value});
  $("search-cancel").onclick = cancelSearch;
  $("done-back").onclick = () => { S.pos = S.items.length; prev(); };
  $("done-home").onclick = showStart;
  $("star").onclick = () => { $("star").blur(); if (S.screen === "paper") setStar(!S.items[S.pos].opened); };
  const actions = {prev, next, pdf: () => openLink("pdf"), abs: () => openLink("abs")};
  document.querySelectorAll("#keys button").forEach((b) => {
    b.addEventListener("click", () => {
      b.blur();                     // so that a later Space/Enter does not "click" it again
      if (S.screen !== "paper") return;
      if (b.dataset.v) vote(parseInt(b.dataset.v, 10));
      else actions[b.dataset.act]();
    });
  });
  const asked = new URLSearchParams(location.search).get("list");   // /?list=ID (from the welcome page)
  if (asked) {
    history.replaceState(null, "", "/");
    openList(parseInt(asked, 10)).catch((e) => { showStart(); toast("⚠ " + e.message, 4000); });
  } else showStart().catch((e) => { $("status").textContent = "⚠ " + e.message; });
});
