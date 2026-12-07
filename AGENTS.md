# AGENTS.md — Secure Sequential E-Approval Demonstrator

## Context & Stack
Local feasibility prototype (CIS6501, Team 1). Not a production or legally certified e-signature system.
- **Stack only:** Python 3.12 (`.venv`), FastAPI, Uvicorn, PostgreSQL 16 (SQLAlchemy 2 + Alembic), Jinja2, HTML/CSS/Vanilla JS, PyMuPDF/ReportLab, Mailpit (`localhost:1025`), `pytest`.
- **Commands:** `source .venv/bin/activate` | `alembic upgrade head` | `uvicorn app.main:app --reload` | `pytest -v`

## Non-Negotiable Rules
- Work on **one bounded task at a time**.
- **Privacy & Security:** Never collect/store signature images. Never store or log raw Magic Link tokens or 6-digit codes. Use fictional data only.
- **Contracts:** Preserve existing table/column/route names (e.g., `approvers.order_number`, `workflows.reference`). Propose contract changes *before* editing.
- **Specs:** Do NOT read files in `docs/specs/` unless explicitly told to for the current task.
- **Git & PRs:** Follow the branch + PR workflow in `README.md` (`<your_name>/cycle-<n>`). Never commit, push, or offer to merge directly into `main`—instead, notify the user when the branch is ready to open a Pull Request.

## Workflow Loop
1. **Start:** Read `docs/shapr/CURRENT_STATE.md` and `docs/shapr/FUNCTION_CONTRACTS.md`. Restate the task, affected files, and acceptance criteria.
2. **Build:** Implement the bounded change and add/update `pytest` tests (using `TEST_DATABASE_URL`).
3. **Close:** Run `pytest -v`. Report exact commands and pass/fail results, list changed files/risks, and draft the required SHAPR updates below.

## SHAPR Documentation Rules (`docs/shapr/`)
- **`CURRENT_STATE.md`** — *Read at start; update at the end of every task.* Keep it as a 1-page source of truth: active cycle, working features, known defects, and the next bounded task.
- **`FUNCTION_CONTRACTS.md`** — *Read at start; update only when routes, DB columns, or function signatures change.* Always get user approval before altering an existing contract.
- **`DECISION_LOG.md`** — *Append only when making a material technical or scope choice.* Log: Date, Decision, Alternatives considered, and Rationale.
- **`QUICK_CAPTURE.md`** — *Append whenever a bug, edge case, or AI mistake is caught during coding.* Keep entries brief (1–2 lines).
- **`TEAM_ALLOCATION.md`** — *Update only when a work package changes status or closes.* Record Lead, Reviewer, Status, and commit/test evidence.
- **`CYCLE_REVIEWS.md`** — *Append only at the end of a milestone/cycle.* Record: Cycle objective, completed work, exact `pytest` output, lessons learned, and handoff.
- **`AI_WORKING_PROMPT.md`** — *Read-only reference template.* Do not overwrite.