# Team Allocation & Accountability

Each work package has one Lead and at least one Reviewer/Supporting Contributor.

| Work Package | Lead | Reviewer / Support | Status | Evidence (Commits / Tests / Docs) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Environment and repository** | Nhu Nguyen | Sarik Karmacharya | Complete | Commits `08ab461`, `6328b89`, `2f9ff84`, `cba5079`: Ubuntu 24.04 VM, `.venv`, `requirements.txt`, Alembic init, `tests/conftest.py` |
| **2. Requirements and design** | Sarik Karmacharya | Natalie Dang | Complete | Commits `d871e96`, `7617a3b`: A1 Scoping Doc, A2 Presentation, `docs/ARCHITECTURE.md`, `docs/specs/` |
| **3. Workflow and data** | Sarik Karmacharya | Nhu Nguyen | Complete | Migrations `13dea98c5bb5`, `0c562b1cc666`; commits `52aa1e1`, `8a4f1f4`: `app/services/workflow_service.py`, `app/routes/workflows.py`, `client` fixture, `tests/test_workflows.py` (32/32 suite passing) |
| **4. Magic Links and codes** | Sarik Karmacharya | Natalie Dang | In Progress | Commits `52aa1e1`, `3932e89`, `ecafee3`: `app/services/auth_service.py`, `app/services/email_service.py`, `app/services/approval_service.py`, `app/routes/approvals.py`, `app/logging_config.py`, `tests/test_services.py`, `tests/test_approvals.py`, `tests/test_logging.py` (single-approver slice done; Cycle 3 progression & revocation next) |
| **5. PDF and certificate** | Natalie Dang | Sarik Karmacharya | Planned | Cycle 4 (`app/services/pdf_service.py`) |
| **6. Interface and integration** | Nhu Nguyen | Sarik Karmacharya | Planned | Cycle 4 (`app/templates/`, `app/static/`, `scripts/`) |
| **7. Testing and release** | Natalie Dang | Nhu Nguyen (OVA), Sarik Karmacharya | Planned | Cycle 5–7 (`pytest`, `docs/TEST_EVIDENCE.md`, clean-machine OVA) |