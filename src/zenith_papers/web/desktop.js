/**
 * In the Zenith app window (pywebview) instead of a browser tab: Zenith's own pages open in the same window
 * (also those meant for a new tab), every other link opens in the system browser, and downloads go through
 * a Save dialog (desktopSave). In a browser this file does nothing.
 */
const inDesktopApp = () => !!(window.pywebview && window.pywebview.api);

document.addEventListener("click", (e) => {
  if (!inDesktopApp()) return;
  const a = e.target.closest && e.target.closest("a[href]");
  if (!a || a.hasAttribute("download")) return;
  const url = new URL(a.href, location.href);
  if (url.origin === location.origin) {
    if (a.target === "_blank") {
      e.preventDefault();
      location.href = url.href;
    }
    return;
  }
  if (url.protocol === "http:" || url.protocol === "https:") {
    e.preventDefault();
    window.pywebview.api.open_external(url.href);
  }
}, true);

/** Save the server's file at `url` with a Save dialog. Returns the path, or null if cancelled. */
async function desktopSave(url) {
  const r = await window.pywebview.api.save(url);
  if (r && r.error) throw new Error(r.error);
  return r ? r.path : null;
}
