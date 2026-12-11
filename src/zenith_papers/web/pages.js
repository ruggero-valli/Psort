// Shared helpers for the sub pages (reading list, history, stats).
const LOGO = '<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M13 21 51 11 26 34 8 54 56 43" fill="none" stroke="#2f5fb3" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><circle cx="8" cy="54" r="3.2" fill="currentColor" opacity=".4"/><circle cx="56" cy="43" r="3.6" fill="currentColor" opacity=".5"/><circle cx="26" cy="34" r="4.2" fill="currentColor" opacity=".6"/><circle cx="13" cy="21" r="4.8" fill="currentColor" opacity=".75"/><path d="M51 1L53.6 7.4L60.5 7.9L55.3 12.4L56.9 19.1L51 15.5L45.1 19.1L46.7 12.4L41.5 7.9L48.4 7.4z" fill="#e0a800"/></svg>';

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.filter((k) => k !== null && k !== undefined));
  return e;
}

/** The top bar, laid out like the paper view's: logo (home) on the left, the pages on the right. */
function nav(here) {
  const b = el("a", {className: "brand", href: "/", title: "Home"});
  b.innerHTML = LOGO + "Zenith";
  b.querySelector("svg").classList.add("logo");
  const links = el("nav", {className: "toplinks"});
  for (const [href, label] of [["/", "Home"], ["/reading", "Reading list"], ["/history", "History"], ["/stats", "Stats"],
                               ["/training", "Training data"], ["/settings", "Settings"]])
    links.append(el("a", {href, textContent: label, className: href === here ? "here" : ""}));
  links.append(helpLink(here));
  document.body.prepend(el("header", {id: "topbar"}, b, el("span", {className: "spacer"}), links));
}

/** The user guide (online), at the section about page `here`. Opens in the browser. */
const GUIDE = "https://ruggero-valli.github.io/Zenith/";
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

/**
 * The keyword editor: one box per keyword and an empty box at the end for the next one. A comma, semicolon
 * or Enter starts the next keyword; pasted lists are split the same way. onchange() after every edit.
 * Returns {node, value(), set(list)}.
 */
function keywordList(current, onchange = () => {}) {
  const node = el("div", {className: "keywords"});
  const rows = () => [...node.children];
  const boxes = () => rows().map((r) => r.querySelector("input"));

  function row(text = "") {
    const box = el("input", {type: "text", value: text, spellcheck: false, autocomplete: "off",
                             placeholder: "add a keyword", ariaLabel: "keyword"});
    const del = el("button", {type: "button", className: "del", textContent: "×", title: "Remove this keyword",
                              ariaLabel: "remove keyword"});
    const r = el("div", {className: "kw"}, box, del);
    del.onclick = () => { remove(r); onchange(); };
    box.oninput = () => {
      if (/[,;\n]/.test(box.value)) split(r, box.value);
      tidy();
      onchange();
    };
    box.onpaste = (e) => {
      const text = (e.clipboardData || window.clipboardData).getData("text");
      if (!/[,;\n]/.test(text)) return;
      e.preventDefault();
      split(r, box.value.slice(0, box.selectionStart) + text + box.value.slice(box.selectionEnd));
      tidy();
      onchange();
    };
    box.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (box.value.trim()) (r.nextSibling?.querySelector("input"))?.focus();
      } else if (e.key === "Backspace" && !box.value && r.previousSibling) {
        e.preventDefault();
        const prev = r.previousSibling.querySelector("input");
        if (r !== node.lastChild) remove(r);
        prev.focus();
      }
    };
    box.onblur = () => setTimeout(tidy, 0);
    return r;
  }

  /** Text with separators: its keywords fill this row and new rows after it; the part after the last
   * separator (being typed) goes in the last new row, which gets the focus. */
  function split(r, text) {
    const parts = text.split(/[,;\n]/).map((t) => t.trim());
    const rest = parts.pop(), done = parts.filter(Boolean);
    const box = r.querySelector("input");
    if (!done.length) { box.value = rest; return; }
    box.value = done[0];
    let at = r;
    for (const t of [...done.slice(1), rest]) { const n = row(t); at.after(n); at = n; }
    const focus = at.querySelector("input");
    focus.focus();
    focus.setSelectionRange(focus.value.length, focus.value.length);
  }

  function remove(r) {
    const next = r.nextSibling;
    r.remove();
    tidy();
    (next || node.lastChild)?.querySelector("input").focus();
  }

  /** Exactly one empty box, the last; empty boxes elsewhere go, except the one being typed in. */
  function tidy() {
    for (const r of rows().slice(0, -1)) {
      const b = r.querySelector("input");
      if (!b.value.trim() && b !== document.activeElement) r.remove();
    }
    if (!node.lastChild || node.lastChild.querySelector("input").value.trim()) node.append(row());
    rows().forEach((r) => r.classList.toggle("empty", !r.querySelector("input").value.trim()));
  }

  function set(list) {
    node.replaceChildren(...list.map((t) => row(t)));
    tidy();
  }

  set(current);
  return {node, set, value: () => boxes().map((b) => b.value.trim()).filter(Boolean)};
}

/**
 * Zenith's own question box (the browser's confirm() is titled with the page's address). Resolves true for
 * `ok`, false for `cancel` or Escape; with cancel: null it only informs (see tell). report: an error message,
 * for a "Report this problem" button.
 */
function ask(message, {ok = "OK", cancel = "Cancel", danger = false, report = null} = {}) {
  return new Promise((resolve) => {
    const okButton = el("button", {type: "button", className: danger ? "primary danger" : "primary", textContent: ok});
    const buttons = el("div", {className: "buttons"});
    if (report !== null)
      buttons.append(el("button", {type: "button", textContent: "Report this problem",
                                   onclick: () => { done(false); openReport(report); }}),
                     el("span", {className: "spacer"}));
    const cancelButton = cancel === null ? null
      : el("button", {type: "button", textContent: cancel, onclick: () => done(false)});
    if (cancelButton) buttons.append(cancelButton);
    buttons.append(okButton);
    const box = el("dialog", {className: "ask"}, el("p", {textContent: message}), buttons);
    const done = (answer) => { box.close(); box.remove(); resolve(answer); };
    okButton.onclick = () => done(true);
    box.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });   // Escape
    document.body.append(box);
    box.showModal();
    (danger && cancelButton ? cancelButton : okButton).focus();   // Enter never confirms a destructive action
  });
}

/** A message to acknowledge, in Zenith's own box (instead of alert()). */
const tell = (message) => ask(message, {cancel: null});

/** An error to acknowledge, with a "Report this problem" button. */
const tellError = (message) => ask("⚠ " + message, {cancel: null, report: message});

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
