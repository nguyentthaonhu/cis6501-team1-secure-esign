# Technical Developer Guide: Secure Sequential E-Approval Demonstrator

This guide explains how the prescribed Python stack works, how the existing codebase is wired together, and the exact patterns to follow when building the remaining features.

---

## 1. System Architecture & Request Flow

Everything runs locally inside the Ubuntu 24.04 VirtualBox VM on a single host (`localhost`). There is no separate frontend build step or external cloud service.

```text
[ Browser (Coordinator / Approver) ]
        │  HTTP (HTML Forms / Fetch / PDF Download)
        ▼
[ Uvicorn (ASGI Server :8000) ]
        │
        ▼
[ FastAPI (app/main.py -> app/routes/) ]
   ├── Renders HTML via Jinja2 (app/templates/)
   ├── Validates JSON/Form inputs via Pydantic
   └── Calls Business Logic (app/services/)
          ├── workflow_service.py  ──► [ PostgreSQL 16 (:5432) via SQLAlchemy 2 ]
          ├── auth_service.py      ──► [ secrets / SHA-256 / HMAC-SHA256 ]
          ├── email_service.py     ──► [ Mailpit SMTP (:1025) | Web UI (:8025) ]
          └── pdf_service.py       ──► [ PyMuPDF / ReportLab -> local filesystem ]

```

---

## 2. Stack Mental Model

If you are coming from another backend ecosystem (e.g., Node/Express, Laravel, .NET), here is how each tool in this stack maps:

| Component | Role in This Project | Key Concept to Know |
| --- | --- | --- |
| **Uvicorn** | ASGI web server

 | Runs the FastAPI app (`uvicorn app.main:app --reload`).

 |
| **FastAPI** | Web framework & router

 | Uses Python type hints for request validation, dependency injection (`Depends`), and auto-generated Swagger docs at `/docs`.

 |
| **Pydantic** | Schema/DTO validation

 | Defines request/response shapes (like TypeScript interfaces + runtime validation). |
| **SQLAlchemy 2** | ORM

 | Maps Python classes (`Workflow`, `Approver`) to PostgreSQL tables. Uses `Session` for transactions.

 |
| **Alembic** | Database migrations

 | Tracks schema changes in `alembic/versions/`. Reads `Base.metadata` to auto-generate SQL migrations.

 |
| **Jinja2** | Server-side HTML templating

 | Renders `.html` files from `app/templates/` with variables passed from FastAPI routes (similar to Blade, Twig, or EJS). |
| **Mailpit** | Local SMTP catch-all

 | Listens on `localhost:1025` for outgoing emails and displays them in a browser inbox at `http://localhost:8025`. Zero real emails are sent.

 |
| **PyMuPDF / ReportLab** | PDF manipulation

 | ReportLab builds a clean Approval Certificate PDF page; PyMuPDF (`fitz`) merges/appends it to the original uploaded PDF. |
| **pytest** | Test runner

 | Discovers any `tests/test_*.py` file and injects reusable setup via fixtures in `tests/conftest.py`.

 |

---

## 3. Codebase Structure & Layering

Keep routes thin and put all business logic in `app/services/` so it can be unit-tested cleanly without HTTP overhead.

```text
secure-esign/
├── app/
│   ├── main.py           # App entry point; mounts static files & registers routers
│   ├── db/
│   │   ├── database.py   # Engine, SessionLocal, Base, and get_db() dependency
│   │   └── models.py     # SQLAlchemy ORM tables (Workflow, Approver, AuthToken)
│   ├── routes/           # HTTP endpoints (thin controllers calling services)
│   ├── services/         # Business logic (crypto, email, workflow progression, PDF)
│   ├── templates/        # Jinja2 HTML pages
│   └── static/           # CSS & vanilla JS
├── alembic/              # Migration config (env.py) & versioned migration scripts
├── tests/                # pytest suite (uses esign_test_db)
├── sample_data/          # Fictional demo PDFs
└── scripts/              # start.sh, test.sh, reset.sh

```

(Structure grounded in Appendix A and current repository layout.)

---

## 4. Database Layer (SQLAlchemy 2 + Alembic)

### How Connections Work (`app/db/database.py`)

Your repo already defines `engine`, `SessionLocal`, `Base`, and `get_db()`.

* `get_db()` is a Python generator that opens one DB session per HTTP request, yields it to your route, and guarantees `db.close()` in a `finally` block.


* **Important:** SQLAlchemy does not auto-commit. After `db.add(obj)` or modifying a model, you must call `db.commit()` (or `db.flush()` if you need an auto-generated `id` before committing).

### How Models Work (`app/db/models.py`)

Your repo uses modern **SQLAlchemy 2.0 `Mapped` syntax**:

* `id: Mapped[int] = mapped_column(primary_key=True)`


* Nullable columns use `| None`, e.g., `confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))`.


* Always use the existing `utc_now()` helper for timestamps so all dates are timezone-aware UTC.



### How to Add a Table or Column (Alembic Workflow)

1. Edit `app/db/models.py` (e.g., add `class AuthToken(Base): ...`).
2. Generate the migration script:
```bash
alembic revision --autogenerate -m "add auth_tokens table"

```


3. **Inspect** the generated file in `alembic/versions/` to verify it looks right.
4. Apply it to `esign_db`:
```bash
alembic upgrade head

```



(Note: `alembic/env.py` already imports `app.db.models` and reads `DATABASE_URL` from `.env`, so you don't need to touch `alembic.ini`.)

---

## 5. FastAPI Routing, Dependency Injection & Jinja2

### Splitting Routes with `APIRouter`

Don't put all endpoints in `app/main.py`. Create modular routers (e.g., `app/routes/workflows.py`) and register them in `app/main.py`:

```python
# app/routes/workflows.py
from fastapi import APIRouter, Depends, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.db.database import get_db

router = APIRouter(prefix="/api/workflows", tags=["workflows"])

@router.get("")
def list_workflows(db: Session = Depends(get_db)):
    # FastAPI automatically injects a DB session from get_db()
    ...

```

Then in `app/main.py`:

```python
from app.routes import workflows
app.include_router(workflows.router)

```

### Handling File Uploads & Forms

* For JSON APIs, pass a Pydantic `BaseModel` parameter.
* For PDF uploads, use `UploadFile = File(...)` (requires `python-multipart`, which is already in `requirements.txt`).


* **Gotcha:** In FastAPI, you cannot mix a JSON body (`BaseModel`) and `UploadFile` in the same endpoint. Either send the metadata as `Form(...)` fields alongside the file, or upload the PDF as a separate step.

### Rendering HTML Pages (Jinja2)

Mount static files and point `Jinja2Templates` to `app/templates/`:

```python
from fastapi import Request
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory="app/templates")

@router.get("/")
def dashboard(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "dashboard.html", {"workflows": ...})

```

---

## 6. Core Services & Security Patterns

### Cryptographic Tokens & Codes (`app/services/auth_service.py`)

Never store or log raw tokens or 6-digit codes. Follow the exact pattern from the project brief:

```python
import hashlib, hmac, os, secrets

def generate_magic_token() -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return raw_token, token_hash

def generate_verification_code() -> tuple[str, str]:
    code = f"{secrets.randbelow(1_000_000):06d}"
    secret = os.environ["APP_SECRET"].encode("utf-8")
    code_hash = hmac.new(secret, code.encode("utf-8"), hashlib.sha256).hexdigest()
    return code, code_hash

```

* **Verification:** Always compare hashes using `hmac.compare_digest(computed_hash, stored_hash)` to prevent timing attacks.

### Local Email Delivery (`app/services/email_service.py`)

Use Python's built-in `smtplib` + `email.message.EmailMessage` pointing at Mailpit (`localhost:1025`, no auth/TLS needed locally):

```python
import os, smtplib
from email.message import EmailMessage

def send_email(to_email: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = os.getenv("MAIL_FROM", "no-reply@uni2sq.edu.au")
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(os.getenv("SMTP_HOST", "localhost"), int(os.getenv("SMTP_PORT", "1025"))) as server:
        server.send_message(msg)

```

* **In `pytest`:** Mock `send_email` (using `monkeypatch`) so tests don't require Mailpit to be running and can assert the exact Magic Link/code that would have been emailed.

### Sequential & Parallel Progression Logic

When an approver confirms:

1. Mark their `AuthToken.consumed_at = utc_now()`, `Approver.status = "approved"`, `Approver.typed_name = ...`, `Approver.confirmed_at = utc_now()`.
2. Query all approvers in the same `workflow_id` with the **same `order_number**`.
3. If **any** of them still has `status != "approved"`, stop—wait for the parallel approver(s).


4. If **all** at the current `order_number` are `"approved"`, find the next smallest `order_number > current`.
* If found: set all approvers at that next order to `"pending"`, generate fresh Magic Links, and email them.


* If none left: set `workflow.status = "completed"`, `workflow.completed_at = utc_now()`, and call `pdf_service.append_approval_certificate(...)`.





---

## 7. Testing Architecture (`pytest`)

Your `tests/conftest.py` already handles database isolation cleanly:

* `test_engine` runs once per session against `TEST_DATABASE_URL` (`esign_test_db`), dropping and recreating all tables.


* `db_session` wraps every individual test in a transaction and rolls it back afterward, so tests never pollute each other.



### Adding an API Test Client Fixture

Right now, `tests/test_health.py` creates a raw `TestClient(app)`. Once your routes use `Depends(get_db)`, add this fixture to `tests/conftest.py` so API tests use `esign_test_db` instead of `esign_db`:

```python
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import get_db

@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

```

---

## 8. Common Gotchas in This Stack

* **SQLAlchemy `expire_on_commit=False`:** Already set in `app/db/database.py`, which prevents `DetachedInstanceError` when passing ORM objects to Jinja2 templates after a commit.


* **Timezone Mismatches:** Never compare `datetime.now()` (naive) with `DateTime(timezone=True)` columns from Postgres—Python will raise a `TypeError`. Always use `utc_now()`.


* **Alembic Not Detecting New Tables:** If `alembic revision --autogenerate` produces an empty migration, make sure your new model class inherits from `Base` and is defined in `app/db/models.py` (which `alembic/env.py` imports).


* **Virtual Environment:** Always confirm `(.venv)` is active in your terminal before running `uvicorn`, `alembic`, or `pytest`.



---

Save a copy of this straight into `docs/ARCHITECTURE.md` (which is currently empty)—it will serve both as your personal reference and as one of the required Appendix A documentation files.