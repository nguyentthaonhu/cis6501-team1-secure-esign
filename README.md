# Secure Sequential E-Approval Demonstrator

CIS6501 Capstone, Trimester 3 2026, Team 1.

An AI-assisted feasibility study of a privacy-preserving sequential e-approval workflow. Approvers confirm by typing their name after opening a single-use Magic Link and entering a separate six-digit code sent by email. No handwritten-signature image is collected or stored. When all approvers have confirmed, an Approval Certificate page is appended to the PDF.

This is a feasibility demonstrator, not a production or legally certified e-signature platform.

## Current status

| Feature | Status |
|---|---|
| `GET /health` endpoint | Working |
| Database tables `workflows` and `approvers` (Alembic migration) | Working |
| Coordinator creates a workflow and adds approvers | Next |
| Magic Links, six-digit codes, typed-name approval | Planned |
| Approval Certificate PDF | Planned |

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

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open http://localhost:8000/health (expected `{"status":"ok"}`) and http://localhost:8000/docs for the API documentation.

## Run the tests

```bash
source .venv/bin/activate
pytest -v
```

Tests use the separate `esign_test_db` database and never change `esign_db`.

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
| `docs/` | Architecture, test evidence and SHAPR records |

## Data and privacy rules

- Fictional demonstration data only. No real HDR documents or personal data.
- Raw Magic Link tokens and verification codes are never stored or logged.
- `.env` holds secrets and is excluded from Git.
