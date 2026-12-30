# HelpWise AI smart architecture

## What makes the conventional helpdesk non-smart?

The [conventional helpdesk](03_dfd/README.md) validates forms, stores tickets, filters queues and applies priority rules. It can calculate a due time once an agent supplies urgency and impact. It cannot infer those facts from a description. Staff interpret symptoms, select categories, search for instructions and investigate failed fixes. Recording a reopened ticket changes its status but does not improve future decisions.

For example, a student might write “I can reach the library database on campus but not from home.” Semantic retrieval can surface an approved remote-access guide even when the student omits “VPN”. That resemblance alone cannot establish the cause, the student's access rights or the urgency of the case.

## Agent choice and implementation evidence

The proposed agent is **hybrid and goal-oriented, with supervised adaptation between evaluation cycles**. Its goal is to help the requester resolve the issue while preserving a route to staff when evidence is insufficient. It chooses among suggesting an approved article, offering a category for triage and deferring to a person. A higher similarity score is useful only when the proposed action also satisfies the service rules.

The [Flask prototype](../app.py) implements a narrower, reactive version of this design.

| Function | Current behaviour | Proposed extension |
| --- | --- | --- |
| `rebuild_index`, `retrieve` | Encode approved article category, title and content with all-MiniLM-L6-v2. Rank by dot product against the normalised description embedding. | Keep semantic article retrieval. Use separately labelled examples for category suggestions. |
| `create_ticket`, `decide`, `degraded` | A best match scoring at least 0.70 yields `solution_suggested`. A weak or missing match, disabled model or retrieval exception yields `escalated`. Category is fixed to VPN. | Save the open ticket first, enforce a time limit and provide manual handling with optional keyword hints. |
| `feedback.submit` | Helpful feedback sets `resolved`. Failed feedback or a request for a person hands the ticket to the staff desk. No answer changes the model or index. | Separate article feedback from confirmation of closure. Review corrections and reopened cases before changing examples or thresholds. |
| `evaluate_demo`, `evaluate_tickets`, `recover` | [Measured cycles](10_monitoring.md) check recorded benchmark predictions and recent ticket outcomes separately. An alarm pauses the AI. Recovery needs an administrator and passed checks. | Schedule the cycles. |

A keyword-only agent can miss paraphrases. Retrieval alone always ranks an available candidate, even for an unrelated request. Rules let the system abstain. The proposed agent uses ticket state, outcomes and service health to choose its next action. It needs no general-purpose planner or autonomous model retraining. The current threshold is illustrative and a cosine similarity of 0.70 does not mean 70% probability of success.

## PEAS specification

| Element | Definition for HelpWise |
| --- | --- |
| **Performance measures** | Correct category suggestions, relevant articles, few incorrect confident decisions, timely responses and reliable handoff. Track escalation and feedback coverage alongside resolution time and reopened cases. |
| **Environment** | Students and staff, helpdesk agents, technicians, IT managers, university services, the Flask application, SQLite ticket history, approved articles and changing support demand. |
| **Actuators** | Display an article or category suggestion, route a case for review, record a decision, notify staff, suspend recommendations and activate an approved update. The conventional service controls ticket changes. |
| **Sensors** | Validated ticket text and trigger source, approved articles, labelled examples, staff corrections, requester outcomes, reopen events, model availability, elapsed inference time and measured cycle results. Exclude contact fields from model inputs. |

### Measuring performance

For each cycle, use labelled synthetic or properly anonymised cases held apart from examples used to tune the system. Report sample sizes and missing results. The following are proposed measurements, with no performance claims based on the demo dashboard.

- **Decision quality.** For each category, divide correct suggestions by all labelled cases of that category, including abstentions in the denominator. For article relevance, divide acceptable top suggestions by reviewed suggestions. Report incorrect confident decisions as a fraction of labelled confident decisions.
- **Reliability and drift.** Compute expected calibration error from the sample-weighted gaps between calibrated category probabilities and observed correctness in each bin. Leave it unavailable until probability estimates exist. Compare category shares against a fixed reference distribution using the population stability index (PSI). Check labelled examples separately for category imbalance.
- **Service outcomes.** Divide escalated tickets by eligible tickets and answered recommendations by issued recommendations. Record the 95th percentile of inference latency. Use FR-16 for median resolution time and overdue and reopened counts. Missing feedback leaves the outcome unknown. A lower escalation rate alone cannot establish improvement.

## Task environment

| Property | Reason |
| --- | --- |
| Partially observable | Ticket text omits device state, service outages and sometimes the outcome. |
| Stochastic | The same advice may succeed on one device and fail on another, even with deterministic ranking. |
| Sequential | A suggestion affects later feedback, staff intervention and possible reopening. Reviewed outcomes can affect later cycles. |
| Dynamic | Services, queues and approved instructions may change while a ticket is open. |
| Mixed discrete and continuous | Categories, actions and statuses are discrete. Embeddings, similarities and elapsed times are continuous quantities. |
| Multi-agent, mainly cooperative | Requesters, technicians and managers contribute different information and make independent decisions toward resolution. |
| Partly known | Workflow rules are specified. The relationship between reported symptoms and successful remedies must be evaluated empirically. |

## Proposed agent loop

The diagram follows the [UML sequences](04_uml/README.md) for submission, category suggestion, article recommendation and confirmation. Category and article decisions are independent. A category match cannot authorise an article. Solid arrows show ticket handling. Dotted arrows show review, evaluation and changes affecting later decisions.

```mermaid
flowchart TD
    U["Requester submits form"] --> W["app.py · validate request"]
    W -->|Invalid| E["Return field errors"]
    E --> U
    W -->|Valid| T["tickets.py · save open ticket"]
    T --> G{"policy.py · assistance enabled?"}
    G -->|Yes| I["retrieval.py · compare text with articles and labelled examples"]
    G -->|No| B["fallback.py · keyword hint if available, otherwise manual queue"]
    I -->|Timeout or failure| B
    I -->|Candidates and scores| P["policy.py · check each candidate and record decision"]
    P -->|Approved article above or at threshold| A["app.py · show article and ticket ID"]
    P -->|No suitable article| H["tickets.py · staff triage and investigation"]
    P -->|Category suggestion or uncertainty| C["review.py · staff confirm or correct category"]
    B --> H
    C -->|Category for pending work| H
    A --> F{"tickets.py · requester feedback"}
    F -->|Failed or still open| H
    F -->|Helpful| R["tickets.py · record resolution and request confirmation"]
    H -->|Technician supplies cause and steps| R
    R -->|Solved| X["tickets.py · close ticket"]
    R -->|Unsolved| H
    C -.-> L["review.py · review corrections, feedback and reopens"]
    F -.-> L
    R -.-> L
    P -.-> M["monitoring.py · evaluate outcomes and latency"]
    B -.-> M
    L -.->|Candidate update| M
    M -.->|Alarm| D["policy.py · disable assistance and notify manager"]
    D -.-> B
    M -.->|Passing checks| V{"review.py · manager approval?"}
    V -.->|Approved update or recovery| G
    V -.->|Rejected, retain current settings| L
```

**Open decision.** The [requirements](02_requirements.md) leave automatic category saving undecided. The UML assumes automatic saving for confident suggestions and flags the missing correction path in G7. This design recommends keeping suggestions provisional until staff confirm or correct them. Low-confidence cases enter the review queue. Staff retain responsibility for urgency, impact, assignment and sensitive actions. The recommendation requires team agreement.

The proposed fallback works without embeddings. It can offer a keyword-based category hint, but an unmatched case still reaches staff. An unanswered article suggestion leaves the ticket open. The current prototype saves the ticket with a waiting review before retrieval.

## Proposed repository modules and traceability

All listed modules exist, but most contain only the prototype functions so far. The [README](../README.md#project-structure) describes their current content. The table gives the full planned responsibility, and paths are relative to the repository root. The diagram uses filenames for readability. Store identifiers follow the [class model](04_uml/07_class.puml).

| Path | Planned responsibility and current starting point | Trace |
| --- | --- | --- |
| `app.py` | Keep Flask routes, session checks, input validation and responses. Delegate business decisions to the other modules. | UC-01, UC-02, UC-17, UC-20 |
| `config.py` | Read settings from environment variables or a local `.env` file. | Shared configuration |
| `auth.py` | Hold local accounts, password hashes, sessions and the access check for every route. There is no connection to a university sign-in service. | UC-17, SEC-01–SEC-04 |
| `db.py` | Provide SQLite access for D1–D11, articles and recommendations. Load initial articles from `knowledge_base.json`. | Shared persistence |
| `tickets.py` | Own registration, tracking, triage, assignment, work history, resolution, feedback, reference data and conventional reports. The lifecycle is in `lifecycle.py` and `desk.py`. | FR-01–FR-16, D1–D5 |
| `smart/retrieval.py` | Hold `load_model`, `rebuild_index` and `retrieve`. Keep article and category candidates separate and return scores without changing tickets. | SR-02, SR-05, UC-18, UC-20, D8 |
| `smart/policy.py`, `smart/audit.py` | Check thresholds and service mode, enforce timeout and choose between showing an article and [human review](09_human_oversight.md). The [decision audit log](11_decision_audit.md) records proposals, committed routes and safety actions. | SR-01, SR-04, SR-10–SR-12, D6, D10, D11 |
| `baseline.py`, `baseline_rules.json` | Choose an approved article or a support queue with fixed rules, without the model. See the [baseline](06_baseline.md). | SR-03, UC-01 |
| `feedback.py` | Save the answer to a recommended article as an input event and carry out the next action. See [feedback and balance](08_feedback_and_balance.md). | SR-13, UC-20 |
| `smart/imbalance.py`, `input_reference.json` | Check whether new tickets are spread unevenly over categories and channels. | SR-14, UC-21 |
| `smart/fallback.py` | Supply deterministic keyword hints or an explicit manual handoff without loading the model. Today it holds the manual handoff. `smart/policy.py` uses the rules of `baseline.py` directly. | SR-03, UC-18 |
| `smart/review.py` | Record human decisions and completed reviews. Prepare example or threshold changes, record approvals and apply only authorised changes after evaluation. Today the review queue for articles exists. | SR-04, SR-07, SR-08, SR-11, UC-19, D7, D8, D11 |
| `data_export.py` | Give a person the own data and AI decisions as JSON. It never calls the model. | SEC-05, UC-26 |
| `smart/alerts.py`, `smart/recovery.py` | Keep the alert inbox. Run the checks before the AI is switched on again. | SR-10, SR-11, UC-22, UC-23 |
| `approvals.py`, `oversight.py`, `stakes.py` | Say which actions may run automatically. Keep high-stakes actions pending until a second person approves them. Provide the routes for reviews and approvals. | SR-04, SR-15, UC-19, UC-25 |
| `smart/monitoring.py` | Compute cycle measures, check imbalance, evaluate alarm rules and supply dashboard data. Reuse the rule-checking approach of `metric_alarms`. Keep demo values outside evaluation. | SR-06, SR-09, SR-10, UC-21, D9 |

The **conventional service** owns ticket state. The **smart layer** returns suggestions, reasons and review requests. Both use `db.py` for persistence. Keeping model loading inside retrieval lets the conventional service accept and process requests when the model is unavailable.
