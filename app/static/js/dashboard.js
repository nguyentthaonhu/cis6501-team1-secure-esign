/* ==========================================================================
   Coordinator Dashboard (/)
   - Lists workflows        → GET  /api/workflows
   - Creates a draft        → POST /api/workflows  (multipart: file + approvers JSON)
   - Activates a draft      → POST /api/workflows/{id}/activate
   ========================================================================== */
(function () {
  "use strict";

  const { esc, fmtUtc, icon, formatDetail, api, toast, notice } = window.UI;
  const $ = (id) => document.getElementById(id);

  const MAILPIT_URL = document.body.dataset.mailpitUrl || "http://localhost:8025";
  const REFRESH_MS = 10000;
  const STATUS_LABEL = { draft: "Draft", active: "Active", completed: "Completed", cancelled: "Cancelled" };
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  // Standard 6-persona demo scenario (fictional data from docs/specs/04_ui_and_testing.md)
  const DEMO_APPROVERS = [
    { order: 1, name: "Alex Student",       role: "Applicant",                 email: "an_applicant@g2mail.com" },
    { order: 2, name: "Dr Michael Chan",    role: "Principal supervisor",      email: "m.chan@uni2sq.edu.au" },
    { order: 2, name: "Dr David Farmer",    role: "Associate supervisor",      email: "d.farmer@uni2sq.edu.au" },
    { order: 3, name: "Prof Park Kim",      role: "HDR coordinator",           email: "p.kim@uni2sq.edu.au" },
    { order: 4, name: "Dr Rowan Goodwin",   role: "Head of Macro Area",        email: "r.goodwin@uni2sq.edu.au" },
    { order: 5, name: "Prof Arthur Hadley", role: "Associate Head (Research)", email: "a.hadley@uni2sq.edu.au" }
  ];

  const pageNotice = $("page-notice");
  const createCard = $("create-card");
  const rowsBody = $("approver-rows");
  const rowTemplate = $("approver-row-template");
  let firstLoad = true;
  let busy = false;

  /* ------------------------------------------------------------------
     Create form: dynamic approver rows
     ------------------------------------------------------------------ */
  function rows() { return Array.from(rowsBody.querySelectorAll("tr")); }

  function nextOrder() {
    const orders = rows().map((r) => parseInt(r.querySelector(".in-order").value, 10)).filter((n) => n > 0);
    return orders.length ? Math.max(...orders) + 1 : 1;
  }

  function addRow(data = {}) {
    const fragment = rowTemplate.content.cloneNode(true);
    const tr = fragment.querySelector("tr");
    tr.querySelector(".in-order").value = data.order ?? nextOrder();
    tr.querySelector(".in-name").value = data.name ?? "";
    tr.querySelector(".in-role").value = data.role ?? "";
    tr.querySelector(".in-email").value = data.email ?? "";
    rowsBody.appendChild(fragment);
    refreshRows();
    return tr;
  }

  function refreshRows() {
    const all = rows();
    const counts = {};
    all.forEach((r) => {
      const n = parseInt(r.querySelector(".in-order").value, 10);
      if (n > 0) counts[n] = (counts[n] || 0) + 1;
    });
    all.forEach((r) => {
      const n = parseInt(r.querySelector(".in-order").value, 10);
      r.classList.toggle("is-parallel", counts[n] > 1);
      r.querySelector(".remove-row").disabled = all.length === 1;
    });

    const stages = Object.keys(counts).length;
    const parallel = Object.entries(counts).filter(([, c]) => c > 1).map(([o, c]) => `order ${o} has ${c} parallel approvers`);
    $("order-summary").textContent = all.length
      ? `${all.length} approver${all.length === 1 ? "" : "s"} in ${stages} stage${stages === 1 ? "" : "s"}` +
        (parallel.length ? ` · ${parallel.join(", ")}` : "")
      : "";
  }

  rowsBody.addEventListener("input", (e) => {
    e.target.removeAttribute("aria-invalid");
    $("create-error").hidden = true;
    if (e.target.classList.contains("in-order")) refreshRows();
  });

  rowsBody.addEventListener("click", (e) => {
    const btn = e.target.closest(".remove-row");
    if (!btn || rows().length === 1) return;
    btn.closest("tr").remove();
    refreshRows();
  });

  $("pdf-input").addEventListener("change", () => { $("create-error").hidden = true; });

  $("add-row").addEventListener("click", () => addRow().querySelector(".in-name").focus());

  $("load-demo").addEventListener("click", () => {
    rowsBody.innerHTML = "";
    $("create-error").hidden = true;
    DEMO_APPROVERS.forEach((a) => addRow(a));
    toast("Loaded the 6-person demo scenario. Choose a PDF, then Create draft.");
  });

  function openCreate(open) {
    createCard.hidden = !open;
    $("toggle-create").setAttribute("aria-expanded", String(open));
    if (open && rows().length === 0) addRow({ order: 1 });
    if (open) createCard.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  $("toggle-create").addEventListener("click", () => openCreate(createCard.hidden));
  $("cancel-create").addEventListener("click", () => openCreate(false));

  function showFormError(message) {
    $("create-error").innerHTML = `${icon("alert")}<span>${esc(message)}</span>`;
    $("create-error").hidden = false;
  }

  /** Read and validate every row. Returns { approvers } or { error }. */
  function collectApprovers() {
    const approvers = [];
    const seen = new Set();
    for (const [i, r] of rows().entries()) {
      const orderEl = r.querySelector(".in-order");
      const nameEl = r.querySelector(".in-name");
      const roleEl = r.querySelector(".in-role");
      const emailEl = r.querySelector(".in-email");
      const order = Number(orderEl.value);
      const name = nameEl.value.trim();
      const role = roleEl.value.trim();
      const email = emailEl.value.trim().toLowerCase();
      const rowLabel = `Row ${i + 1}`;

      if (!Number.isInteger(order) || order < 1) { orderEl.setAttribute("aria-invalid", "true"); return { error: `${rowLabel}: order must be a whole number of 1 or more.`, el: orderEl }; }
      if (!name) { nameEl.setAttribute("aria-invalid", "true"); return { error: `${rowLabel}: enter the approver's full name.`, el: nameEl }; }
      if (!role) { roleEl.setAttribute("aria-invalid", "true"); return { error: `${rowLabel}: enter the approver's role.`, el: roleEl }; }
      if (!EMAIL_RE.test(email)) { emailEl.setAttribute("aria-invalid", "true"); return { error: `${rowLabel}: enter a valid email address.`, el: emailEl }; }
      if (seen.has(email)) { emailEl.setAttribute("aria-invalid", "true"); return { error: `${rowLabel}: ${email} is already in this workflow. Each approver needs a different email.`, el: emailEl }; }
      seen.add(email);
      approvers.push({ order_number: order, name, role, email });
    }
    if (approvers.length === 0) return { error: "Add at least one approver." };
    approvers.sort((a, b) => a.order_number - b.order_number);
    return { approvers };
  }

  $("create-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("create-error").hidden = true;

    const fileInput = $("pdf-input");
    const file = fileInput.files[0];
    if (!file) { showFormError("Choose a PDF document to upload."); fileInput.focus(); return; }
    if (!file.name.toLowerCase().endsWith(".pdf")) { showFormError("The document must be a .pdf file."); fileInput.focus(); return; }

    const result = collectApprovers();
    if (result.error) { showFormError(result.error); if (result.el) result.el.focus(); return; }

    const body = new FormData();
    body.append("file", file);
    body.append("approvers", JSON.stringify(result.approvers));

    const submit = $("create-submit");
    submit.disabled = true;
    const res = await api("/api/workflows", { method: "POST", body });
    submit.disabled = false;

    if (!res.ok) { showFormError(formatDetail(res.data, "The workflow could not be created.")); return; }

    const wf = res.data;
    notice(pageNotice, "success",
      `Draft <strong>${esc(wf.reference)}</strong> created with ${wf.approver_count} approver${wf.approver_count === 1 ? "" : "s"}. ` +
      `Check it, then select <strong>Activate</strong> to email the first Magic Link. ` +
      `<a href="/workflows/${wf.id}">Open ${esc(wf.reference)}</a>`);
    e.target.reset();
    rowsBody.innerHTML = "";
    openCreate(false);
    loadList();
  });

  /* ------------------------------------------------------------------
     Workflow list
     ------------------------------------------------------------------ */
  function badge(status) {
    return `<span class="badge badge--${esc(status)}">${esc(STATUS_LABEL[status] || status)}</span>`;
  }

  function renderStats(list) {
    const count = (s) => list.filter((w) => w.status === s).length;
    $("stats").innerHTML = [["Draft", count("draft")], ["Active", count("active")], ["Completed", count("completed")]]
      .map(([label, n]) => `<div class="stat"><strong>${n}</strong><span>${label}</span></div>`).join("");
  }

  function renderRow(w) {
    const pct = w.approver_count ? Math.round((w.approved_count / w.approver_count) * 100) : 0;
    const stages = new Set(w.approvers.map((a) => a.order_number)).size;
    const activate = w.status === "draft"
      ? `<button class="btn btn-sm btn-dark activate-btn" type="button" data-id="${w.id}" data-ref="${esc(w.reference)}">${icon("send")}Activate</button>`
      : "";
    const download = w.status === "completed"
      ? `<a class="btn btn-sm btn-primary" href="/api/workflows/${w.id}/pdf/certified" title="Download certified PDF">${icon("download")}PDF</a>`
      : "";
    return `
      <tr>
        <td><a class="wf-id" href="/workflows/${w.id}">${esc(w.reference)}</a></td>
        <td class="doc-cell">
          <strong title="${esc(w.original_filename)}">${esc(w.original_filename)}</strong>
          <span class="muted small">${w.approver_count} approver${w.approver_count === 1 ? "" : "s"} · ${stages} stage${stages === 1 ? "" : "s"}</span>
        </td>
        <td>${badge(w.status)}</td>
        <td>
          <div class="mini-progress">
            <div class="bar"><span style="width:${pct}%"></span></div>
            ${w.approved_count}/${w.approver_count}
          </div>
        </td>
        <td class="small">${esc(fmtUtc(w.created_at))}</td>
        <td class="actions-cell">
          ${activate}${download}
          <a class="btn btn-sm" href="/workflows/${w.id}">View</a>
        </td>
      </tr>`;
  }

  async function loadList() {
    const res = await api("/api/workflows");
    if (!res.ok) {
      $("list-updated").textContent = formatDetail(res.data, "Could not load workflows.");
      return;
    }
    const list = res.data;
    renderStats(list);
    $("workflow-list").innerHTML = list.length
      ? list.map(renderRow).join("")
      : `<tr><td colspan="6" class="empty">No workflows yet. Select <strong>New workflow</strong> to create the first one.</td></tr>`;
    $("list-updated").textContent = `Updated ${new Date().toLocaleTimeString()} · refreshes every ${REFRESH_MS / 1000} s`;

    if (firstLoad) {
      firstLoad = false;
      if (list.length === 0) openCreate(true);
    }
  }

  $("workflow-list").addEventListener("click", async (e) => {
    const btn = e.target.closest(".activate-btn");
    if (!btn) return;
    const ref = btn.dataset.ref;
    const ok = window.confirm(
      `Activate ${ref}?\n\nThe approval order will be locked and the order 1 approver(s) will be emailed a Magic Link.`
    );
    if (!ok) return;

    busy = true;
    btn.disabled = true;
    const res = await api(`/api/workflows/${btn.dataset.id}/activate`, { method: "POST" });
    busy = false;

    if (!res.ok) {
      btn.disabled = false;
      notice(pageNotice, "error", esc(formatDetail(res.data, `${ref} could not be activated.`)));
      return;
    }
    notice(pageNotice, "success",
      `<strong>${esc(ref)}</strong> is active. The first approver(s) have been emailed a Magic Link — ` +
      `<a href="${esc(MAILPIT_URL)}" target="_blank" rel="noopener">open Mailpit</a> to see it.`);
    loadList();
  });

  // Keep the list current while approvals happen in other tabs.
  setInterval(() => {
    if (!busy && document.visibilityState === "visible") loadList();
  }, REFRESH_MS);

  loadList();
})();
