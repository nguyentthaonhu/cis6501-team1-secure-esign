/* ==========================================================================
   Approver Confirmation Page (/approve?token=...)
   Step 1 → POST /api/approve/request-code   { token }
   Step 2 → POST /api/approve/confirm        { token, code, typed_name }
   Preview → GET /api/approve/pdf?token=...  (Work Package 5)

   Security notes
   - The token is read from the address bar and kept only in memory. It is never
     written into the page, stored in localStorage, or logged to the console.
   - The 6-digit code is only ever typed by the approver and sent once to the API.
   - Every check (expiry, attempts, sequence) is done by the server; this script
     only reflects the server's answer.
   ========================================================================== */
(function () {
  "use strict";

  const { esc, fmtUtc, icon, formatDetail, postJson, loadPdfPreview, pad } = window.UI;
  const $ = (id) => document.getElementById(id);

  const view = $("approval-view");
  if (!view) return;

  const token = new URLSearchParams(window.location.search).get("token") || "";
  const MAX_ATTEMPTS = parseInt(view.dataset.maxAttempts, 10) || 5;
  let attemptsRemaining = parseInt(view.dataset.attemptsRemaining, 10);
  if (Number.isNaN(attemptsRemaining)) attemptsRemaining = MAX_ATTEMPTS;

  // Server messages that mean "fix the code and try again" (the link itself is still usable).
  const CODE_LEVEL_ERRORS = ["Invalid verification code", "Verification code has expired", "No verification code has been requested"];

  let codeExpiresAt = null;
  let timerId = null;

  /* ------------------------------------------------------------------
     Result / error states
     ------------------------------------------------------------------ */
  const RESULT = {
    success: { cls: "is-success", icon: "check", title: "Approval confirmed" },
    locked: {
      cls: "is-error", icon: "lock", title: "This link is locked",
      text: `Too many incorrect codes were entered (limit ${MAX_ATTEMPTS}). Please contact the workflow coordinator for a new link.`
    },
    link: {
      cls: "is-error", icon: "alert", title: "This link can no longer be used",
      text: "The link may have expired, been replaced by a newer one, or already been used. Please contact the workflow coordinator."
    }
  };

  function showResult(kind, text, receipt) {
    const r = RESULT[kind];
    clearInterval(timerId);
    view.hidden = true;
    const box = $("result-view");
    box.className = `card message-card ${r.cls}`;
    $("result-icon").innerHTML = icon(r.icon);
    $("result-title").textContent = r.title;
    $("result-text").textContent = text || r.text;
    if (receipt) {
      $("receipt").innerHTML = Object.entries(receipt)
        .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
      $("receipt").hidden = false;
    }
    box.hidden = false;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ------------------------------------------------------------------
     Helpers
     ------------------------------------------------------------------ */
  function showError(message) {
    $("form-error").innerHTML = `${icon("alert")}<span>${esc(message)}</span>`;
    $("form-error").hidden = false;
  }
  function hideError() { $("form-error").hidden = true; }

  function renderAttempts() {
    $("attempts-text").textContent = attemptsRemaining < MAX_ATTEMPTS
      ? `${attemptsRemaining} of ${MAX_ATTEMPTS} code attempts remaining.`
      : `The link locks after ${MAX_ATTEMPTS} incorrect codes.`;
  }

  function updateConfirm() {
    const ready = codeExpiresAt !== null &&
      /^\d{6}$/.test($("code-input").value) &&
      $("name-input").value.trim().length > 0;
    $("confirm-btn").disabled = !ready;
  }

  function tick() {
    const left = Math.max(0, codeExpiresAt - Date.now());
    $("timer").textContent = `${Math.floor(left / 60000)}:${pad(Math.floor((left % 60000) / 1000))}`;
    if (left === 0) {
      clearInterval(timerId);
      codeExpiresAt = null;
      showError("This code has expired. Select “Send a new code” to continue.");
      updateConfirm();
    }
  }

  /** Decide what to do with a failed API answer. Returns true when handled as a full-page state. */
  function handleLinkFailure(res) {
    const detail = formatDetail(res.data);
    if (res.status === 429) { showResult("locked"); return true; }
    if (res.status === 404) { showResult("link", "This link is not recognised. Please open the complete link from your email."); return true; }
    if (res.status === 400 && !CODE_LEVEL_ERRORS.some((m) => detail.includes(m))) {
      showResult("link", `${RESULT.link.text} (${detail})`);
      return true;
    }
    return false;
  }

  /* ------------------------------------------------------------------
     Step 1: request a 6-digit code
     ------------------------------------------------------------------ */
  async function sendCode(isResend) {
    hideError();
    const btn = isResend ? $("resend") : $("send-code");
    btn.disabled = true;
    const res = await postJson("/api/approve/request-code", { token });
    btn.disabled = false;

    if (!res.ok) {
      if (!handleLinkFailure(res)) showError(formatDetail(res.data, "The code could not be sent. Please try again."));
      return;
    }

    codeExpiresAt = Date.parse(res.data.code_expires_at);
    $("send-code").hidden = true;
    $("code-status").hidden = false;
    $("code-msg").textContent = isResend
      ? "A new code was sent. Earlier codes no longer work."
      : "Code sent — check your email.";

    $("step-1").classList.add("is-done");
    $("step-2").classList.remove("is-disabled");
    $("code-input").disabled = false;
    $("name-input").disabled = false;
    $("code-input").value = "";
    $("code-input").focus();

    clearInterval(timerId);
    tick();
    timerId = setInterval(tick, 1000);
    updateConfirm();
  }

  $("send-code").addEventListener("click", () => sendCode(false));
  $("resend").addEventListener("click", () => sendCode(true));

  /* ------------------------------------------------------------------
     Step 2: code + typed name → Confirm approval
     ------------------------------------------------------------------ */
  $("code-input").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 6);
    hideError();
    updateConfirm();
  });
  $("name-input").addEventListener("input", () => { hideError(); updateConfirm(); });

  $("approval-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if ($("confirm-btn").disabled) return;

    const typedName = $("name-input").value.trim();
    $("confirm-btn").disabled = true;
    const res = await postJson("/api/approve/confirm", {
      token,
      code: $("code-input").value,
      typed_name: typedName
    });

    if (res.ok) {
      const d = res.data;
      const finished = d.workflow_status === "completed";
      showResult(
        "success",
        finished
          ? "Thank you. Yours was the final approval, so the workflow is now complete and the coordinator can download the certified PDF."
          : "Thank you. Your approval has been recorded and this link can no longer be used. The next approver is emailed once everyone at your stage has confirmed.",
        {
          "Workflow": d.workflow_reference,
          "Typed name": d.typed_name,
          "Confirmed at": fmtUtc(d.confirmed_at),
          "Workflow status": finished ? "Completed" : "In progress",
          "Method": "Magic Link + six-digit email code + typed name"
        }
      );
      return;
    }

    if (handleLinkFailure(res)) return;

    const detail = formatDetail(res.data, "Approval could not be confirmed.");
    if (detail.includes("Invalid verification code")) {
      attemptsRemaining = Math.max(attemptsRemaining - 1, 0);
      renderAttempts();
      if (attemptsRemaining === 0) { showResult("locked"); return; }
      showError("Incorrect code. Check the most recent email and try again.");
      $("code-input").select();
    } else if (detail.includes("Verification code has expired") || detail.includes("No verification code")) {
      clearInterval(timerId);
      codeExpiresAt = null;
      showError("This code has expired. Select “Send a new code” to continue.");
    } else {
      showError(detail);
    }
    updateConfirm();
  });

  /* ------------------------------------------------------------------
     Init
     ------------------------------------------------------------------ */
  renderAttempts();
  loadPdfPreview(
    `/api/approve/pdf?token=${encodeURIComponent(token)}`,
    $("pdf-frame"), $("pdf-fallback"), $("pdf-fallback-text"), $("open-pdf")
  );
})();
