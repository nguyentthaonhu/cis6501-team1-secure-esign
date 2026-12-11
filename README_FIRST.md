# README FIRST — Secure Sequential E-Approval Demonstrator

**CIS6501 Team 1:** Sarik Karmacharya · Natalie Dang · Nhu Nguyen

All data in this VM is fictional. The demonstrator runs entirely on this VM (`localhost`); no internet connection is needed to run it.

---

## 1. Login

| | |
|---|---|
| Ubuntu username | `team1` |
| Ubuntu password | `cis6501@` |
| `sudo` password | same as the Ubuntu password |

If Ubuntu asks to unlock the "login keyring", enter the same password.

## 2. Where everything is

| Item | Location |
|---|---|
| Project (Git repository with full history) | `~/projects/secure-esign` |
| Main README (setup, scripts, project structure) | `~/projects/secure-esign/README.md` |
| Feasibility report | `~/projects/secure-esign/docs/FEASIBILITY_REPORT.md` |
| Test evidence | `~/projects/secure-esign/docs/TEST_EVIDENCE.md` |
| SHAPR records (cycle reviews, decisions, contracts, current state) | `~/projects/secure-esign/docs/shapr/` |
| Technical developer guide and architecture | `~/projects/secure-esign/docs/` |
| Sample PDF (fictional) | `~/projects/secure-esign/sample_data/Confirmation_of_Candidature_AStudent.pdf` |
| Git history | run `git log --oneline --graph` in the project folder |

PyCharm is installed and the project is already set up in it (`File → Open → ~/projects/secure-esign` if it does not open automatically).

## 3. Start the demonstrator

Open a Terminal (`Ctrl + Alt + T`) and run:

```bash
cd ~/projects/secure-esign
./scripts/start.sh
```

Wait for `Uvicorn running on http://127.0.0.1:8000`, keep this terminal open, then open Firefox:

| Page | Address |
|---|---|
| Coordinator dashboard (the app, no login needed) | http://localhost:8000 |
| Mailpit (local email inbox) | http://localhost:8025 |
| API documentation | http://localhost:8000/docs |

Press `Ctrl + C` in the terminal to stop.

> Mailpit keeps emails in memory only. Stopping the app clears the inbox, and unused Magic Links cannot be recovered (only token hashes are stored). Run each demonstration in one session.

## 4. Run the automated tests

Open a second terminal (the tests use a separate test database, so they do not affect the demo data):

```bash
cd ~/projects/secure-esign
./scripts/test.sh
```

Expected result: **58 passed**, 0 failed.

## 5. Reset the demo data

Stop the app first (`Ctrl + C`), then:

```bash
cd ~/projects/secure-esign
./scripts/reset.sh -y
```

This removes all workflows and uploaded files from the demo database (`esign_db`) and `storage/`. The test database is not touched.

## 6. Demonstration procedure (about 10 minutes)

Scenario: an HDR *Confirmation of Candidature* form approved by 6 fictional people in 5 orders. Order 2 is parallel (both supervisors must confirm before Order 3 starts).

| Order | Approver | Email in Mailpit | Type as full name |
|---|---|---|---|
| 1 | Alex Student (Applicant) | `an_applicant@g2mail.com` | `Alex Student` |
| 2 | Dr Michael Chan (Principal supervisor) | `m.chan@uni2sq.edu.au` | `Michael Chan` |
| 2 | Dr David Farmer (Associate supervisor) | `d.farmer@uni2sq.edu.au` | `David Farmer` |
| 3 | Prof Park Kim (HDR coordinator) | `p.kim@uni2sq.edu.au` | `Park Kim` |
| 4 | Dr Rowan Goodwin (Head of Macro Area) | `r.goodwin@uni2sq.edu.au` | `Rowan Goodwin` |
| 5 | Prof Arthur Hadley (Associate Head, Research) | `a.hadley@uni2sq.edu.au` | `Arthur Hadley` |

1. **Create (coordinator):** open http://localhost:8000 → **New workflow** → **Load demo approvers** → **Browse…** and choose the sample PDF from `~/projects/secure-esign/sample_data/` → **Create draft**.
2. **Activate:** select **Activate** → **OK**. The approval order is locked and the Order 1 approver is emailed a Magic Link. Select **View** to open the status page (it refreshes every 5 seconds).
3. **Review (approver):** in Mailpit open **"Approval Requested: WF-0001 (…)"** for `an_applicant@g2mail.com` and open the link. The approver page shows the document; opening it does **not** approve anything.
4. **Confirm:** select **Email me a code** → in Mailpit open **"Verification Code for WF-0001"** → enter the six-digit code and the typed full name → **Confirm approval**.
5. **Repeat** steps 3–4 for each approver in order. After only Dr Michael Chan confirms, the status page shows Order 2 as *1/2 confirmed* and Order 3 is not emailed yet (parallel rule).
6. **Finalise:** after Prof Arthur Hadley confirms, the status page shows **Completed (6 of 6)**. Select **Download certified PDF**: the file `WF-0001_approved.pdf` contains the original pages unchanged plus an **Approval Certificate** listing every approver, their typed name and confirmation time as the last page.

Optional security checks:

- Enter a wrong code (e.g. `000000`): an error appears and the remaining attempts go down; 5 wrong codes permanently lock the link.
- Re-open a link that has already been used: the page explains that the link has already been used.
- Select **Send a new code**: the previous code no longer works.

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| App or tests cannot connect to PostgreSQL | `sudo systemctl start postgresql`, then try again |
| `address already in use` (port 8000) | Another copy is running: press `Ctrl + C` in that terminal, or run `pkill -f uvicorn` |
| `Permission denied` when running a script | `chmod +x scripts/*.sh` in the project folder |
| No email appears in Mailpit | Make sure the app was started with `./scripts/start.sh` and not restarted during the demo; reset and start again |

## 8. Scope

This is a student feasibility demonstrator, not a production or legally certified electronic-signature system. No handwritten-signature image is collected or stored; approval uses a single-use Magic Link, a six-digit email code and a typed full name.

By design, the coordinator dashboard and status pages have **no login**: authentication for the workflow manager is deliberately out of scope so that the demonstrator focuses on the approval workflow itself. This is listed as a limitation in the feasibility report.
