# Team Allocation & Accountability

Each work package has one Lead and at least one Reviewer/Supporting Contributor.

| Work Package | Cycle | Lead | Reviewer / Support | Status | Evidence (Commits / Tests / Docs) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Environment and repository** | Cycle 0 | Nhu Nguyen | Sarik Karmacharya | Complete | Commits `08ab461`, `6328b89`, `2f9ff84`, `cba5079`: Ubuntu 24.04 VM, `.venv`, `requirements.txt`, Alembic init, `tests/conftest.py` |
| **2. Requirements and design** | Cycle 1 | Sarik Karmacharya | Natalie Dang | Complete | Commits `d871e96`, `7617a3b`: A1 Scoping Doc, A2 Presentation, `docs/ARCHITECTURE.md`, `docs/specs/` |
| **3. Workflow and data** | Cycle 0–2 | Sarik Karmacharya | Nhu Nguyen | Complete | Migrations `13dea98c5bb5`, `0c562b1cc666`; commits `52aa1e1`, `8a4f1f4`: `app/services/workflow_service.py`, `app/routes/workflows.py`, `client` fixture, `tests/test_workflows.py` (32/32 suite passing) |
| **4. Magic Links and codes** | Cycle 2–3 | Sarik Karmacharya | Natalie Dang | Complete | Commits `52aa1e1`, `3932e89`, `ecafee3`, `cf7ab6a`, `d896d31` (+ Task 3.2): `app/services/auth_service.py`, `app/services/email_service.py`, `app/services/approval_service.py`, `app/services/workflow_service.py` (`issue_magic_link`, `prepare_stage_magic_links`), `app/routes/approvals.py`, `app/logging_config.py`, `tests/test_services.py`, `tests/test_approvals.py` (6-persona demo E2E), `tests/test_security.py`, `tests/test_logging.py` (44/44 suite passing on `sarik/cycle-3`) |
| **5. PDF and certificate** | Cycle 4 | Natalie Dang | Sarik Karmacharya | Planned | `app/services/pdf_service.py` |
| **6. Interface and integration** | Cycle 4 | Nhu Nguyen | Sarik Karmacharya | In review | Branch `nhu/cycle-4-ui`: `app/templating.py`, `app/routes/pages.py`, `app/routes/approvals.py` (HTML view), `app/templates/` (`base`, `dashboard`, `workflow_status`, `approve`, `message`), `app/static/` (`css/app.css`, `js/*.js`, `img/icons.svg`), `tests/test_pages.py` (51/51 suite passing). `scripts/` were delivered in Cycle 3. |
| **7. Testing and release** | Cycle 5–7 | Natalie Dang | Nhu Nguyen (OVA), Sarik Karmacharya | Planned | `pytest`, `docs/TEST_EVIDENCE.md`, clean-machine OVA |