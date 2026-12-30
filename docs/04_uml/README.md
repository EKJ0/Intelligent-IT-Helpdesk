# HelpWise AI: UML models

These models describe the planned system. They are based on the [requirements](../02_requirements.md) and the data flow diagrams. The current Flask prototype implements only a small part of them.

| Model | File | Source |
| --- | --- | --- |
| Use case diagram | [01_use_case.svg](01_use_case.svg) | [generate_use_case.py](generate_use_case.py) |
| Use case narratives | [use_case_narratives.md](use_case_narratives.md) | |
| SD-1 Login | [02_sequence_login.svg](02_sequence_login.svg) | [puml](02_sequence_login.puml) |
| SD-2 Ticket submission | [03_sequence_ticket_submission.svg](03_sequence_ticket_submission.svg) | [puml](03_sequence_ticket_submission.puml) |
| SD-3 AI category suggestion with fallback | [04_sequence_category_suggestion.svg](04_sequence_category_suggestion.svg) | [puml](04_sequence_category_suggestion.puml) |
| SD-4 AI article recommendation with fallback | [05_sequence_article_recommendation.svg](05_sequence_article_recommendation.svg) | [puml](05_sequence_article_recommendation.puml) |
| SD-5 Ticket resolution with feedback | [06_sequence_resolution_feedback.svg](06_sequence_resolution_feedback.svg) | [puml](06_sequence_resolution_feedback.puml) |
| SD-6 Alarm, fallback and recovery | [08_sequence_alarm_recovery.svg](08_sequence_alarm_recovery.svg) | [puml](08_sequence_alarm_recovery.puml) |
| Class diagram | [07_class.svg](07_class.svg) | [puml](07_class.puml) |

Blue parts belong to the conventional system. Green parts are added by the smart system.

## Actors

| Actor in the UML models | Name in the DFDs and requirements |
| --- | --- |
| University student / staff | Requester |
| IT technician | General role for the two roles below |
| Helpdesk agent (is an IT technician) | Helpdesk agent |
| Support technician (is an IT technician) | Support technician |
| Administrator | IT manager |
| AI model (supporting actor) | AI model |

## Use case diagram

![Use case diagram](01_use_case.svg)

An included use case always runs as part of the other one. An extending use case runs only under a condition: UC-02 when the form is faulty, UC-18 and UC-20 when the smart system is used, and UC-19 when a suggestion is uncertain, unsafe, contested or chosen for a spot check.

## Use cases and requirements

"C" refers to the [conventional DFDs](../03_dfd/README.md). "S" refers to the smart DFDs on [page 13](../../HelpWise-DFD/13_smart_child_2.0_classify_with_AI.png), [page 14](../../HelpWise-DFD/14_smart_child_8.0_monitor_and_degrade.png) and [page 15](../../HelpWise-DFD/15_smart_child_9.0_learn_from_feedback.png), which use their own process numbers.

| Use case | Main actor | Requirement | DFD process | Sequence diagram |
| --- | --- | --- | --- | --- |
| UC-01 Submit support request | University student / staff | FR-01 | C 1.2, 1.3 | SD-2 |
| UC-02 Correct request form | University student / staff | FR-02 | C 1.2 | SD-2 |
| UC-03 Receive ticket confirmation | University student / staff | FR-03 | C 1.3 | SD-2 |
| UC-04 Track own tickets | University student / staff | FR-04 | C 1.4 | |
| UC-05 Filter tickets | Helpdesk agent | FR-05 | C 2.1 | |
| UC-06 Classify ticket | Helpdesk agent | FR-06 | C 2.1 | |
| UC-07 Prioritise ticket | Helpdesk agent | FR-07 | C 2.2 | |
| UC-08 Assign ticket | Helpdesk agent | FR-08 | C 2.3 | |
| UC-09 Work on ticket | Support technician | FR-09 | C 2.4 | |
| UC-10 Request more information | Support technician | FR-10 | C 2.5 | |
| UC-11 Resolve ticket | Support technician | FR-11 | C 3.1 | SD-5 |
| UC-12 Confirm or reject solution | University student / staff | FR-12 | C 3.2 | SD-5 |
| UC-13 Maintain categories and priority rules | Administrator | FR-13 | C 2.6 | |
| UC-14 Maintain technician records | Administrator | FR-14 | C 2.6 | |
| UC-15 View ticket volume report | Administrator | FR-15 | C 3.3 | |
| UC-16 View service quality report | Administrator | FR-16 | C 3.3 | |
| UC-17 Sign in | All users | SEC-01 to SEC-04, needed for FR-04, FR-09, FR-12 | C 1.1 | SD-1 |
| UC-18 Get category suggestion | AI model (supporting) | SR-01, SR-02, SR-03 | S 2.1, 2.2, 2.3, 2.4, 2.5 | SD-3 |
| UC-19 Review AI suggestion | Helpdesk agent | SR-04, SR-12 | S 2.6 | SD-3, SD-4 |
| UC-20 Get article recommendation | University student / staff | SR-05, SR-13 | Missing, see G1 | SD-4 |
| UC-21 View monitoring dashboard | Administrator | SR-09, SR-14 | S 8.1, 8.5 | |
| UC-22 Receive AI alarm | Administrator | SR-10, SR-12 | S 8.2, 8.3, 8.4 | SD-6 |
| UC-23 Approve AI recovery | Administrator | SR-11, SR-12 | S 8.6 | SD-6 |
| UC-24 Decide on learning update | Administrator | SR-06, SR-07, SR-08, SR-12 | S 9.1, 9.2, 9.3, 9.4, 9.5 | |
| UC-25 Approve high-stakes action | Administrator | SR-15 | Missing, see G11 | |
| UC-26 Export own data | University student / staff | SEC-05 | Missing, see G12 | |
| UC-27 Maintain knowledge base | Administrator | SR-05, SR-12 | Missing, see G13 | |
| UC-28 Verify audit log | Administrator | SR-12 | Missing, see G13 | |

UC-01 to UC-16 keep the names and IDs of the [traceability matrix](../02_requirements.md#5-requirements-traceability-matrix).

## Sequence diagrams

### SD-1 Login

![Login](02_sequence_login.svg)

### SD-2 Ticket submission

![Ticket submission](03_sequence_ticket_submission.svg)

The [rule-based baseline](../06_baseline.md) names a support queue for each ticket and may show an approved article. It works without the model.

### SD-3 AI category suggestion with fallback

![Category suggestion](04_sequence_category_suggestion.svg)

The file names are the planned modules from the smart DFDs. There are two safety paths. Keyword rules replace the model when it is off, too slow or not available, and a person decides when the confidence is low.

### SD-4 AI article recommendation with fallback

![Article recommendation](05_sequence_article_recommendation.svg)

This is the function that exists in the prototype. The rules replace the model when it fails or is uncertain, and a person decides in [uncertain and risky cases](../09_human_oversight.md).

### SD-5 Ticket resolution with feedback

![Resolution and feedback](06_sequence_resolution_feedback.svg)

### SD-6 Alarm, fallback and recovery

![Alarm and recovery](08_sequence_alarm_recovery.svg)

The values come from [measured cycles](../10_monitoring.md). There is no scheduler, so an administrator starts each cycle.

## Class diagram

![Class diagram](07_class.svg)

Each class is one planned SQLite table, and D1 to D11 are the data stores of the DFDs. The relation between technician and category needs one additional link table.

| Relationship | Reason for the multiplicity |
| --- | --- |
| Requester 1 to 1..* Ticket | A contact is only created together with a first ticket. |
| Category 0..1 to 0..* Ticket | A new ticket has no category until it is classified. |
| Technician 0..1 to 0..* Ticket | A ticket has no technician before assignment and only one after it. |
| Technician 0..* to 1..* Category | Skill areas are categories, and a technician without a skill is rejected (FR-14). |
| Category 1 to 1..* PriorityRule | Each category needs at least a default rule, so that the smart system can set a priority. |
| Ticket 1 to 0..* HistoryEntry | Entries belong to one ticket. A new ticket has none. |
| HistoryEntry 1 to 0..1 Attachment | A reply can have one optional file (FR-10). |
| Ticket 1 to 0..* Prediction | A ticket is classified again when it is reopened. |
| Prediction 0..1 to 0..1 ReviewItem | Only some predictions are reviewed. A review of an article has no prediction. |
| Ticket 1 to 0..* ReviewItem | A reopened ticket can be classified and reviewed again. The prototype has at most one review for each ticket. |
| ReviewItem 1 to 0..* ReviewDecision | A reviewer can ask questions before the final decision. |
| CycleMeasure 1 to 0..* Alert | A cycle with an alarm writes one alert for each responsible role. |
| CycleMeasure 1 to 0..1 Recovery | Only a recovery check belongs to a recovery attempt. |
| ReviewDecision 1 to 0..1 AuditEntry | Each decision has one record. Only decisions from older versions have none. The link is the `decision_id` in the payload, so the diagram shows it as a field and not as a line. |
| Account 1 to 0..* ExportRequest | Every export request of an account is logged. |
| Ticket 1 to 0..* ActionRequest | A rejected action can be requested again. |
| Ticket 0..1 to 0..* LabelledExample | Starting examples do not come from a ticket. |
| Ticket 1 to 0..1 Recommendation | At most one article is recommended for each ticket. |
| Ticket 1 to 0..* Signal | Submission and feedback are separate input events. Older tickets have none. |
| Signal 1 to 0..1 Feedback | An answer is one input event. `ticket_id` is unique in Feedback, so each ticket accepts one answer. |
| Recommendation 0..1 to 0..1 Feedback | A person can be requested although no article was found. |

Sessions are not stored in the database. The table Account holds a session version, and signing out changes it, so older cookies stop working. Account has no foreign key. It is matched by email with the requester or technician record.

A changed table can be added to the existing prototype database only with a migration or a new demo database.

**From prototype to planned model**

| Prototype | Planned model |
| --- | --- |
| Status `solution_suggested` | Status open with a Recommendation |
| Status `escalated` | Status open with an open ReviewItem |
| Status `resolved` | Status resolved |
| Ticket fields `article_id`, `similarity`, `feedback` | Recommendation and Feedback. Both tables exist now, the ticket fields remain for older data. |
| Tables `monitoring_cycles`, `alerts`, `recoveries` | CycleMeasure, Alert and Recovery |

## Consistency with the DFDs

**Matching parts.** Every conventional use case has a process in the conventional DFDs, and all 13 processes are used. All smart processes on pages 13 to 15 are covered as well. The five conventional stores and the six smart stores appear in the class diagram, and the sequence diagrams use the same stores and results as the matching processes.

**Gaps found in the DFDs.** The UML models show the proposed solution. The DFDs should be updated to match.

| ID | Finding | Used in the UML models |
| --- | --- | --- |
| G1 | The article recommendation (SR-05) has no process and no store in the smart DFDs. | UC-20 with the classes Article and Recommendation |
| G2 | Process C 1.1 covers sign-in for requesters only, although staff also need a role. | UC-17 is used by all users |
| G3 | The diagram of process C 1.0 passes a verified identity into the form check, while its text describes a public form. | UC-01 does not require sign-in |
| G4 | Process S 2.6 reads the review queue D7, but nothing marks a review as done. | ReviewItem has a status and stored decisions |
| G5 | Process S 2.3 sets a priority from the category alone, because urgency and impact are not known. | PriorityRule has `is_default` |
| G6 | SR-01 requires the signal source, but the flow "signal record" on page 13 does not list it. | Prediction has `source` |
| G7 | A category that was saved automatically cannot be corrected in the smart DFDs, so wrong confident suggestions are never recorded. | Not solved here, team decision needed |
| G8 | Process C 1.1 receives a sign-in assertion from the university and reads no store. The implemented sign-in uses local accounts. | UC-17, SD-1 and the class Account show the local sign-in |
| G9 | Process C 1.0 has no step that names a support queue or shows an article by fixed rules. | SD-2 and the Ticket fields `support_queue` and `baseline_rule` |
| G10 | The smart DFDs do not show the answer to an article, the request for a person or the balance check of new tickets. | SD-4, UC-20, UC-21 and the classes Signal and Feedback |
| G11 | The smart DFDs do not show the approval of high-stakes actions, and D7 receives only category suggestions. | UC-25, SD-4 and the classes ReviewDecision and ActionRequest |
| G12 | The DFDs do not show the export of own data. | UC-26 and the class ExportRequest |
| G13 | The DFDs do not show the maintenance of articles or the verification of the audit log. | UC-27 and UC-28 with the classes Article and AuditEntry |

**Assumption.** The models follow the smart DFDs: a confident category is saved automatically, and a person decides in all other cases. The [problem framing](../01_problem_framing.md) still says that staff are responsible for classification. This point is open in the requirements and must be confirmed by the team.

## Edit and reproduce

- Use case diagram: edit and run `python docs/04_uml/generate_use_case.py` from the repository root. It uses only the standard library.
- Other diagrams: edit the `.puml` files and run `java -jar plantuml.jar -tsvg docs/04_uml/*.puml`. The current files were made with PlantUML 1.2025.4.
