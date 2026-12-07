# Team Allocation & Accountability

Each work package has one Lead and at least one Reviewer/Supporting Contributor.

| Work Package | Lead | Reviewer / Support | Status | Evidence (Commits / Tests / Docs) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Environment and repository** | Nhu Nguyen | Sarik Karmacharya | Complete | Commits `08ab461`, `6328b89`, `2f9ff84`, `cba5079`: Ubuntu 24.04 VM, `.venv`, `requirements.txt`, Alembic init, `tests/conftest.py` |
| **2. Requirements and design** | Sarik Karmacharya | Natalie Dang | Complete | Commits `d871e96`, `7617a3b`: A1 Scoping Doc, A2 Presentation, `docs/ARCHITECTURE.md`, `docs/specs/` |
| **3. Workflow and data** | Sarik Karmacharya | Nhu Nguyen | In Progress | `workflows`, `approvers`, `auth_tokens` migrations (`13dea98c5bb5`, `0c562b1cc666`), `client` fixture, 12 passing tests; workflow API endpoints next |
| **4. Magic Links and codes** | Sarik Karmacharya | Natalie Dang | Planned | Cycle 2–3 |
| **5. PDF and certificate** | Natalie Dang | Sarik Karmacharya | Planned | Cycle 4 (`app/services/pdf_service.py`) |
| **6. Interface and integration** | Nhu Nguyen | Sarik Karmacharya | Planned | Cycle 4 (`app/templates/`, `app/static/`, `scripts/`) |
| **7. Testing and release** | Natalie Dang | Nhu Nguyen (OVA), Sarik Karmacharya | Planned | Cycle 5–7 (`pytest`, `docs/TEST_EVIDENCE.md`, clean-machine OVA) |