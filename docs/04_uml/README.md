# UML models

[Actor diagram](01_use_case.svg) · [28 use case narratives](use_case_narratives.md) · [Feature traceability](../feature_traceability.md) · [DFD store dictionary](../03_dfd/README.md)

The diagram groups associations by actor. Any account holder covers requester, helpdesk agent, technician and administrator. Anyone can submit the full form. Blue indicates conventional operations and access. Green covers assistance and governance. The model is an internal component. UC-18 derives metadata when an article is shown and UC-24 applies earlier incident feedback during UC-20. Neither is a separate user command. UC-02 is the error path of UC-01 and UC-03 its successful receipt.

## Sequence diagrams

| View | Boundary and exception paths | Source |
|---|---|---|
| [SD-1 Local sign-in](02_sequence_login.svg) | Unknown, locked and wrong-password cases share a response. Only eligible failures increment the counter. | [PlantUML](02_sequence_login.puml) |
| [SD-2 Full form](03_sequence_ticket_submission.svg) | Field correction, rules, rollback and local notification failure. | [PlantUML](03_sequence_ticket_submission.puml) |
| [SD-3 Category and assignment](04_sequence_category_suggestion.svg) | Optional article link, handover, missing rule, absent candidates and stale selection. Desk classification requires staff inputs. | [PlantUML](04_sequence_category_suggestion.puml) |
| [SD-4 Recommendation](05_sequence_article_recommendation.svg) | Pending review survives inference failure. Rule substitution, release checks, reviewer questions, overrides and handover. A late decision cannot reclaim a ticket. | [PlantUML](05_sequence_article_recommendation.puml) |
| [SD-5 Outcomes](06_sequence_resolution_feedback.svg) | Article answers, desk clarification and separate technician confirmation. A demo resolved by an article has no desk confirmation step. | [PlantUML](06_sequence_resolution_feedback.puml) |
| [SD-6 Alarms and recovery](08_sequence_alarm_recovery.svg) | Unchanged mode on a clean cycle, rules while paused, readiness checks and recovery failures. | [PlantUML](08_sequence_alarm_recovery.puml) |

## Class model

[View the class diagram](07_class.svg) · [PlantUML source](07_class.puml) · [SQLite schema](../../schema.sql)

Each class names a table with selected fields. Lines represent declared foreign keys. Read the number beside a class as the number of its rows allowed per row at the opposite end. A nullable foreign key allows zero or one parent. A unique child key limits the parent to one such child.

| Relationship | Why the bounds matter |
|---|---|
| Requester, category and technician to ticket | Each ticket has 0..1 of each. A demo can have only a demo owner. Each referenced row can serve 0..* tickets. |
| Category to rules, category and technician to skills | Each rule has one category. A category can have zero rules. Each skill joins one technician and one category. The technician form requires at least one skill even though the schema permits zero. |
| Ticket to history, outbox, signals and action requests | Each child belongs to one ticket. A ticket can have many. One history row can have at most one attachment and one linked signal. Only the submission subset of signals is unique per ticket. |
| Ticket to prediction, recommendation, feedback and review | Each table permits 0..1 row per ticket. A review can have many decisions including questions. An automatically released article removes the placeholder review. |
| Feedback to signal and recommendation | Each answer requires one unique signal and allows one optional unique recommendation. A person can be requested before an article is shown. |
| Cycle to alerts and recovery | A cycle can have many alerts and at most one recovery. Alert cycle IDs allow null for older records. Each alert event has one alert. |
| Account to export requests | Each logged export belongs to one account. The account can have many attempts. |

Account matching by email, article IDs and versions in recommendations, and pseudonymous links in audit payloads are application relationships. They are deliberately distinct from declared foreign keys. Settings and audit records stand alone. [Governance](../12_governance_patterns.md) describes verification.

## Rebuild

Run `python docs/04_uml/generate_use_case.py` and `java -jar plantuml.jar -charset UTF-8 -tsvg "docs/04_uml/*.puml"` from the repository root with PlantUML 1.2025.4 and its default Graphviz layout. Inspect output for rendering errors as well as checking the exit code.
