# Secure Sequential E-Approval Demonstrator

CIS6501 Capstone, Trimester 3 2026, Team 1.

An AI-assisted feasibility study of a privacy-preserving sequential e-approval workflow. Approvers confirm by typing their name after opening a single-use Magic Link and entering a separate six-digit code sent by email. No handwritten-signature image is collected or stored. When all approvers have confirmed, an Approval Certificate page is appended to the PDF.

This is a feasibility demonstrator, not a production or legally certified e-signature platform.

## Current status

| Feature | Status |
|---|---|
| `GET /health` endpoint | Working |
| Database tables `workflows`, `approvers`, and `auth_tokens` (Alembic migrations) | Working |
| Coordinator workflow creation, sequential/parallel approver ordering, and activation (`/api/workflows*`) | Working |
| Magic Links, six-digit email codes (Mailpit), typed-name approval confirmation, lockout, and log redaction | Working |
| Approval Certificate PDF generation (ReportLab + PyMuPDF) and PDF preview/download routes | Working |
| Browser UI: Coordinator Dashboard (`/`), Workflow Status (`/workflows/{workflow_id}`), and Approver Confirmation (`/approve`) | Working |
| Local helper scripts (`scripts/start.sh`, `scripts/test.sh`, `scripts/reset.sh`) and automated test suite (58/58 `pytest` passing) | Working |
| Full 6-persona browser UAT evidence (`docs/TEST_EVIDENCE.md`) | Done |
| Release OVA `CIS6501_Team1_EApproval.ova` exported from `main` (`7f8b445`) and tested on a different machine (Cycle 5 / WP7) | Done |

## Environment

Ubuntu Desktop 24.04 LTS in VirtualBox 7.2, Python 3.12, FastAPI, PostgreSQL 16 with SQLAlchemy and Alembic, PyMuPDF and ReportLab, Mailpit, pytest. Exact library versions are in `requirements.txt`.

## First-time setup

```bash
cd ~/projects/secure-esign
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Databases (main and test)
sudo -u postgres psql -c "CREATE USER esign_user WITH PASSWORD 'esign_dev_pw';"
sudo -u postgres psql -c "CREATE DATABASE esign_db OWNER esign_user;"
sudo -u postgres psql -c "CREATE DATABASE esign_test_db OWNER esign_user;"

# Secret settings (never commit .env)
printf "APP_SECRET=%s\nDATABASE_URL=postgresql+psycopg://esign_user:esign_dev_pw@localhost:5432/esign_db\nTEST_DATABASE_URL=postgresql+psycopg://esign_user:esign_dev_pw@localhost:5432/esign_test_db\n" "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > .env

# Create the tables
alembic upgrade head
```

## Run the application

You can start the application either with the helper script (recommended) or with manual commands.

### Option 1: Using `scripts/start.sh` (recommended)

```bash
./scripts/start.sh
```

`scripts/start.sh` activates `.venv`, runs database migrations (`alembic upgrade head`), starts Mailpit in the background if it is not already running (and stops it on exit), and launches Uvicorn with `--reload`.

Any extra arguments are forwarded directly to `uvicorn`:

```bash
# Example: run on a different port or bind to all interfaces
./scripts/start.sh --port 8001
./scripts/start.sh --host 0.0.0.0 --port 8000
```

### Option 2: Manual commands

If you want to start only the FastAPI web app manually:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

*(Note: When running manually, ensure `alembic upgrade head` has been applied and run `mailpit` in a separate terminal so Magic Link and 6-digit verification emails can be delivered.)*

### Local URLs

- **Web App (Coordinator Dashboard):** http://localhost:8000/
- **API Docs (Swagger):** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health (expected `{"status":"ok"}`)
- **Mailpit Web Inbox:** http://localhost:8025 (SMTP on `localhost:1025`)

## Run the tests

You can run the test suite either with the helper script or with manual commands.

### Option 1: Using `scripts/test.sh` (recommended)

```bash
./scripts/test.sh
```

`scripts/test.sh` activates `.venv` and runs `pytest -v`. Any extra arguments are forwarded directly to `pytest`:

```bash
# Examples: run a single test file, filter by keyword, or stop on first failure
./scripts/test.sh tests/test_security.py
./scripts/test.sh -k "lockout"
./scripts/test.sh -x
```

### Option 2: Manual commands

```bash
source .venv/bin/activate
pytest -v
```

Tests use the separate `esign_test_db` database (`TEST_DATABASE_URL`) and never change `esign_db`.

## Reset local database and storage

To wipe local development data and return to a clean state before a fresh demo:

```bash
./scripts/reset.sh
```

By default, `scripts/reset.sh` prompts for confirmation (`[y/N]`) and then:
1. Drops and recreates the `public` schema in `esign_db` (`DATABASE_URL`), deleting all workflows, approvers, and tokens.
2. Re-applies all Alembic migrations (`alembic upgrade head`).
3. Deletes locally uploaded and generated PDFs under `storage/` (`storage/uploads/`, `storage/finalized/`, `storage/generated/`).

*(Note: `esign_test_db` is never modified by `scripts/reset.sh`.)*

### Optional parameters for `scripts/reset.sh`

| Flag | Description |
|---|---|
| `--recreate-db` | Drop and recreate the entire `esign_db` PostgreSQL database via `sudo -u postgres` instead of only resetting the `public` schema (prompts for `sudo` if needed). |
| `-y`, `--yes` | Skip the interactive `[y/N]` confirmation prompt. |
| `-h`, `--help` | Show script usage and available options. |

```bash
# Examples
./scripts/reset.sh -y
./scripts/reset.sh --recreate-db
./scripts/reset.sh --recreate-db -y
```

## After pulling new code

```bash
git pull
pip install -r requirements.txt
alembic upgrade head
pytest -v
```

## Git workflow (branches and Pull Requests)

To keep working code safe and avoid overwriting each other's changes, all development follows a branch + Pull Request (PR) workflow:

1. **`main` is the clean, always-working branch**
   - Do not commit or push directly to `main`.
2. **Work on your own branch**
   - Before starting any task, pull the latest `main` (`git checkout main && git pull`), then create or switch to your branch using the format `<your_name>/cycle-<n>` (for example, `sarik/cycle-3`).
   - Make small, logical commits on your branch and push your branch to GitHub.
3. **Open a Pull Request (PR) into `main`**
   - When your task is complete and tests pass (`pytest -v`), open a PR on GitHub targeting `main`.
   - Include a brief summary of what changed and confirm that `pytest -v` passes.
4. **Quick review and merge**
   - At least one other teammate reviews the PR, approves it, and merges it into `main`.
   - Once merged, everyone pulls the latest `main` so all branches stay in sync.

## Project structure

| Folder | Contents |
|---|---|
| `app/` | Application code: `main.py`, `routes/`, `services/`, `db/`, `templates/`, `static/` |
| `alembic/` | Database migrations |
| `tests/` | pytest tests |
| `sample_data/` | Fictional demonstration data only |
| `scripts/` | Start, test and reset scripts |
| `docs/` | Architecture, feature specifications, test evidence, and SHAPR records (detailed below) |

### Documentation (`docs/`)

| File | Location | Purpose |
|---|---|---|
| `ARCHITECTURE.md` | `docs/ARCHITECTURE.md` | Technical Developer Guide covering the local system architecture, request flow, prescribed stack mental model, and implementation patterns. |
| `Technical Developer Guide — Secure Sequential E-Approval Demonstrator.pdf` | `docs/Technical Developer Guide — Secure Sequential E-Approval Demonstrator.pdf` | Formatted PDF version of the Technical Developer Guide (`docs/ARCHITECTURE.md`) for offline reading and sharing. |
| `TEST_EVIDENCE.md` | `docs/TEST_EVIDENCE.md` | Evidence log for automated test runs and manual UAT verification (completed in Cycle 5 / WP7). |
| `CURRENT_STATE.md` | `docs/shapr/CURRENT_STATE.md` | One-page SHAPR source of truth tracking the active cycle, working features, known defects/blockers, and next bounded task. |
| `FUNCTION_CONTRACTS.md` | `docs/shapr/FUNCTION_CONTRACTS.md` | Authoritative reference for agreed database schemas, HTTP route contracts, core service function signatures, and non-negotiable invariants. |
| `DECISION_LOG.md` | `docs/shapr/DECISION_LOG.md` | Chronological record of material technical and scope decisions, alternatives considered, and rationale. |
| `QUICK_CAPTURE.md` | `docs/shapr/QUICK_CAPTURE.md` | Brief log of bugs, edge cases, environment quirks, and AI mistakes caught during development along with their resolutions. |
| `TEAM_ALLOCATION.md` | `docs/shapr/TEAM_ALLOCATION.md` | Work package accountability table listing Cycle, Lead, Reviewer/Support, Status, and commit/test/doc evidence. |
| `CYCLE_REVIEWS.md` | `docs/shapr/CYCLE_REVIEWS.md` | End-of-cycle milestone summaries recording objectives, completed work, exact `pytest` output, lessons learned, and handoff notes. |
| `AI_WORKING_PROMPT.md` | `docs/shapr/AI_WORKING_PROMPT.md` | Read-only reference prompt template defining the team's AI collaboration workflow and task checklist. |
| `01_workflows_and_db.md` | `docs/specs/01_workflows_and_db.md` | Modular feature specification for workflow management and database models (referenced on demand). |
| `02_magic_links_and_auth.md` | `docs/specs/02_magic_links_and_auth.md` | Modular feature specification for Magic Links, 6-digit verification codes, and approval authentication (referenced on demand). |
| `03_pdf_certificate.md` | `docs/specs/03_pdf_certificate.md` | Modular feature specification for Approval Certificate PDF generation and document handling (referenced on demand). |
| `04_ui_and_testing.md` | `docs/specs/04_ui_and_testing.md` | Modular feature specification for the browser UI and testing requirements (referenced on demand). |

## Data and privacy rules

- Fictional demonstration data only. No real HDR documents or personal data.
- Raw Magic Link tokens and verification codes are never stored or logged.
- `.env` holds secrets and is excluded from Git.
