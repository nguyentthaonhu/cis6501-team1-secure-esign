/* ==========================================================================
   Shared helpers for all pages (vanilla JS, no build step).
   Exposed as window.UI so each page script can use them.
   ========================================================================== */
(function () {
  "use strict";

  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const pad = (n) => String(n).padStart(2, "0");

  /** Escape text before putting it inside an HTML string (names, filenames, emails...). */
  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  /** "08 Oct 2026, 00:42 UTC" — every timestamp in the app is shown in UTC. */
  function fmtUtc(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return `${pad(d.getUTCDate())} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}, ` +
           `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
  }

  /** Inline SVG icon from /static/img/icons.svg */
  function icon(name) {
    return `<svg class="icon" aria-hidden="true" focusable="false"><use href="/static/img/icons.svg#${name}"></use></svg>`;
  }

  /** Turn a FastAPI error body into one readable sentence. */
  function formatDetail(data, fallback) {
    const detail = data && data.detail;
    if (!detail) return fallback || "Something went wrong. Please try again.";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => {
        const field = Array.isArray(d.loc) ? d.loc.filter((p) => p !== "body").join(" › ") : "";
        return field ? `${field}: ${d.msg}` : d.msg;
      }).join(" ");
    }
    return fallback || "Something went wrong. Please try again.";
  }

  /**
   * fetch() wrapper that always resolves to { ok, status, data }.
   * Network failures come back as status 0 instead of throwing.
   */
  async function api(url, options = {}) {
    try {
      const res = await fetch(url, {
        credentials: "same-origin",
        cache: "no-store",
        ...options,
        headers: { Accept: "application/json", ...(options.headers || {}) }
      });
      let data = null;
      const type = res.headers.get("content-type") || "";
      if (type.includes("application/json")) {
        data = await res.json().catch(() => null);
      }
      return { ok: res.ok, status: res.status, data };
    } catch (err) {
      return { ok: false, status: 0, data: { detail: "Cannot reach the server. Is the app still running?" } };
    }
  }

  /** POST a JSON body. */
  function postJson(url, body) {
    return api(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
  }

  /** Small toast message at the bottom of the screen. */
  let toastTimer = null;
  function toast(message) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = message;
    el.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-visible"), 3200);
  }

  /** Coloured notice box (success | error | info) inside a container element. */
  function notice(container, kind, html) {
    if (!container) return;
    if (!html) { container.hidden = true; container.innerHTML = ""; return; }
    const iconName = kind === "success" ? "check" : kind === "error" ? "alert" : "clock";
    container.innerHTML = `<div class="notice notice--${kind}">${icon(iconName)}<div>${html}</div></div>`;
    container.hidden = false;
  }

  /**
   * Load a PDF with fetch() and show it in an <iframe> through a local blob: URL.
   * - Works for the approver URL without putting the token into another page address.
   * - If the endpoint is missing or refuses (e.g. before the PDF endpoints are merged),
   *   a friendly fallback message is shown instead of a raw JSON error.
   * Returns the blob URL (or null).
   */
  async function loadPdfPreview(url, frame, fallback, fallbackText, openLink) {
    try {
      const res = await fetch(url, { credentials: "same-origin", cache: "no-store" });
      const type = res.headers.get("content-type") || "";
      if (!res.ok || !type.includes("application/pdf")) {
        let reason = `Preview not available (HTTP ${res.status}).`;
        if (res.status === 404) reason = "Preview not available yet — the PDF endpoint was not found or the file is missing.";
        fallbackText.textContent = reason;
        return null;
      }
      const blobUrl = URL.createObjectURL(await res.blob());
      frame.src = blobUrl;
      frame.hidden = false;
      fallback.hidden = true;
      if (openLink) { openLink.href = blobUrl; openLink.hidden = false; }
      return blobUrl;
    } catch (err) {
      fallbackText.textContent = "Preview could not be loaded.";
      return null;
    }
  }

  window.UI = { esc, fmtUtc, icon, formatDetail, api, postJson, toast, notice, loadPdfPreview, pad };
})();
