# HelpWise smart architecture

[Problem](01_problem_framing.md) · [Requirements](02_requirements.md) · [Feature traceability](feature_traceability.md)

## Agent type and boundary

HelpWise uses a **hybrid, model-based reflex agent**. The model-based part of this classification is its stored state. The same description can yield a different action after a failed article, a human request or a service alarm. A pretrained sentence encoder ranks approved articles. Explicit rules select a release or review based on that evidence and state. There is no search over future plans, autonomous retraining or separate category predictor.

The conventional desk can store history, run fixed keyword rules and compute deadlines from staff inputs. Those functions work offline without embeddings. Semantic matching adds a way to find related wording. It also ranks weak matches, so the system needs a way to withhold advice. Reviewers choose guidance and technicians investigate desk cases.

## Not-smart traits of the conventional helpdesk

These traits come from the [conventional workflow](01_problem_framing.md#conventional-helpdesk) and its [rules](06_baseline.md).

| Not-smart trait | Example in the conventional part | Change in the smart part | What stays |
|---|---|---|---|
| Fixed keywords only | "Teams picks up silence" matches no rule | The model compares meaning, so article 12 is proposed | Stop rules for security and safety |
| No statement about certainty | A rule matches or it does not | Similarity and calibrated confidence decide between article and review | The person decides uncertain cases |
| No memory of outcomes | The form treats a repeated problem as new, unless its owner is signed in | A failed article is left out for the same incident, and a person checks the next one | Ticket history of the desk |
| No view of its own quality | Reports count tickets and times, but not wrong suggestions | Six measures with alarm limits | Reports FR-15 and FR-16 |
| No reaction to change | Rules stay the same when requests change | Drift and balance checks. An alarm pauses the model | Rules are the fallback |

## PEAS

| Element | Observable implementation |
|---|---|
| Performance | [Measures](10_monitoring.md) include article recall, false positive rate, calibration error where probabilities exist, escalation, similarity drift and p95 retrieval latency. Desk reports separately show volume, median resolution hours, overdue and reopened cases. |
| Environment | Requesters, helpdesk agents, support technicians, administrators, local accounts, changing article versions, SQLite tickets and the available model worker. External university systems are outside the control boundary. |
| Actuators | Show or withhold an article, open a review, hand a ticket to staff, store evidence, raise inbox alerts, pause semantic calls and restore them after an authorized check. People initiate protected actions. |
| Sensors | Validated redacted text, approved catalogue, rule matches, requester-scoped incident events, reviewer decisions, timing and failure status, pause state, independent labels and measured outcomes. Retrieval receives no structured contact fields. |

The task is partially observable because text omits device state. Outcomes are uncertain, even for deterministic matches. The task is sequential because feedback affects later decisions, dynamic because the catalogue and mode can change during inference, and cooperative because people supply evidence and decisions. Discrete actions and continuous scores coexist. Workflow rules are known while real-world success rates are unknown.

## Runtime path

```mermaid
flowchart TD
    D["desk.py · public full form"] --> L["lifecycle.py · register"]
    L --> B["baseline.py · keyword rules"]
    L --> H["lifecycle.py · open desk work"]
    A["app.py · signed-in demo"] --> T["tickets.py · save pending review"]
    T --> S["signals.py · incident state"]
    S --> P["smart/policy.py · assess"]
    P -->|enabled| R["smart/retrieval.py and smart/adapter.py"]
    R -->|match or failure| P
    P --> B
    B -->|rule evidence for demo| P
    T -->|no usable text| F["smart/fallback.py · manual handoff result"]
    P -->|hold| F
    F --> C["tickets.py · apply_decision"]
    P -->|proposed release| C
    C -->|pending| V["smart/review.py · agent decision"]
    V -->|send to desk| H
    V -->|release| I["tickets.py · show_article"]
    C -->|checks pass| I
    I --> O["feedback.py · article outcome"]
    L -->|optional rule article answer| O
    O -->|needs staff| H
    O -.-> S
    H -.->|staff fix outcome| S
    C -.-> M["smart/monitoring.py · cycle on request"]
    M -->|alarm| N["smart/alerts.py · inbox"]
    M -.->|pause| P
    N -->|acknowledged and manager requests check| G["smart/recovery.py"]
    G -.->|passed check| P
```

Arrows describe data dependencies. The policy calls retrieval and rules once per assessment. Returning results and recording feedback do not trigger a retry. Both paths validate before writing. A full-form rule decision never invokes semantic policy.

| Component | Responsibility and evidence |
|---|---|
| [app.py](../app.py), [auth.py](../auth.py), [desk.py](../desk.py), [staff_pages.py](../staff_pages.py) | Dispatch requests, enforce local identity and expose role-specific views. [config.py](../config.py) supplies settings. |
| [lifecycle.py](../lifecycle.py), [baseline.py](../baseline.py), [signals.py](../signals.py) | Register full-form tickets, apply [versioned rules](../baseline_rules.json), redact recognizable secrets and record [events](07_input_acquisition.md). Redaction cannot guarantee anonymous text. |
| [tickets.py](../tickets.py), [db.py](../db.py), [schema.sql](../schema.sql) | Commit the demo ticket, signal and placeholder review before the model call. Recheck pending state, catalogue version, pause, excluded articles and [stakes](../stakes.py) before automatic release. |
| [smart/retrieval.py](../smart/retrieval.py), [smart/adapter.py](../smart/adapter.py) | Load approved rows, refresh changed snapshots and rank normalized embeddings with all-MiniLM-L6-v2. Return an ID, version, raw similarity, calibrated probability and timing or a failure. Default wait is five seconds. |
| [smart/policy.py](../smart/policy.py), [smart/fallback.py](../smart/fallback.py) | Compare raw similarity to the configured cutoff (default 0.70). A paused or failed model permits eligible rule advice. A weak match requires review unless the rules name the same article on their own. The fallback helper constructs a hold result. |
| [oversight.py](../oversight.py), [smart/review.py](../smart/review.py), [feedback.py](../feedback.py) | Gate risky, contested, absent or sampled proposals. Record reasoned human choices and [incident feedback](08_feedback_and_balance.md). Handover clears the article-derived category. |
| [smart/monitoring.py](../smart/monitoring.py), [smart/measures.py](../smart/measures.py), [smart/imbalance.py](../smart/imbalance.py) | Separate manual benchmark replays and ticket snapshots from input mix checks. Only cycle alarms pause semantic calls. |
| [smart/alerts.py](../smart/alerts.py), [smart/recovery.py](../smart/recovery.py), [smart/audit.py](../smart/audit.py) | Route alarms, check recovery, record and verify decision evidence. [articles.py](../articles.py), [approvals.py](../approvals.py) and [data_export.py](../data_export.py) handle catalogue edits, two-person actions and exports. |
| [evaluation/run.py](../evaluation/run.py), [smart/calibration.py](../smart/calibration.py) | Fit and evaluate the calibration offline. The live adapter applies the recorded curve to the evaluated model revision and article versions, otherwise it gives no probability. The release cutoff still uses similarity. |

## Checking the agent

Follow [SD-4](04_uml/05_sequence_article_recommendation.svg) from receipt through review. Compare [fallback tests](../tests/test_fallback.py), [incident tests](../tests/test_feedback_loop.py) and [alarm tests](../tests/test_alarms.py). A model timeout, an adverse outcome and a service pause change different inputs to the same policy. The [offline benchmark](../evaluation/README.md) isolates retrieval from that policy.
