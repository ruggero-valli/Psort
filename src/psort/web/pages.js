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
  for (const [href, label] of [["/reading", "Reading list"], ["/history", "History"], ["/stats", "Stats"],
                               ["/training", "Training data"], ["/settings", "Settings"]])
    links.append(el("a", {href, textContent: label, className: href === here ? "here" : ""}));
  links.append(helpLink(here));
  document.body.prepend(el("header", {id: "topbar"}, b, el("span", {className: "spacer"}), links));
}

/** The user guide (online), at the section about page `here`. Opens in the browser. */
const GUIDE = "https://ruggero-valli.github.io/Psort/";
const GUIDE_SECTION = {"/": "daily/", "/reading": "pages/#reading-list", "/history": "pages/#history",
                       "/stats": "pages/#stats", "/training": "pages/#training-data",
                       "/settings": "pages/#settings", "/welcome": "first-start/"};

function helpLink(here) {
  return el("a", {href: GUIDE + (GUIDE_SECTION[here] || ""), target: "_blank", rel: "noopener",
                  className: "help", textContent: "?", title: "User guide (opens in your browser)"});
}

/** PUT settings {section: {key: value}}; returns the server's settings or throws its message. */
async function putSettings(changes) {
  const r = await fetch("/api/settings", {method: "PUT", headers: {"Content-Type": "application/json"},
                                          body: JSON.stringify(changes)});
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || r.statusText);
  return body;
}

const ASTRO_PH = [["CO", "Cosmology and Nongalactic Astrophysics"], ["EP", "Earth and Planetary Astrophysics"],
                  ["GA", "Astrophysics of Galaxies"], ["HE", "High Energy Astrophysical Phenomena"],
                  ["IM", "Instrumentation and Methods for Astrophysics"], ["SR", "Solar and Stellar Astrophysics"]];

/**
 * Choose arXiv categories: all of astro-ph, some of its subcategories, and any other categories typed in.
 * Returns {node, value()}; value() is the list for the setting arxiv.categories.
 */
function categoryPicker(current) {
  const all = current.includes("astro-ph*") || current.includes("astro-ph");
  const allBox = el("input", {type: "checkbox", checked: all});
  const subs = ASTRO_PH.map(([code, name]) => {
    const box = el("input", {type: "checkbox", checked: all || current.includes("astro-ph." + code)});
    box.value = "astro-ph." + code;
    return el("label", {className: "sub"}, box, ` astro-ph.${code} `, el("span", {className: "muted", textContent: name}));
  });
  const boxes = subs.map((l) => l.querySelector("input"));
  const sync = () => boxes.forEach((b) => { b.disabled = allBox.checked; if (allBox.checked) b.checked = true; });
  allBox.onchange = sync;
  sync();
  const other = el("input", {type: "text", className: "other", spellcheck: false, placeholder: "e.g. gr-qc physics.space-ph",
    value: current.filter((c) => !c.startsWith("astro-ph")).join(" ")});
  const node = el("div", {className: "categories"},
    el("label", {}, allBox, " ", el("b", {textContent: "astro-ph"}), " — all of astrophysics"),
    el("div", {className: "subs"}, ...subs),
    el("label", {className: "otherline"}, "Other arXiv categories: ", other));
  return {node, value() {
    const out = allBox.checked ? ["astro-ph*"] : boxes.filter((b) => b.checked).map((b) => b.value);
    return [...out, ...other.value.split(/[\s,;]+/).filter(Boolean)];
  }};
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
