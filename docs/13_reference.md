# Operation and API reference

This page holds the details behind the [README](../README.md): permissions, a guided ticket, the knowledge base and all endpoints.

## Sign-in and permissions

HelpWise uses its own local accounts. **It is not connected to a university sign-in service (SSO).** The requirements SEC-01 to SEC-05 are listed in the [requirements](02_requirements.md#7-security-requirements).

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

## Follow one conventional ticket

Use synthetic data. Submit the public form at `/`, then sign in at `/login` to work on tickets in the desk. The steps below use the [demo accounts](../README.md#demo-accounts). Use a separate private browser window for each role, or sign out in between.

1. Submit a request as `sam@example.test`. The system saves an open, unclassified ticket and shows its support queue. The contact is reused by email and the submitted details stay on each ticket.
2. Sign in as `manager@example.test`. Categories initially come from the knowledge base. Add a rule for Printer, urgency high, impact lab, priority high and four response hours. Add an available technician with `tech@example.test` and Printer skills. These values are examples for the exercise.
3. Switch to `agent@example.test`. Select the ticket, choose the matching rule and assign a technician. Only available technicians with matching skills appear, ordered by unresolved workload.
4. Switch to `tech@example.test`. Record a note or ask a question. The requester can reply with a file. A subsequent work note resumes work. Resolve the case with a cause and solution steps.
5. Sign in as `sam@example.test` to confirm closure or reopen the ticket. Reopening retains the technician and the previous solution in history.

Notices are queued locally in SQLite `outbox` for inspection. No external mail is sent. Database initialisation migrates the original ticket table once and preserves demo records separately from the conventional queue.

## Knowledge base (SR-05)

[knowledge_base.json](../knowledge_base.json) contains illustrative examples for Wi-Fi, VPN, Moodle, university email, Microsoft Teams, printing, account access and software. These are **demo materials, not verified university instructions**. Approval means the article may be suggested in this exercise. The initial catalog has 17 approved articles and one unapproved Moodle draft (ID 18).

Each record has a stable positive integer `id`, `category`, `title`, `content`, boolean `approved`, positive integer `version` and `demo: true`. The first startup loads the catalog. The one-time upgrade keeps existing article IDs, edits and approval flags and adds missing examples. Later restarts keep SQLite changes.

**Updating the catalog**

1. Review the wording and approval flag. Give new articles an unused ID and version 1. Increase the version for every change, including withdrawal. To withdraw an article set `approved` to `false`. Omitting an article from an import leaves it unchanged.
2. From the repository root run `flask --app app import-articles`. To import a subset, use `flask --app app import-articles --source updates.json` with a JSON list. Identical records are skipped. A malformed record, duplicate ID, downgrade or changed record without a higher version rejects the whole batch.
3. Sign in as the administrator, open **Knowledge base** and select **Rebuild article index** to force a fresh encoding. The result shows the number of approved articles indexed in that worker. This action reads SQLite and cannot import files or grant approval.

An administrator can also add, edit, approve and withdraw single articles on the page **Knowledge base**. Each edit is saved as a new version and recorded in the audit log. The low-risk list in `baseline_rules.json` names exact versions. An edited article therefore goes to human review, and the AI recovery check is refused, until the team has checked the new version and updated the list. The page asks for confirmation before such an edit.

Workers compare approved SQLite rows with their cached snapshot on each retrieval. A change triggers a refresh before matching. If encoding fails, times out or produces no qualifying match, the demo tries the deterministic rules. A single eligible rule can suggest an approved article with a null similarity. Otherwise the ticket enters the [review queue](09_human_oversight.md). While the AI is paused, only the rules are used.

## Desk API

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

## AI, review and administration endpoints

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

## Update dependencies

`requirements.txt` and `requirements-test.txt` contain fixed versions of all packages. Edit the `.in` files and create them again with [uv](https://docs.astral.sh/uv/):

```bash
uv pip compile requirements.in --universal --python-version 3.12 --no-header -o requirements.txt
uv pip compile requirements-test.in --universal --python-version 3.12 --no-header -o requirements-test.txt
```
