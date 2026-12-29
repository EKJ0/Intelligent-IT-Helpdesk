# HelpWise AI

HelpWise AI is a university IT helpdesk prototype for the course Smart Information Systems Engineering. It suggests an approved knowledge base article for an IT problem and hands the ticket to staff when no suitable article is found.

**This is an educational prototype. It is not suitable for real support work.**

## Install and run

Python 3.12 or newer is required. On a Mac, the locked PyTorch version needs macOS 14 or newer and Apple Silicon.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -r requirements.txt -r requirements-test.txt
python app.py
```

Open http://127.0.0.1:5000. The conventional form works offline. The first AI demo ticket downloads the pretrained model from Hugging Face unless it is already cached. If the model cannot be loaded, tickets are still saved and escalated to staff.

### Settings

The defaults work without any configuration. To change them, copy `.env.example` to `.env` and edit the copy. Variables that are already set in the terminal take priority over `.env`.

### Database

`python app.py` creates `helpwise.db` with the tables and starting articles if they are missing. The same step can be run alone:

```bash
flask --app app init-db
```

Both ways keep existing data. The database is a local file and is not stored in Git.

## Project structure

The structure follows the [smart architecture](docs/05_smart_architecture.md).

| Path | Responsibility |
| --- | --- |
| `app.py` | Entry point, `create_app` and Flask routes |
| `config.py` | Settings from environment variables or `.env` |
| `db.py`, `schema.sql` | SQLite connection, tables and starting data |
| `auth.py` | Optional token for the administrator demo routes |
| `tickets.py` | Shared ticket errors, demo registration, feedback and counts |
| `desk.py`, `lifecycle.py` | Desk API, reference data and conventional lifecycle decisions |
| `templates/desk.html`, `static/desk.js` | Role-specific ticket workspace |
| `smart/retrieval.py` | Adapter for the pretrained model, returns article and similarity |
| `smart/policy.py` | Governance: AI on or off, similarity threshold, decision |
| `smart/fallback.py` | Handoff to staff without the model |
| `smart/monitoring.py` | Alarm rules, demo cycles and dashboard data |
| `smart/review.py` | Governance: decisions by a person, today only the demo recovery |
| `templates/index.html` | Web page |
| `knowledge_base.json` | Starting articles |
| `tests/` | Automated tests |
| `docs/`, `HelpWise-DFD/` | Requirements, diagrams and architecture |

The conventional desk does not call the model. The smart layer returns a decision, and `app.py` passes it on, so tickets can still be saved when the model fails.

## Tests

```bash
python -m pytest            # fast tests, no model needed
python -m pytest -m model   # one test with the real pretrained model
```

Each test uses its own temporary database and never opens `helpwise.db`. The fast tests replace the model with a simple word count, so they check the program logic and not the quality of the AI.

GitHub Actions runs the fast tests on every push and pull request with Python 3.12 and 3.14 ([workflow](.github/workflows/tests.yml)).

### Update dependencies

`requirements.txt` and `requirements-test.txt` contain fixed versions of all packages. Edit the `.in` files and create them again with [uv](https://docs.astral.sh/uv/):

```bash
uv pip compile requirements.in --universal --python-version 3.12 --no-header -o requirements.txt
uv pip compile requirements-test.in --universal --python-version 3.12 --no-header -o requirements-test.txt
```

## Conventional ticket lifecycle

Use synthetic data. Submit the public form at `/` and open `/desk` to work on tickets. The desk uses locally configured bearer tokens until university sign-in is implemented. Access is denied by default. For a local exercise, replace the four placeholder keys with distinct private tokens in the ignored `.env` file and restart Flask.

```dotenv
HELPWISE_DESK_USERS='{"TOKEN1":["manager","manager@example.test"],"TOKEN2":["agent","agent@example.test"],"TOKEN3":["technician","tech@example.test"],"TOKEN4":["requester","sam@example.test"]}'
```

1. Submit a request as `sam@example.test`. The system saves an open, unclassified ticket. The contact is reused by email and the submitted details stay on each ticket.
2. Open the desk with the manager token. Categories initially come from the knowledge base. Add a rule for Printer, urgency high, impact lab, priority high and four response hours. Add an available technician with `tech@example.test` and Printer skills. These values are examples for the exercise.
3. Switch to the agent token. Select the ticket, choose the matching rule and assign a technician. Only available technicians with matching skills appear, ordered by unresolved workload.
4. Switch to the technician token. Record a note or ask a question. The requester can reply with a file. A subsequent work note resumes work. Resolve the case with a cause and solution steps.
5. Use the requester token to confirm closure or reopen the ticket. Reopening retains the technician and the previous solution in history.

Notices are queued locally in SQLite `outbox` for inspection. No external mail is sent. Database initialisation migrates the original ticket table once and preserves demo records separately from the conventional queue.

### Desk API

Paths below start with `/api/desk`. Send JSON and an `Authorization: Bearer <token>` header except for public registration. Errors return `{"error":"..."}` with HTTP 400 for invalid input, 401 for missing credentials, 403 for forbidden actions, 404 for missing or inaccessible tickets and 409 for conflicts.

| Method and path | Data or result |
| --- | --- |
| POST /tickets | Required name, email, description (15 characters after trimming). Optional department, phone, subject, device_number. Returns HTTP 201. |
| GET /me, GET /tickets, GET /tickets/{id} | Identity, visible cases or detail with history. Filter by status, category, priority, technician_id, keyword or queue (triage or assignment). |
| GET /categories, POST /categories | Read categories and rules or save a name and optional description. Supply id to edit. |
| POST /rules | category, urgency, impact, priority (low, medium, high, critical), response_hours (positive integer). Matching category, urgency and impact update the rule for future classifications. |
| POST /technicians | name, email, skills (category names), available (boolean). Email identifies the record to update. |
| POST /tickets/{id}/classify | category, urgency, impact. The stored rule determines priority and due time. |
| GET /tickets/{id}/candidates, POST /tickets/{id}/assign | List candidates, then submit technician_id. |
| POST /tickets/{id}/note, /question or /reply | text. A reply can include attachment with file_name and base64 content. Read via GET /tickets/{id}/attachments/{history_entry_id}. |
| POST /tickets/{id}/resolve | cause and solution_steps |
| POST /tickets/{id}/feedback | outcome (solved or not solved) and optional comment |

## Demo endpoints

| Endpoint | Purpose |
| --- | --- |
| `POST /api/tickets` with `{"description": "..."}` | Suggest an article or escalate the ticket |
| `POST /api/tickets/<id>/feedback` with `{"outcome": "helpful"}` or `"failed"` | Resolve or escalate a ticket with a suggested article |
| `GET /api/dashboard` | Ticket counts, demo monitoring values and alarms |
| `POST /api/demo/evaluate` | Load six **invented** cycles and switch recommendations off |
| `POST /api/demo/recover` | Switch recommendations on again (demo only) |
| `GET /health` | Application status |

## Current limits

1. The monitoring values are **invented** for demonstration. They do not measure the quality of the AI.
2. There is no user sign-in yet (UC-17). `HELPWISE_ADMIN_TOKEN` protects only the two demo routes, and they are open when it is empty. Keep the server on `127.0.0.1`.
3. A similarity of 0.70 is not a 70% chance of being correct. The threshold has not been validated.
4. Conventional classification uses staff decisions. Demo tickets use the matched article category when available and otherwise remain unclassified.
5. Feedback is stored, but the system does not learn from it yet.
6. The original description-only demo records escalation separately from the desk. Use the full form for staff handling.
7. Do not enter passwords or real personal data.
