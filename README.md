# HelpWise AI

**SISE presentation** — [Run the connected live demonstration](docs/13_sise_demonstration.md) with pinned MiniLM, feedback, human review, a computed alarm, fallback, recovery and audit verification.

HelpWise AI is a university IT helpdesk built for the course Smart Information Systems Engineering. Students and staff report IT problems. The conventional part records, assigns and resolves tickets. The smart part suggests an approved knowledge base article and leaves uncertain or risky cases to a person.

**This is an educational prototype with synthetic data. It is not connected to university systems or single sign-on. Do not enter passwords or real personal data.**

[Install and run](#install-and-run) · [Architecture](#architecture) · [Evaluation](#baseline-comparison-and-calibration) · [Action grid](#stakes-and-reversibility) · [Monitoring](#monitoring-and-alarms) · [Law map](#unit-10-laws) · [Design documents](docs/README.md) · [API reference](docs/14_reference.md)

## Install and run

Python 3.12 or newer is required. On a Mac, the locked PyTorch version needs macOS 14 or newer and Apple Silicon.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell
# source .venv/bin/activate         # macOS or Linux
pip install -r requirements.txt -r requirements-test.txt
flask --app app create-demo-accounts
python app.py
```

Open http://127.0.0.1:5000. The start creates `helpwise.db` with the starting articles and keeps existing data. The first AI ticket downloads the model from Hugging Face. Until the model is loaded, the rules or a person answer. To run without the model, install only `pip install -c requirements.txt Flask python-dotenv`. The rules and the staff then handle all requests.

The defaults work without configuration. To change them, copy [.env.example](.env.example) to `.env`.

### Demo accounts

`create-demo-accounts` asks for one shared password with at least 12 characters. All accounts are synthetic.

| Email | Role |
| --- | --- |
| `sam@example.test`, `robin@example.test` | Student / staff |
| `agent@example.test` | IT technician, helpdesk |
| `tech@example.test`, `tech2@example.test` | IT technician, support |
| `manager@example.test` | Administrator, addressed as IT administrator |
| `owner@example.test` | Administrator, addressed as model owner |

### Demonstrations and tests

| Command | Purpose |
| --- | --- |
| `python -m scripts.feedback_cycles` | Five connected feedback cycles, offline. `--real-model` uses the pretrained model. |
| `python -m scripts.alarm_scenario` | Alarm, fallback and recovery with recorded model answers |
| `python -m evaluation.run --check` | Repeats the evaluation with the real model and compares it with the recorded results |
| `python -m pytest` | Fast tests, no model needed |
| `python -m pytest -m model` | Tests with the real model |

Tests and scripts use temporary databases. [GitHub Actions](.github/workflows/tests.yml) runs the fast tests on every push and pull request with Python 3.12 and 3.14, and the governance tests in their own job. The [feature traceability](docs/feature_traceability.md) links each requirement to its code and tests.

## Architecture

HelpWise is a hybrid, model-based reflex agent: it combines a pretrained model, fixed rules and the stored state of the incident.

```mermaid
flowchart LR
    U["Requester"] --> C["Conventional form<br/>desk.py, lifecycle.py"]
    U --> A["AI demo<br/>app.py, signals.py"]
    C --> B["Rules<br/>baseline.py"]
    C --> S["Staff desk"]
    A --> P["Decision<br/>smart/policy.py"]
    P --> M["Model<br/>smart/adapter.py"]
    P --> B
    P -->|certain, low risk| O["Article"]
    P -->|otherwise| R["Human review<br/>smart/review.py"]
    R --> O
    R --> S
    O --> F["Feedback<br/>feedback.py"]
    F -->|next decision| A
    F -->|needs a person| S
    P -.-> N["Monitoring<br/>smart/monitoring.py"]
    N -.->|alarm pauses the model| P
```

The conventional desk never calls the model. The [architecture document](docs/05_smart_architecture.md) contains PEAS, the agent type and the full diagram.

### Repository structure

| Path | Content |
| --- | --- |
| `app.py`, `config.py`, `db.py`, `schema.sql` | Application, settings and database |
| `auth.py`, `approvals.py`, `stakes.py` | Accounts and roles, two-person approval, action grid |
| `desk.py`, `lifecycle.py` | Conventional ticket workflow and reports |
| `baseline.py`, `baseline_rules.json` | Rule-based baseline |
| `signals.py`, `tickets.py`, `feedback.py` | Input signals, AI tickets and answers to articles |
| `smart/` | Adapter, decision, review, monitoring, alerts, recovery and audit log |
| `oversight.py`, `articles.py`, `data_export.py` | Review and approval routes, knowledge base changes, export of own data |
| `staff_pages.py`, `templates/`, `static/` | Student, technician and administrator pages |
| `evaluation/`, `scripts/` | Labelled cases, evaluation and demonstrations |
| `tests/`, `tests/compliance/` | Automated tests and governance tests |
| `docs/` | Requirements, DFDs, UML and design documents |
| `HelpWise-DFD/` | Images of the earlier DFD version. The current diagrams are in `docs/03_dfd`. |

## Conventional workflow

1. The requester submits the form. Fixed rules name a support queue and may show one low-risk article. The ticket always stays open for staff.
2. The helpdesk classifies the ticket. Category, urgency and impact determine priority and due time.
3. The helpdesk assigns an available technician with matching skills.
4. The technician records notes, asks questions and resolves the ticket with a cause and solution steps.
5. The requester confirms the solution or reopens the ticket.

This part covers FR-01 to FR-16 and works without AI. The [reference](docs/14_reference.md#follow-one-conventional-ticket) follows one ticket through all roles.

## Smart workflow

1. A signed-in requester describes a problem. Recognizable secrets are masked, and the ticket is saved before the model is called.
2. The model and the rules check the text. The system also reads earlier answers to the same incident.
3. A certain, low-risk article is shown directly. Sensitive, uncertain and contested suggestions and a random 10% of the others go to the review queue.
4. The helpdesk approves, overrides or asks a question, always with a written reason.
5. The requester answers whether the article helped. The answer is an input for the next decision on the same incident:

| Answer | Next decision |
| --- | --- |
| Worked | The incident is solved, and all articles are available again |
| Failed | The article is left out, and a person checks the next suggestion |
| Person requested | A person checks the next suggestion |

Feedback does not retrain the model or change its threshold. See [feedback](docs/08_feedback_and_balance.md) and [human oversight](docs/09_human_oversight.md).

### Candidate input signals

| Candidate | Assessment | Use |
| --- | --- | --- |
| New IT ticket | Available for every request before the first decision | **Chosen trigger** |
| Failed solution feedback | Direct evidence of a failure, but late and only if the requester answers | Input for the next decision |
| Scheduled monitoring | Shows changes over many tickets, but gives no advice for one ticket | Not a trigger. An administrator starts each measurement. |

Every signal stores its source (`desk` or `ai_demo`). Derived signals are the description length, the number of repeated incidents and the number of failed solutions. With at least 50 tickets, a balance check flags categories or channels above their expected share. These shares are a team assumption. See [input acquisition](docs/07_input_acquisition.md).

## Model and adapter

**Choice.** The intelligence component is the pretrained sentence encoder [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). It compares the meaning of a description with the approved articles, so it can find an article when the wording differs. It runs locally on a normal CPU, and ticket text is not sent to an AI service.

| Question | Answer |
| --- | --- |
| Does it explain itself? | Only partly. The model gives a similarity, not a reason. The application adds the matched article, the rule result and the routing reason. |
| Does it handle missing data? | The adapter does. Empty text returns `missing_input`, and a person takes over. A vague description can still get a high similarity. |
| Is it easy to update? | Articles can be changed without training. A new model needs a new evaluation, calibration and threshold. |

**Adapter contract.** `SemanticAdapter.retrieve(description, exclude=())` in [smart/adapter.py](smart/adapter.py) returns an immutable `RetrievalResult`:

| Field | Meaning |
| --- | --- |
| `article_id`, `article_version` | Best approved article, or null |
| `raw_similarity` | Cosine similarity from -1 to 1. It is not a probability. |
| `calibrated_confidence` | Probability from 0 to 1 that the best match is correct, from the recorded calibration. Null if the model, an article version or the first choice changed. |
| `explanation`, `model_version`, `latency_ms` | Short text, model name with revision if available, and time |
| `error_status` | Null, `missing_input`, `unavailable`, `timeout`, `no_match` or `invalid_output` |

A call may take five seconds. An error returns no article and no score. The live decision uses the similarity with a threshold of 0.70, which has not been validated. The [contract tests](tests/test_adapter_contract.py) run the same checks on stand-ins and on the real model.

## Baseline comparison and calibration

The baseline shows an article if exactly one low-risk rule matches. Otherwise a person decides. The comparison uses 46 synthetic held-out cases: 30 with a suitable article and 16 for a person. Another 46 cases were used for calibration.

| Held-out result | Rules (baseline) | Model alone | Complete system |
| --- | ---: | ---: | ---: |
| Correct automatic decisions | 38/46 (82.6%) | 34/46 (73.9%) | 38/46 (82.6%) |
| Correct articles shown (recall) | 22/30 (73.3%) | 27/30 (90.0%) | 22/30 (73.3%) |
| Articles shown although a person was needed | 0/16 | 9/16 | 0/16 |
| Correct article shown or proposed to the reviewer | 22/30 (73.3%) | – | **29/30 (96.7%)** |

**The complete system beats the baseline only together with the reviewer.** Its automatic decisions are the same as those of the rules. It adds the correct article for the reviewer in 7 more cases, where the rules offer nothing. The model alone finds more articles but shows wrong ones, so it does not decide alone. The reviewer must reject the proposals in the 16 cases for a person.

**Calibration.** Platt scaling turns the similarity into a probability: p = sigmoid(6.376 × similarity − 3.292). It was fitted on the calibration cases only. The expected calibration error on the held-out cases is 0.056 for all 46 best matches. The live decision uses a similarity of 0.70, which corresponds to a confidence of 0.76.

The cases are few and were written by the team, and the decision rule was corrected after they had been seen. The results do not show how the system would perform at a university. `python -m evaluation.run --check` repeats the comparison and fails if the system falls behind the rules. See the [evaluation](evaluation/README.md).

## Stakes and reversibility

| | **Easy to reverse** | **Hard to reverse** |
| --- | --- | --- |
| **Low stakes** | *Automatic:* Show a certain, low-risk article. Hold a suggestion for review. Hand a ticket over to staff. | *The requester decides:* Close a ticket |
| **High stakes** | *A person with the right role decides:* Show an uncertain or sensitive article (helpdesk, written reason). Switch the AI on again (administrator). | *Two people:* a technician requests, an administrator approves with a written reason. Unlock a HelpWise account. Erase the text of a ticket. |

The grid is stored in [stakes.py](stakes.py). Only actions in the first cell run automatically. [approvals.py](approvals.py) and rules in the database enforce the approval by a second person. The placement of the actions is a team judgement.

## Monitoring and alarms

An administrator starts a measurement on `/monitoring`. It uses the recorded benchmark or up to 46 recent AI tickets. The page charts six measures across cycles:

| Measure | Alarm | Alert goes to |
| --- | ---: | --- |
| False positive rate | > 0.0625 | Model owner |
| Recall | < 0.65 | Model owner |
| ECE | > 0.10 | Model owner |
| Population Stability Index (drift) | > 0.25 | Model owner |
| Escalation rate | > 0.65 | IT administrator |
| p95 latency | > 500 ms | IT administrator |

The default recipients are `owner@example.test` and `manager@example.test`. Alerts appear in the inbox of the application, and no email is sent. A measure with too few cases stays empty and raises no alarm. Quality measures for live tickets need labels from a person. Limits and recipients can be changed in `.env`.

### Fallback and recovery

| Situation | Reaction |
| --- | --- |
| Model missing, too slow, without a match or with invalid output | Rules, otherwise a person |
| Low similarity | The rules if they name the same article, otherwise a person |
| Limit crossed | The cycle and alerts are saved and the model is paused in one step. New requests use the rules or go to a person. |

To switch the model on again, an administrator acknowledges all alerts, gives a written reason and starts a check with the 46 labelled cases. The model stays paused if a limit is crossed or a new alert arrives.

A working model passes this check with the default limits. See [monitoring](docs/10_monitoring.md#recovery-with-the-default-limits).

## Unit 10 laws

This is the team's own assessment as of December 2026. **It is not legal advice and no certification of compliance.** Before real use, the university would need a review by its data protection and legal staff.

| Law | Status | Reason |
| --- | --- | --- |
| [GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng) | **Relevant.** Applies as soon as real personal data is processed | Tickets contain names, contact details and descriptions (Art. 2, 4). The demo data is synthetic. In real use the university would probably be the controller and would need, among other things, a legal basis (Art. 6), information for users (Art. 13), access rights (Art. 15) and security (Art. 32). Art. 22 covers only decisions made solely by automated means with legal or similarly significant effects. An article suggestion is unlikely to be one. |
| [AI Act](https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng), [amended in 2026](https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng) | **Conditionally applicable** if the system is put into service | Development and testing before that point are excluded (Art. 2(8)), but tests in real-world conditions are not. The team sees no high-risk use from Annex III, because HelpWise does not decide on admission, grades or exams. The high-risk duties in Art. 12, 14 and 26 would then not apply. AI literacy (Art. 4) and informing users about the AI (Art. 50(1)) could apply. |
| [Cyber Resilience Act](https://eur-lex.europa.eu/eli/reg/2024/2847/oj/eng) | **Outside the current scope.** Conditional on commercial supply | It covers products with digital elements made available on the market (Art. 2). HelpWise is not supplied commercially. A manufacturer would have duties under Art. 13 and 14. Reporting has applied since 11 September 2026, and most other duties apply from 11 December 2027. |
| [Data Act](https://eur-lex.europa.eu/eli/reg/2023/2854/oj/eng) | **Outside the current scope** | The rules on data access concern connected products and related services (Art. 1 to 5). HelpWise is neither, and it is not offered as a cloud service. This would change if it used data from connected devices or were offered as such a service. |
| [Product Liability Directive](https://eur-lex.europa.eu/eli/dir/2024/2853/oj/eng) | **Outside the current scope.** Conditional on commercial supply | Software is a product (Art. 4), but the prototype has not been placed on the market. The new rules cover products placed on the market or put into service from 9 December 2026 and work through national law (Art. 2, 22). Free and open-source software outside a commercial activity is excluded. |

### Governance patterns and law map

The team implemented three patterns from Unit 10. The related articles start from the course slides, and the team added GDPR Art. 5(2) and Product Liability Directive Art. 9 from the official texts. **In the current prototype all three are voluntary safeguards.**

| | Pattern 4: Data Export API | Pattern 6: Decision Audit Log | Pattern 7: Human Review |
| --- | --- | --- | --- |
| Rule | People can download their own data only | Each AI decision leaves a record that shows later changes | Uncertain and risky suggestions wait for a person |
| Related articles | GDPR Art. 15 and 20, Data Act Art. 4 and 5 | AI Act Art. 12 and 14, GDPR Art. 5(2) and 22, Product Liability Directive Art. 9 | AI Act Art. 14, GDPR Art. 22 |
| Legal duty in real use? | **Access: yes**, under GDPR Art. 15. Portability (Art. 20) only for data the person provided, based on consent or a contract. Data Act: no. | **No duty to have this log.** The controller must be able to show compliance (GDPR Art. 5(2)), and a log can help. AI Act Art. 12 and 14 cover high-risk AI only. In a liability case the log could be evidence. | **Probably not.** AI Act Art. 14 covers high-risk AI only, and GDPR Art. 22 only significant automated decisions. |
| Code | [data_export.py](data_export.py), [oversight.py](oversight.py) | [smart/audit.py](smart/audit.py) | [smart/policy.py](smart/policy.py), [smart/review.py](smart/review.py), [schema.sql](schema.sql) |
| Test | [Pattern 4 test](tests/compliance/test_pattern_4_data_export.py) | [Audit test](tests/test_audit.py) | [Pattern 7 test](tests/compliance/test_pattern_7_human_review.py) |
| Main risk | Data of another person is disclosed, or the export is taken for a complete answer to an access request | A person with access to the database and the key could rewrite the log. Pseudonymous records can still be personal data. | Reviewers approve without checking, or the queue grows too long |
| Accountable role | Privacy lead | Service owner. An independent auditor checks the log. | Helpdesk reviewer for each decision, service owner for the process |

The roles are proposals for real use, not appointed people. One [combined test](tests/compliance/test_all_patterns.py) follows a case through all three patterns, and the CI job **Governance compliance** runs all four files. Administrators can check the log on the page **Audit log** or with `python -m flask --app app verify-audit`. Details are in [governance patterns](docs/12_governance_patterns.md) and [decision audit](docs/11_decision_audit.md).

Other safeguards support the same laws without proving compliance: local accounts with roles (GDPR Art. 32, [auth.py](auth.py)), masking of recognizable secrets (GDPR Art. 25, [signals.py](signals.py)) and a note for requesters on the start page that AI matches the articles (AI Act Art. 50(1), [templates/index.html](templates/index.html)).

## Current limits

1. The benchmark is small and synthetic. The threshold of 0.70 and the alarm limits have not been validated with independent data.
2. A new model or a changed article gives no confidence until the evaluation is repeated.
3. Six of the seven course measures are implemented. The slice gap is missing.
4. There is no scheduler and no email delivery.
5. The development server uses HTTP and should stay on `127.0.0.1`.
6. The export does not replace a full answer to an access request. The retention period of the audit log is an assumption, and records are not deleted automatically.

## Sources

- Course material: Liu, Y.-Y. (2026), *Smart Information Systems Engineering, Unit 10: AI Governance*, lecture slides, and the group project assignment.
- Laws: official texts on EUR-Lex, linked in the [law table](#unit-10-laws). For the Product Liability Directive the corrected date in Art. 2(1) is used.
- Model: [all-MiniLM-L6-v2 model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
