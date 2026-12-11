// Problem reports, on every page: next to each error message a "Report this problem" link opens a box with a
// report (the error, Zenith's version and system, the end of its log) to edit, then send as a GitHub issue
// or copy. Errors that no page shows itself are shown at the top, with the link, and written to the log.

const ISSUE_URL_MAX = 7500;          // GitHub refuses longer addresses

/** The "Report this problem" link for `message`. */
function reportLink(message) {
  const a = document.createElement("a");
  a.href = "#";
  a.className = "report-link";
  a.textContent = "Report this problem";
  a.title = "Prepare a report of this problem to send to Zenith's developer";
  a.onclick = (e) => { e.preventDefault(); openReport(message); };
  return a;
}

/** "⚠ message  Report this problem", for a status line: node.replaceChildren(errorLine(message)). */
function errorLine(message) {
  const f = document.createDocumentFragment();
  f.append("⚠ " + message + " ", reportLink(message));
  return f;
}

/** An error at the top of the page, until closed. */
function noticeError(message) {
  notice("⚠ " + message, reportLink(message));
}

const reportPage = () => location.pathname + location.search;

async function openReport(message = "") {
  let rep;
  try {
    const r = await fetch("/api/report", {method: "POST", headers: {"Content-Type": "application/json"},
                                          body: JSON.stringify({message, page: reportPage()})});
    rep = await r.json();
    if (!r.ok) throw new Error(rep.detail || r.statusText);
  } catch (e) {                       // Zenith's server does not answer: a report without version and log
    rep = {title: message ? "Error: " + message.slice(0, 80) : "Problem: ", log: "",
           issues_url: "https://github.com/ruggero-valli/Zenith/issues/new",
           text: `**What happened**\n\n${message || "(describe the problem here)"}\n\n` +
                 `(Zenith could not add its version and log: ${e.message})`};
  }
  const make = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids);
    return n;
  };
  const title = make("input", {type: "text", value: rep.title, spellcheck: false, ariaLabel: "title"});
  const text = make("textarea", {value: rep.text, rows: 16, spellcheck: false, ariaLabel: "report"});
  const status = make("p", {className: "status"});
  const say = (t) => { status.textContent = t; };
  const showLog = make("button", {type: "button", textContent: "Show the log file"});
  const copy = make("button", {type: "button", textContent: "Copy report"});
  const close = make("button", {type: "button", textContent: "Close"});
  const issue = make("button", {type: "button", className: "primary", textContent: "Open a GitHub issue"});
  const box = make("dialog", {className: "ask report"},
    make("h3", {textContent: "Report a problem"}),
    make("p", {textContent: "Zenith sends nothing by itself. Read the report below and change what you like (add what " +
      "you were doing; remove what you would rather not share). Then open a GitHub issue with it (in your browser, " +
      "with a GitHub account), or copy it into an email."}),
    make("label", {}, "Title ", title), text, status,
    make("div", {className: "buttons"}, showLog, make("span", {className: "spacer"}), copy, close, issue));
  const done = () => { box.close(); box.remove(); };
  close.onclick = done;
  box.addEventListener("cancel", (e) => { e.preventDefault(); done(); });
  showLog.onclick = async () => {
    if (inDesktopApp()) {
      const r = await window.pywebview.api.show_log();
      say(r && r.error ? "⚠ " + r.error : "The log is " + (r ? r.path : rep.log));
    } else window.open("/api/log", "_blank");
  };
  copy.onclick = async () => {
    const all = title.value + "\n\n" + text.value;
    try { await navigator.clipboard.writeText(all); }
    catch (e) {                                    // no clipboard access (some web views): the old way
      const t = make("textarea", {value: all});
      box.append(t);
      t.select();
      document.execCommand("copy");
      t.remove();
    }
    say("✓ Copied. Paste it into an email to the developer, or into a GitHub issue.");
  };
  issue.onclick = () => {
    const [url, cut] = issueUrl(rep.issues_url, title.value, text.value);
    if (inDesktopApp()) window.pywebview.api.open_external(url);
    else window.open(url, "_blank", "noopener");
    say(cut ? "The report was too long for GitHub's address: the oldest lines of the log were left out. " +
              "“Copy report” has all of it, to paste into the issue."
            : "The issue opens in your browser: check it there and press “Create”.");
  };
  document.body.append(box);
  box.showModal();
  text.focus();
  text.setSelectionRange(0, 0);
  text.scrollTop = 0;
}

/** The address of a new GitHub issue with this title and text: [url, true if lines were left out]. Too long,
 *  the log's oldest lines go first, then the end of the text. */
function issueUrl(base, title, body) {
  const url = (b) => `${base}?title=${encodeURIComponent(title)}&body=${encodeURIComponent(b)}`;
  let lines = body.split("\n"), cut = false;
  const fence = lines.indexOf("```");
  while (url(lines.join("\n")).length > ISSUE_URL_MAX && fence >= 0 && lines[fence + 1] !== undefined &&
         lines[fence + 1] !== "```") {
    lines.splice(fence + 1, 1);
    cut = true;
  }
  body = lines.join("\n");
  while (url(body).length > ISSUE_URL_MAX) {
    body = body.slice(0, Math.floor(body.length * 0.9));
    cut = true;
  }
  return [url(body), cut];
}

/** An error no page handled: shown at the top, and logged. */
function pageError(message, detail) {
  if (!message || /ResizeObserver loop|^Script error\.?$/.test(message)) return;
  fetch("/api/log", {method: "POST", headers: {"Content-Type": "application/json"},
                     body: JSON.stringify({message: detail || message, page: reportPage()})}).catch(() => {});
  noticeError(message);
}

window.addEventListener("error", (e) => pageError((e.message || "").replace(/^Uncaught /, ""), e.error && e.error.stack));
window.addEventListener("unhandledrejection", (e) => {
  const r = e.reason;
  pageError(r && r.message ? r.message : String(r), r && r.stack);
});
