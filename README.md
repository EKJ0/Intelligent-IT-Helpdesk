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

Open http://127.0.0.1:5000. The first ticket downloads the pretrained model from Hugging Face unless it is already cached. If the model cannot be loaded, tickets are still saved and escalated to staff.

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
| `tickets.py` | Conventional service: checks, saves and updates tickets |
| `smart/retrieval.py` | Adapter for the pretrained model, returns article and similarity |
| `smart/policy.py` | Governance: AI on or off, similarity threshold, decision |
| `smart/fallback.py` | Handoff to staff without the model |
| `smart/monitoring.py` | Alarm rules, demo cycles and dashboard data |
| `smart/review.py` | Governance: decisions by a person, today only the demo recovery |
| `templates/index.html` | Web page |
| `knowledge_base.json` | Starting articles |
| `tests/` | Automated tests |
| `docs/`, `HelpWise-DFD/` | Requirements, diagrams and architecture |

Only `tickets.py` changes tickets. The smart layer returns a decision, and `app.py` passes it on, so tickets can still be saved when the model fails.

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

## Endpoints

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
4. Every ticket is saved with the category VPN. Classification is not implemented yet.
5. Feedback is stored, but the system does not learn from it yet.
6. The fallback hands tickets to staff. Keyword hints are not implemented yet.
7. Do not enter passwords or real personal data.
