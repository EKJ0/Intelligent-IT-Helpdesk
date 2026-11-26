# HelpWise AI — SISE take-home starter

**Educational prototype, not suitable for production support use.**

## Install and run

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 . The first real AI request may download the pretrained model from Hugging Face. Internet access is needed for this first model fetch, unless it is already cached. If the model cannot load, tickets still enter the escalation queue rather than failing.

Run tests with `pytest -q`.

## Endpoint overview

- `POST /api/tickets` `{ "description": "..." }`: retrieves an article or safely escalates.
- `POST /api/tickets/<id>/feedback` `{ "outcome": "helpful" }` or `"failed"`: closes or escalates an existing suggested-solution ticket.
- `GET /api/dashboard`: ticket counts, simulated monitoring values, alarms.
- `POST /api/demo/evaluate`: loads SIX **synthetic** evaluation periods and activates safe degradation.
- `POST /api/demo/recover`: demonstration reset; intentionally **NOT** a valid production recovery or access-control mechanism.
- `GET /health`: app status.

## Important scope limitations

1. The demonstration monitoring values are **invented** for the homework chart, not measured prediction quality. For the final project, build a labeled evaluation set and calculate metrics from actual results.
2. There is no authentication or authorization; the admin demonstration routes must be protected before deployment.
3. The example only recommends an approved article. It does not implement validated probability calibration.
4. The feedback endpoint stores outcomes; it does not yet implement automatic re-ranking or technician-approved knowledge editing.
5. This is an initial coursework starter, not the complete 16-use-case final group project.
6. A similarity cutoff of 0.70 is illustrative and needs validation. The code does not imply that 0.70 means 70% correctness.
7. Review descriptions for sensitive information, redact passwords, and add audit logs before handling real users.

## Add next for the full project

- User and technician logins, RBAC, ticket assignment and status history.
- Admin review/approval for article updates; versioned vector index rebuild.
- Real labeled evaluation dataset, per-category drift alarms, minimum sample size.
- Calibrated reliability estimates or explicitly labeled similarity-only scores.
- Human-approved recovery requiring passing post-change evaluation.
- Automated integration tests and a pinned deployment environment.
