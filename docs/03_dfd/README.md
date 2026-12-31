# Data flow diagrams

[Feature map](../feature_traceability.md) · [UML](../04_uml/README.md) · [Schema](../../schema.sql)

The boundary is the HelpWise application and its local SQLite database. [Context process 0](01_context.svg) exchanges data with people. [Level 0](02_level_0.svg) splits that process into five parents. Each parent has a child diagram below. Read inputs from the left and outputs to the right. Repeated actor or store symbols name the same endpoint. A slash separates named flows bundled on a parent arrow. A vertical arrow transfers data between child processes. Row order alone implies no transfer.

| Parent | Child diagram | Scope |
|---|---|---|
| 1.0 | [Access and intake](03_child_1.svg) | 1.1 authenticates any local account. 1.2–1.3 accept public full forms and run deterministic rules. 1.4 scopes history to the owner. |
| 2.0 | [Desk work](04_child_2.svg) | 2.1–2.2 filter and classify in one staff decision. 2.3 assigns, 2.4 records work, 2.5 exchanges questions and replies, 2.6 maintains setup. |
| 3.0 | [Resolution and reporting](05_child_3.svg) | 3.1 records a technician fix, 3.2 confirms or reopens it, 3.3 aggregates desk outcomes. |
| 4.0 | [Assistance](06_child_4.svg) | 4.1 records demo input, 4.2 assesses release, 4.3 handles review, 4.4 accepts article feedback for either form. Handover updates D1 for 2.1. |
| 5.0 | [Monitoring and governance](07_child_5.svg) | 5.1 measures and manages alerts, 5.2 checks recovery, 5.3 controls protected actions, 5.4 exports personal records, 5.5 edits the catalogue, 5.6 verifies evidence. |

The conventional path uses 1.0–3.0 without semantic retrieval. Local access, catalogue, article feedback and applicable governance controls are shared. “Requester” includes a visitor for full-form intake only. “Any account holder” represents all four roles for session and export operations. Notices represent outbox records, including intended recipients. The model runs inside the boundary. Rules, benchmark fixtures and reference weights are application resources. These logical DFDs omit deployment, CLI provisioning and individual SQL queries.

## Data elements of the real form

The diagrams start from the public [ticket form of the University of Göttingen](https://www.uni-goettingen.de/en/support/662190.html) (source G in the [requirements](../02_requirements.md#1-sources), last compared on 31 December 2026).

| Field on the form | Mandatory there | Data element in HelpWise | First used by | Store |
|---|---|---|---|---|
| Name | Yes | `name` | 1.2 | D2, copy in D1 |
| Institute / Department / Organization | No | `department` | 1.2 | D2, copy in D1 |
| email | Yes | `email` | 1.2 | D2, reference in D1 |
| Phone | No | `phone` | 1.2 | D2, copy in D1 |
| Betreff (subject) | No | `subject` | 1.2 | D1 |
| Your request | Not marked | `description`, required in HelpWise | 1.2 | D1 |
| Gerätenummer / RIN | No | `device_number` | 1.2 | D1 |
| Screenshots, sent as a reply by email | No | `attachment` of a reply | 2.5 | D5 |
| Privacy policy accepted by sending | By sending | Not implemented | – | – |

Ticket ID, time, status, category, priority, technician and solution are added while the ticket is handled.

## Store dictionary

| Store | Current SQLite tables |
|---|---|
| D1 | tickets |
| D2 | requesters |
| D3 | categories, priority_rules |
| D4 | technicians, skills |
| D5 | history, attachments, outbox |
| D6 | signals, recommendations, feedback |
| D7 | reviews, review_decisions, action_requests |
| D8 | articles |
| D9 | prediction_log, monitoring_cycles, alerts, alert_events, recoveries |
| D10 | settings |
| D11 | decision_audit |
| D12 | accounts, export_requests |

## Balance check

Run `python docs/03_dfd/generate.py` from the repository root. [The generator](generate.py) derives parent boundaries from child flows. It compares direction, endpoint, label and repetition count across each boundary. The context comparison excludes internal stores. For example, 4.1 passes the ticket ID and redacted text to 4.2 inside 4.0, while the requester’s description crosses both 4.0 and 0. Checks also cover nonempty inputs and outputs, named internal links, endpoints, paired reads and writes and SVG parsing. Balance checks cannot establish whether a label describes the code accurately. Use the [feature map](../feature_traceability.md) to inspect that separately.
