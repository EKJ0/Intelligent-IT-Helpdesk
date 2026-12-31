# HelpWise AI

HelpWise AI is a university IT helpdesk prototype for the course Smart Information Systems Engineering. It suggests an approved knowledge base article for an IT problem and lets a person decide when the suggestion is uncertain or risky.

**This is an educational prototype. It is not suitable for real support work.**

## Evaluate article recommendations

Run `python -m evaluation.run --check` after installing `requirements.txt`. It evaluates the real pretrained model in a pinned version and compares every decision with the recorded results. The first run downloads the model. The [offline benchmark](evaluation/README.md) includes synthetic cases, probability calibration, held-out results and per-example predictions. The live demo continues to use its separate raw similarity policy.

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

Open http://127.0.0.1:5000. The conventional form works offline. The first AI demo ticket downloads the pretrained model from Hugging Face unless it is already cached. If the model cannot be loaded, tickets are still saved. Fixed rules or a person then take over.

### Settings

The defaults work without any configuration. To change them, copy `.env.example` to `.env` and edit the copy. Variables that are already set in the terminal take priority over `.env`.

### Database

`python app.py` creates `helpwise.db` with the tables and starting articles if they are missing. The same step can be run alone:

```bash
flask --app app init-db
```

Both ways keep existing data. The database is a local file and is not stored in Git.

### Demo support articles (SR-05)

[knowledge_base.json](knowledge_base.json) contains illustrative examples for Wi-Fi, VPN, Moodle, university email, Microsoft Teams, printing, account access and software. These are **demo materials, not verified university instructions**. Approval means the article may be suggested in this exercise. The initial catalog has 17 approved articles and one unapproved Moodle draft (ID 18).

Each record has a stable positive integer `id`, `category`, `title`, `content`, boolean `approved`, positive integer `version` and `demo: true`. The first startup loads the catalog. The one-time upgrade keeps existing article IDs, edits and approval flags and adds missing examples. Later restarts keep SQLite changes.

**Updating the catalog**

1. Review the wording and approval flag. Give new articles an unused ID and version 1. Increase the version for every change, including withdrawal. To withdraw an article set `approved` to `false`. Omitting an article from an import leaves it unchanged.
2. From the repository root run `flask --app app import-articles`. To import a subset, use `flask --app app import-articles --source updates.json` with a JSON list. Identical records are skipped. A malformed record, duplicate ID, downgrade or changed record without a higher version rejects the whole batch.
3. Sign in as the administrator, open **Knowledge base** and select **Rebuild article index** to force a fresh encoding. The result shows the number of approved articles indexed in that worker. This action reads SQLite and cannot import files or grant approval.

An administrator can also add, edit, approve and withdraw single articles on the page **Knowledge base**. Each edit is saved as a new version and recorded in the audit log. The low-risk list in `baseline_rules.json` names exact versions. An edited article therefore goes to human review, and the AI recovery check is refused, until the team has checked the new version and updated the list. The page asks for confirmation before such an edit.

Workers compare approved SQLite rows with their cached snapshot on each retrieval. A change triggers a refresh before matching. If encoding fails, times out or produces no qualifying match, the demo tries the deterministic rules. A single eligible rule can suggest an approved article with a null similarity. Otherwise the ticket enters the [review queue](docs/09_human_oversight.md). While the AI is paused, only the rules are used.

`SemanticAdapter.retrieve(description)` takes redacted issue text and returns an immutable `RetrievalResult`. The catalog callback supplies approved rows ordered by ID. The result includes the article ID and version, raw cosine similarity in [-1, 1], explanation, model identifier with Hub revision when available, elapsed milliseconds and error status. Calibrated confidence stays null because there is no fitted calibrator. Policy applies the similarity threshold separately. A failure returns no article or score and one of `missing_input`, `unavailable`, `timeout`, `no_match` or `invalid_output`.

Each adapter allows one active model call. Retrieval and index rebuild each wait up to five seconds by default, including time spent waiting for the model slot. A late call can finish warming the cache. If native inference hangs permanently, restart that worker to restore semantic search. SQLite operations have their own timeouts.

### Demo accounts

There are no accounts at first. Create the synthetic demo accounts and choose one shared password with at least 12 characters:

```bash
flask --app app create-demo-accounts
```

| Email | Role |
| --- | --- |
| `sam@example.test`, `robin@example.test` | Student / staff |
| `agent@example.test` | IT technician (helpdesk) |
| `tech@example.test`, `tech2@example.test` | IT technician (support) |
| `manager@example.test` | Administrator |
| `owner@example.test` | Administrator, addressed as model owner |

Running the command again sets a new password and ends the sessions of these accounts. Other accounts can be created with `flask --app app create-account EMAIL NAME ROLE`, where the role is `requester`, `agent`, `technician` or `manager`.

## Sign-in and permissions

HelpWise uses its own local accounts. **It is not connected to a university sign-in service (SSO).** The requirements SEC-01 to SEC-05 are listed in [docs/02_requirements.md](docs/02_requirements.md#7-security-requirements).

| Function | Visitor | Student / staff | Helpdesk | Support | Administrator |
| --- | --- | --- | --- | --- | --- |
| Submit the support form | Yes | Yes | Yes | Yes | Yes |
| See tickets | No | Own | All | Assigned | No |
| Reply, confirm or reopen | No | Own | No | No | No |
| Classify and assign | No | No | Yes | No | No |
| Note, question, resolve | No | No | No | Assigned | No |
| AI article demo, feedback on articles | No | Own | No | No | No |
| Review AI suggestions | No | No | Yes | No | No |
| Request a high-stakes action | No | No | Yes | Assigned | No |
| Approve a high-stakes action | No | No | No | No | Yes |
| Categories, rules, technicians | No | No | Read categories and rules | No | Yes |
| Knowledge base articles | No | No | No | No | Yes |
| Monitoring, alerts and AI recovery | No | No | No | No | Yes |
| Read and verify the audit log | No | No | No | No | Yes |
| Export own data as JSON | No | Own | Own | Own | Own |

- Passwords are stored as salted scrypt hashes. Five wrong passwords block an account for 15 minutes.
- The session cookie is signed, cannot be read by scripts and ends after 8 hours. Signing out ends all sessions of the account.
- Role and session are checked in the database for each request. Requests that change data also need a CSRF token.
- A new route needs sign-in unless it is added to the public list in `auth.py`.
- There is no self-registration, because the prototype cannot check who owns an email address.

## Staff portals

After sign-in, `/desk` opens the pages for the role. They use the same design as the student portal.

| Role | Pages |
| --- | --- |
| Helpdesk | Ticket queue with filters, ticket with classification and assignment, AI reviews (approve, override, ask) |
| Support | Assigned tickets with work note, question and resolution |
| Administrator | Overview with system mode, approvals, knowledge base, service setup, monitoring with alert inbox and recovery, audit log |

The pages read stored records only. Forms that change records send values to an API route that checks role and input again. The AI cannot be paused by hand. It is paused by a measured alarm and returns only through the recovery check.

Administrators can open **Ticket reports** at `/admin/reports` for volume by category, median resolution hours, overdue tickets and distinct reopened tickets. Choose an inclusive UTC creation period and optionally filter by category or technician. The same results are available at `GET /api/desk/reports?start=2026-01-01&end=2026-01-31` with optional `category` and `technician_id` parameters.

## Rule-based baseline

The support form works without AI. Fixed keyword rules show an approved article if exactly one low-risk rule matches. In all other cases they name a human support queue. The ticket always stays open for staff, and nothing is changed on accounts or devices. The rules and a plan for a fair comparison with the AI are in [docs/06_baseline.md](docs/06_baseline.md).

This part needs no internet access, model or model packages. A small installation is enough to run it:

```bash
pip install -c requirements.txt Flask python-dotenv
python app.py
```

In this installation the AI demo uses the rules or sends the ticket to the review queue.

## Human oversight

The AI demo shows an article directly only if the suggestion is certain and low-risk. Uncertain, unsafe and contested suggestions and a random 10% of the others wait in a review queue. The helpdesk approves, overrides or asks a question, always with a written reason. The requester can look up the result with **Check ticket** on the start page.

Unlocking a HelpWise account and erasing the text of a ticket need a request by a technician and the approval of an administrator. Details are in [docs/09_human_oversight.md](docs/09_human_oversight.md).

### Stakes and reversibility

| | **Easy to reverse** | **Hard to reverse** |
| --- | --- | --- |
| **Low stakes** | *Automatic:* Show a certain, low-risk article. Hold a suggestion for review. Hand a ticket over to staff. | *The requester decides:* Close a ticket |
| **High stakes** | *A person with the right role decides:* Show an uncertain or sensitive article (helpdesk, written reason). Switch the AI on again (administrator). | *Two people:* a technician requests, an administrator approves with a written reason. Unlock a HelpWise account. Erase the text of a ticket. |

The grid is stored in [stakes.py](stakes.py). Only actions in the first cell run automatically, and an unknown action never does. An article is checked again just before it is shown, so a mistake in the decision engine cannot release a sensitive one. The last cell is enforced by [approvals.py](approvals.py) and by rules in the database. The placement of each action is a team judgement. Unlocking counts as hard to reverse because access that was used in the meantime cannot be taken back.

## Governance patterns

Three patterns from Unit 10 are built in and described in [docs/12_governance_patterns.md](docs/12_governance_patterns.md):

- **Pattern 4, Data Export API:** `GET /api/export` gives a signed-in person the own profile, tickets, feedback and AI decisions as JSON. It is limited to 5 exports in one hour and logged.
- **Pattern 6, Decision Audit Log:** see the next section.
- **Pattern 7, Human Review:** every reviewer decision is linked to the audit log. Written reasons, overrides and contested decisions cannot be changed unnoticed.

```bash
python -m pytest tests/compliance tests/test_audit.py
```

GitHub Actions runs these tests in the job **Governance compliance**.

## Decision audit log

[Unit 10 Pattern 6](docs/11_decision_audit.md) records AI-form decisions, human reviews, alert actions, article changes and changes in decision mode. Administrators can verify it on the page **Audit log**, or run `python -m flask --app app verify-audit`. Save the printed checkpoint separately. Keep the persistent audit key safe across restarts and restores. The local default is a git-ignored file beside the database.

## Monitoring and safe degradation

Administrators open `/monitoring` for a chart of each measure with its alarm limit, the alert inbox and the recovery. A crossed limit pauses the AI and writes an alert to the responsible person. New requests then use the fixed rules or go to a person. The AI returns only after an administrator has acknowledged the alerts, given a reason and passed a check with 46 labelled cases.

```bash
python -m scripts.alarm_scenario
```

This scenario calculates a real alarm from synthetic requests and shows the fallback and the recovery. **With the default limits, the current live engine does not pass the recovery check.** The reason and the options are in [docs/10_monitoring.md](docs/10_monitoring.md#the-default-limits-refuse-the-current-live-engine).

## Closed feedback loop

The answer to one suggestion is an input for the next decision on the same incident:

| Earlier answer | Next decision |
| --- | --- |
| Solution worked | The incident is solved, and all articles are available again |
| Solution failed | The article is left out until the incident is solved, and a person checks the next suggestion |
| Person requested | A person checks the next suggestion |

Five connected cycles show this with synthetic data and a temporary database:

```bash
python -m scripts.feedback_cycles                # offline, always the same result
python -m scripts.feedback_cycles --real-model   # with the pretrained model
```

The offline run replaces the model with a word count, so it shows the program logic and not the quality of the AI. Details are in [docs/08_feedback_and_balance.md](docs/08_feedback_and_balance.md#closed-feedback-loop).

## Solution feedback and balance of new tickets

A signed-in requester can say that a recommended article worked, that it failed, or that a person is needed. In the last two cases the ticket goes to, or stays in, the staff queue. Each ticket accepts one answer.

Administrators also see whether new tickets are spread unevenly over categories or channels. The check needs at least 50 tickets. The expected shares are a team assumption and not measured data. Rules, limits and settings are in [docs/08_feedback_and_balance.md](docs/08_feedback_and_balance.md).

## Project structure

The structure follows the [smart architecture](docs/05_smart_architecture.md).

| Path | Responsibility |
| --- | --- |
| `app.py` | Entry point, `create_app` and Flask routes |
| `config.py` | Settings from environment variables or `.env` |
| `db.py`, `schema.sql` | SQLite connection, tables and starting data |
| `auth.py` | Accounts, password hashes, sessions and access checks for all routes |
| `tickets.py` | Shared ticket errors, demo registration and counts |
| `signals.py` | [SISE item 6 input acquisition](docs/07_input_acquisition.md), secret redaction and ticket event counts |
| `baseline.py`, `baseline_rules.json` | Rule-based advice without AI: approved article or support queue |
| `feedback.py` | Answers to recommended articles and the next action |
| `oversight.py` | Routes for reviews, approvals, articles and audit verification |
| `articles.py` | Knowledge base changes with version check |
| `staff_pages.py`, `templates/staff/` | Pages for IT technicians and administrators |
| `data_export.py` | Export of own data with limit and log (SEC-05) |
| `approvals.py` | High-stakes actions that wait for a second person |
| `stakes.py` | Grid of stakes and reversibility, decides which actions may run automatically |
| `scripts/` | Reproducible feedback cycles, alarm scenario and stand-ins for the model |
| `desk.py`, `lifecycle.py` | Desk API, reference data and conventional lifecycle decisions |
| `templates/portal.html`, `static/portal.css`, `static/portal.js` | Shared layout, design and form handling of all portals |
| `static/desk.js` | Shared browser helpers for API calls |
| `smart/adapter.py`, `smart/retrieval.py` | Pretrained semantic adapter and approved SQLite catalog |
| `smart/policy.py` | Decision engine: show an article or send it to human review, AI on or off |
| `smart/fallback.py` | Handoff to a person without a suggestion |
| `smart/monitoring.py`, `smart/measures.py` | [SISE monitoring](docs/10_monitoring.md), ticket snapshots, benchmark replay and alarms |
| `smart/imbalance.py`, `input_reference.json` | Balance check of incoming tickets and expected shares |
| `smart/review.py` | Review queue and decisions by a person |
| `smart/alerts.py`, `smart/recovery.py` | Alert inbox and the checks before the AI is switched on again |
| `smart/audit.py` | Pseudonymous decision records and audit-chain verification (SR-12) |
| `static/monitoring.js` | Charts and value table of the monitoring page |
| `templates/index.html`, `templates/login.html`, `static/session.js` | Start page, sign-in page and sign-out |
| `knowledge_base.json` | Versioned demo articles and approval flags |
| `tests/`, `tests/compliance/` | Automated tests, compliance tests of the governance patterns |
| `docs/`, `HelpWise-DFD/` | Requirements, diagrams and architecture |

The conventional desk does not call the model. The smart layer returns a decision, and `app.py` passes it on, so tickets can still be saved when the model fails.

## Tests

```bash
python -m pytest                      # fast tests, no model needed
python -m pytest -m model             # checks with the real pretrained model
python -m evaluation.run --check      # real-model evaluation, compared with the recorded results
```

Each test uses its own temporary database and never opens `helpwise.db`. The fast tests replace the model with a simple word count, so they check the program logic and not the quality of the AI. The contract tests run the same checks for the stand-ins and for the real model.

GitHub Actions runs the fast tests on every push and pull request with Python 3.12 and 3.14 ([workflow](.github/workflows/tests.yml)). It does not install or download a model. Each topic also has its own check:

| Check | Main content |
| --- | --- |
| Conventional requirements | FR-01 to FR-16, allowed and refused status changes |
| Input and access checks | Malformed input, missing records, sign-in, roles, CSRF |
| AI adapter contract | Same rules for every model, timeout, invalid output |
| Feedback loop | Feedback changes the next decision |
| Failure, fallback and monitoring | Missing model, timeout, low confidence, abnormal values, alarm and recovery |
| Governance compliance | Patterns 4, 6 and 7 |

The commands that need the real model are run by hand, because they need large packages and a download.

### Update dependencies

`requirements.txt` and `requirements-test.txt` contain fixed versions of all packages. Edit the `.in` files and create them again with [uv](https://docs.astral.sh/uv/):

```bash
uv pip compile requirements.in --universal --python-version 3.12 --no-header -o requirements.txt
uv pip compile requirements-test.in --universal --python-version 3.12 --no-header -o requirements-test.txt
```

## Conventional ticket lifecycle

Use synthetic data. Submit the public form at `/`, then sign in at `/login` to work on tickets in the desk. The steps below use the [demo accounts](#demo-accounts). Use a separate private browser window for each role, or sign out in between.

1. Submit a request as `sam@example.test`. The system saves an open, unclassified ticket and shows its support queue. The contact is reused by email and the submitted details stay on each ticket.
2. Sign in as `manager@example.test`. Categories initially come from the knowledge base. Add a rule for Printer, urgency high, impact lab, priority high and four response hours. Add an available technician with `tech@example.test` and Printer skills. These values are examples for the exercise.
3. Switch to `agent@example.test`. Select the ticket, choose the matching rule and assign a technician. Only available technicians with matching skills appear, ordered by unresolved workload.
4. Switch to `tech@example.test`. Record a note or ask a question. The requester can reply with a file. A subsequent work note resumes work. Resolve the case with a cause and solution steps.
5. Sign in as `sam@example.test` to confirm closure or reopen the ticket. Reopening retains the technician and the previous solution in history.

Notices are queued locally in SQLite `outbox` for inspection. No external mail is sent. Database initialisation migrates the original ticket table once and preserves demo records separately from the conventional queue.

### Desk API

Paths below start with `/api/desk`. Sign in first with `POST /api/auth/login` and `{"email": "...", "password": "..."}`. Keep the session cookie and send the returned `csrf_token` as `X-CSRF-Token` header with every POST request. Public registration works without both. `POST /api/auth/logout` ends the session. Send JSON. Errors return `{"error":"..."}` with HTTP 400 for invalid input, 401 for missing sign-in, 403 for forbidden actions or a missing CSRF token, 404 for missing or inaccessible tickets and 409 for conflicts.

| Method and path | Data or result |
| --- | --- |
| POST /tickets | Required name, email, description (15 characters after trimming). Optional department, phone, subject, device_number. Returns HTTP 201 with `support_queue` and `article` (or null) from the rule-based baseline. |
| GET /me, GET /tickets, GET /tickets/{id} | Identity, visible cases or detail with history. Filter by status, category, priority, technician_id, keyword, support_queue or queue (triage or assignment). |
| GET /categories, POST /categories | Read categories and rules or save a name and optional description. Supply id to edit. |
| POST /rules | category, urgency, impact, priority (low, medium, high, critical), response_hours (positive integer). Matching category, urgency and impact update the rule for future classifications. |
| POST /technicians | name, email, skills (category names), available (boolean). Email identifies the record to update. |
| POST /tickets/{id}/classify | category, urgency, impact. The stored rule determines priority and due time. |
| GET /tickets/{id}/candidates, POST /tickets/{id}/assign | List candidates, then submit technician_id. |
| POST /tickets/{id}/note, /question or /reply | text. A reply can include attachment with file_name and base64 content. Read via GET /tickets/{id}/attachments/{history_entry_id}. |
| POST /tickets/{id}/resolve | cause and solution_steps |
| POST /tickets/{id}/feedback | outcome (solved or not solved) and optional comment |

## Demo endpoints

All endpoints except `/health` need sign-in: the ticket endpoints as student or staff member, reviews as helpdesk agent, the others as administrator. `POST /api/actions` is for the helpdesk or the assigned technician.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/tickets` with `{"description": "..."}` | Suggest an article or send the ticket to human review (`"review": "pending"`). Optional `previous_ticket` with the ID of an own ticket about the same incident. |
| `GET /api/tickets/<id>` | State of an own AI ticket with a question or the released article |
| `POST /api/tickets/<id>/information` with `{"answer": "..."}` | Answer a question of the reviewer |
| `GET /api/reviews`, `GET /api/reviews/<id>` | Open reviews (`?status=closed` for finished ones) or one review with all details |
| `POST /api/reviews/<id>/approve`, `/override` or `/request_information` | Decide with `reason`. Override accepts `article_id`, request_information needs `question`. |
| `POST /api/actions` with `ticket_id`, `action` and `reason` | Request `unlock_account` or `erase_ticket_text` |
| `GET /api/actions`, `POST /api/actions/<id>/approve` or `/reject` | List requests or decide with `reason` |
| `POST /api/tickets/<id>/feedback` with `{"outcome": "helpful"}`, `"failed"` or `"needs_human"`, optional `comment` | Save one answer and carry out the next action, also for articles from the support form |
| `GET /api/articles`, `POST /api/articles` | List articles or save one with `title`, `category`, `content`, `approved`. An edit also needs `id` and the current `version`. HTTP 409 if the article was changed in the meantime. |
| `POST /api/audit/verify` with optional `checkpoint` | Verify the audit log and return the current checkpoint |
| `POST /api/articles/rebuild` | Rebuild the approved article index (manager session and CSRF token required) |
| `GET /api/dashboard` | Ticket counts, open reviews and approvals, balance of incoming tickets, measured cycles and alarms |
| `POST /api/demo/evaluate` | Measure one recorded held-out benchmark cycle and check alarms |
| `POST /api/monitoring/cycles` | Measure up to 46 recent AI-form ticket decisions and check alarms |
| `POST /api/alerts/<id>/acknowledge` or `/escalate` | Handle an alert with `reason` |
| `GET /api/export` | Download own data. HTTP 429 with `Retry-After` after too many exports. |
| `POST /api/monitoring/recover` | Check the current engine with `reason` and switch recommendations on if everything passes. HTTP 409 with the failed checks otherwise. |
| `GET /health` | Application status |

## Current limits

1. [Monitoring](docs/10_monitoring.md) separates recorded synthetic benchmark results from live ticket outcomes. Live quality measures require independent labels, and live ECE requires calibrated probabilities. Either cycle can pause suggestions on alarm.
2. Accounts are local and there is no university SSO. The development server uses HTTP, so keep it on `127.0.0.1`.
3. A similarity of 0.70 is not a 70% chance of being correct. The threshold has not been validated.
4. Conventional classification uses staff decisions. Demo tickets use the matched article category when available and otherwise remain unclassified.
5. Feedback changes the next decision on the same incident of the same person. It does not change the model, the threshold or suggestions for others.
6. AI demo tickets wait in the review queue and reach the staff ticket list only when a reviewer or the requester asks for it. The full form always reaches the ticket list.
7. Do not enter passwords or real personal data.
