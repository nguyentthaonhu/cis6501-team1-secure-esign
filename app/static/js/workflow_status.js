/* ==========================================================================
   Coordinator Status Page (/workflows/{id})
   - Live progress          → GET  /api/workflows/{id}  (polled every 5 s while active)
   - Activate a draft       → POST /api/workflows/{id}/activate
   - Original PDF preview   → GET  /api/workflows/{id}/pdf            (Work Package 5)
   - Certified PDF download → GET  /api/workflows/{id}/pdf/certified  (Work Package 5)
   ========================================================================== */
(function () {
  "use strict";

  const { esc, fmtUtc, icon, formatDetail, api, notice, loadPdfPreview } = window.UI;
  const $ = (id) => document.getElementById(id);

  const root = $("status-page");
  const workflowId = root.dataset.workflowId;
  const MAILPIT_URL = document.body.dataset.mailpitUrl || "http://localhost:8025";
  const POLL_MS = 5000;
  const pageNotice = $("page-notice");

  const STATUS_LABEL = { draft: "Draft", active: "Active", completed: "Completed", cancelled: "Cancelled" };
  const STAGE_LABEL = { complete: "Complete", current: "In progress", waiting: "Waiting", draft: "Not started" };
  const APPROVER_LABEL = { approved: "Approved", pending: "Awaiting", waiting: "Waiting" };

  let pollTimer = null;

  /** Group the flat approver list into stages by order_number (parallel approvers share a number). */
  function buildStages(wf) {
    const map = new Map();
    wf.approvers.forEach((a) => {
      if (!map.has(a.order_number)) map.set(a.order_number, []);
      map.get(a.order_number).push(a);
    });
    return Array.from(map.entries())
      .sort(([a], [b]) => a - b)
      .map(([order, approvers]) => {
        const approved = approvers.filter((a) => a.status === "approved").length;
        let state = "waiting";
        if (wf.status === "draft") state = "draft";
        else if (approved === approvers.length) state = "complete";
        else if (approvers.some((a) => a.status === "pending")) state = "current";
        return { order, approvers, approved, state };
      });
  }

  function approverDetail(a, wf) {
    if (a.status === "approved") {
      return `Confirmed ${esc(fmtUtc(a.confirmed_at))} · typed name <span class="typed">${esc(a.typed_name)}</span>`;
    }
    if (a.status === "pending") return "Magic Link sent · waiting for code and typed-name confirmation";
    if (wf.status === "draft") return "Not emailed yet (workflow is still a draft)";
    return "Not reached yet · no link sent";
  }

  function renderStages(wf, stages) {
    $("stages").innerHTML = stages.map((s) => `
      <article class="stage is-${s.state}">
        <div class="stage__head">
          <strong>Order ${s.order}${s.approvers.length > 1 ? ` · parallel (${s.approvers.length} approvers)` : ""}</strong>
          <span class="muted small">${s.approved}/${s.approvers.length} confirmed</span>
          <span class="badge badge--${s.state}">${STAGE_LABEL[s.state]}</span>
        </div>
        ${s.approvers.map((a) => `
          <div class="approver-row">
            <div>
              <p><strong>${esc(a.name)}</strong> · ${esc(a.role)}</p>
              <p class="muted small">${esc(a.email)}</p>
              <p class="muted small">${approverDetail(a, wf)}</p>
            </div>
            <span class="badge badge--${esc(a.status)}">${APPROVER_LABEL[a.status] || esc(a.status)}</span>
          </div>`).join("")}
      </article>`).join("");

    $("stepper").innerHTML = stages.map((s) => `
      <li class="is-${s.state}">
        <span class="dot">${s.state === "complete" ? icon("check") : s.order}</span>
        Order ${s.order}${s.approvers.length > 1 ? ` (${s.approvers.length})` : ""}
      </li>`).join("");
  }

  function renderHeader(wf, stages) {
    const statusEl = $("wf-status");
    statusEl.className = `badge badge--${wf.status}`;
    statusEl.textContent = STATUS_LABEL[wf.status] || wf.status;

    $("wf-completed").hidden = !wf.completed_at;
    $("wf-completed-at").textContent = fmtUtc(wf.completed_at);
    $("wf-locked").hidden = wf.status === "draft";
    $("activate-btn").hidden = wf.status !== "draft";

    const download = $("download-btn");
    if (wf.status === "completed") {
      download.removeAttribute("aria-disabled");
      download.removeAttribute("tabindex");
    } else {
      download.setAttribute("aria-disabled", "true");
      download.setAttribute("tabindex", "-1");
    }

    const pct = wf.approver_count ? Math.round((wf.approved_count / wf.approver_count) * 100) : 0;
    $("progress-fill").style.width = `${pct}%`;
    $("progress-bar").setAttribute("aria-valuenow", String(pct));
    $("progress-text").textContent = `${wf.approved_count} of ${wf.approver_count} approvers confirmed`;

    const current = stages.find((s) => s.state === "current");
    let desc = "";
    if (wf.status === "draft") {
      desc = "Draft: no emails have been sent. Activate the workflow to lock the order and email the order 1 approver(s).";
    } else if (wf.status === "completed") {
      desc = "Every approver has confirmed. The certified PDF (original pages + Approval Certificate) is ready to download.";
    } else if (current) {
      const waitingOn = current.approvers.filter((a) => a.status === "pending").map((a) => a.name);
      desc = `Order ${current.order} of ${stages.length} is in progress — waiting on ${waitingOn.join(" and ")}. ` +
             "The next order is emailed only after every approver in this order confirms.";
    } else {
      desc = `Workflow is ${STATUS_LABEL[wf.status] || wf.status}.`;
    }
    $("progress-desc").textContent = desc;
    $("last-updated").textContent = `Updated ${new Date().toLocaleTimeString()}` +
      (wf.status === "active" ? ` · refreshes every ${POLL_MS / 1000} s` : "");
  }

  async function load() {
    const res = await api(`/api/workflows/${workflowId}`);
    if (!res.ok) {
      notice(pageNotice, "error", esc(formatDetail(res.data, "Could not load this workflow.")));
      return;
    }
    const wf = res.data;
    const stages = buildStages(wf);
    renderHeader(wf, stages);
    renderStages(wf, stages);

    clearTimeout(pollTimer);
    if (wf.status === "active") pollTimer = setTimeout(load, POLL_MS);
  }

  $("refresh-btn").addEventListener("click", load);

  $("activate-btn").addEventListener("click", async () => {
    const ok = window.confirm(
      "Activate this workflow?\n\nThe approval order will be locked and the order 1 approver(s) will be emailed a Magic Link."
    );
    if (!ok) return;
    const btn = $("activate-btn");
    btn.disabled = true;
    const res = await api(`/api/workflows/${workflowId}/activate`, { method: "POST" });
    btn.disabled = false;
    if (!res.ok) {
      notice(pageNotice, "error", esc(formatDetail(res.data, "The workflow could not be activated.")));
      return;
    }
    notice(pageNotice, "success",
      `Workflow activated. The order 1 approver(s) have been emailed a Magic Link — ` +
      `<a href="${esc(MAILPIT_URL)}" target="_blank" rel="noopener">open Mailpit</a>.`);
    load();
  });

  // Keep the page live when the tab becomes visible again.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") load();
  });

  load();
  loadPdfPreview(`/api/workflows/${workflowId}/pdf`, $("pdf-frame"), $("pdf-fallback"), $("pdf-fallback-text"));
})();
