# HelpWise AI: Requirements

This document lists the functional requirements of the conventional university IT helpdesk (FR-01 to FR-16). The conventional system stores and shows data, and people make the decisions. Requirements that need the AI component are listed separately in section 6.

Related documents: [problem framing](01_problem_framing.md) and the [data flow diagrams](../HelpWise-DFD/).

## 1. Sources

No interviews or observations have been carried out. The requirements come from public documents and from the team's own design documents.

| Code | Source | Type |
| --- | --- | --- |
| G | University of Göttingen, [support ticket form](https://www.uni-goettingen.de/en/support/662190.html), accessed 29 December 2026 | Real form |
| V1 | University of Vienna, [Creating and editing request](https://zid.univie.ac.at/en/servicedesk/creating-and-editing-request), accessed 29 December 2026 | Public user guide |
| V2 | University of Vienna, [Accepting, editing, closing request](https://zid.univie.ac.at/en/servicedesk/accepting-editing-closing-request), accessed 29 December 2026 | Public agent guide |
| V3 | University of Vienna, [Moving issue](https://zid.univie.ac.at/en/servicedesk/moving-issue), accessed 29 December 2026 | Public agent guide |
| DFD | HelpWise [data flow diagrams](../HelpWise-DFD/), pages 1 to 10 | Team design document |
| PF | HelpWise [problem framing](01_problem_framing.md) | Team design document |

Each requirement also shows how strong its evidence is:

- **Direct:** the public source describes this function.
- **Partial:** the public source describes part of it, and the team added the rest.
- **Design:** only the team's design documents support it. It is an assumption until a stakeholder confirms it.

## 2. Terms used in the acceptance criteria

- **Status values:** open, assigned, in progress, waiting for reply, resolved, closed.
- **Classified ticket:** a ticket with a category, priority and due time. Its status stays open until it is assigned.
- **Due time:** created at plus the response time in the priority rule. HelpWise uses it as the target time for resolving the ticket.
- **Notice sent:** the system calls its mail function once with the correct recipient and content. Tests use a replacement mail function, so no real email is needed.
- **Rejected:** the system shows an error message and does not change stored data.

All test records are synthetic.

## 3. Conventional functional requirements

### Subsystem A: Ticket intake and tracking

| ID | Requirement | Acceptance criterion | Source and evidence |
| --- | --- | --- | --- |
| FR-01 | The system shall let a requester submit a support request with name, email and request text, and optionally department, phone, subject and device number. | A valid form creates exactly one ticket with status open, and all submitted values can be read back unchanged. A second request from the same email address creates a second ticket but no second requester record. The form shows the privacy notice. | **Direct.** G: form fields and privacy notice. DFD 1.2, 1.4 |
| FR-02 | The system shall check the form before saving it and name each field that must be corrected. | A form is rejected if the name is empty, the email is empty or has no valid address format, or the request text has fewer than 15 characters after trimming. The message names every faulty field. | **Partial.** G marks only name and email as mandatory. The request text rule is a team decision, and the 15-character limit comes from the existing prototype. DFD 1.1 |
| FR-03 | The system shall give each ticket a unique ID and a creation time, and confirm the registration to the requester. | Two tickets created one after the other have different IDs, and the second ID is higher. One confirmation with ticket ID, creation time, subject and status is sent to the requester's email address. | **Partial.** V1: overview and confirmation email after creating a request. G also mentions a confirmation email. The ID format is a team decision. DFD 1.3, 1.5 |
| FR-04 | The system shall show requesters the status, comments and resolution of their own tickets. | For a requester with open and closed tickets, the open filter returns only tickets that are not closed, and the closed filter returns only closed ones. A search for another person's ticket returns no ticket data. | **Direct.** V1: request view with open and closed filter, status and comments. DFD 6.2, 6.3 |

### Subsystem B: Triage and assignment

| ID | Requirement | Acceptance criterion | Source and evidence |
| --- | --- | --- | --- |
| FR-05 | The system shall let a helpdesk agent filter tickets by status, category, priority, technician and keyword. | On a fixed test set, each filter alone and one combination of two filters return exactly the expected ticket IDs. A filter without matches returns an empty list and no error. | **Partial.** V1 shows an open and closed filter for requesters. The agent filters are a team decision. DFD 6.1 to 6.3 |
| FR-06 | The system shall show the agent the oldest unclassified ticket first and let the agent set one category from the category list. | With three unclassified tickets, the one created first is shown first. A category from the list is saved. A category that is not in the list is rejected. | **Partial.** V3: agents select a request type when they move a ticket. The order and the category list are team decisions. DFD 2.1, 2.2 |
| FR-07 | The system shall set the priority from the agent's urgency and impact values using the stored priority rules, and calculate the due time. | For every rule in the test set, the saved priority equals the priority in the rule, and the due time equals created at plus the response time. A combination without a rule is rejected. | **Design.** DFD 2.3, 2.4. PF: agent assesses impact and urgency |
| FR-08 | The system shall list suitable technicians for a classified ticket and record the agent's choice. | Tickets awaiting assignment are ordered by highest priority, then earliest due time. The list contains only available technicians whose skill area fits the category, with the lowest number of unresolved tickets first. After the choice, the ticket has the technician, the assignment time and status assigned, and one notice is sent to the technician. | **Partial.** V2: a ticket is assigned to an agent, who takes it with "Assign to me". Selection by skill and workload is a team decision. DFD 3.1 to 3.4 |

### Subsystem C: Resolution and closure

| ID | Requirement | Acceptance criterion | Source and evidence |
| --- | --- | --- | --- |
| FR-09 | The system shall show technicians the details of their assigned tickets and let them record work notes and the work status. | The assigned technician sees subject, description, device number, priority and due time. A saved note appears in the history with author and time, and the status changes to in progress. A note from a technician who is not assigned is rejected. | **Partial.** V2: agents open requests and add comments. The status in progress and the access rule are team decisions. DFD 4.1, 4.2 |
| FR-10 | The system shall let the technician ask the requester a question and store the reply with the ticket. | Sending a question sets the status to waiting for reply and sends one notice to the requester. The reply is stored with author and time. An attached file can be opened again with unchanged content. The status changes back to in progress when the technician records the next work note. | **Direct.** V2: request feedback. V1: waiting for reply, comment and attachment. G: screenshots sent as a reply. The change back to in progress follows DFD 4.2. DFD 4.3 |
| FR-11 | The system shall let the assigned technician record the cause and solution steps, and inform the requester. | A resolution with cause and solution steps sets the status to resolved and stores the time. One notice with the solution steps and a request to confirm is sent to the requester. A resolution without cause or solution steps is rejected. | **Partial.** V2: closing a request with a final comment to the requester. The separate status resolved and the cause field are team decisions. DFD 4.4, 4.5 |
| FR-12 | The system shall close or reopen a resolved ticket according to the requester's feedback. | "Solved" sets the status to closed and sends one closure confirmation to the requester. "Not solved" sets the status to open, keeps the technician and sends the comment to that technician. Both changes appear in the history with old status, new status and time. Feedback from another person or on a ticket that is not resolved is rejected. | **Partial.** V1: a comment on a closed ticket sets it back to open. HelpWise asks for confirmation before closing instead. DFD 5.1 to 5.4 |

### Subsystem D: Administration and reporting

| ID | Requirement | Acceptance criterion | Source and evidence |
| --- | --- | --- | --- |
| FR-13 | The system shall let the IT manager add and change categories and priority rules. | A new category can be selected for the next ticket. A changed rule is used for the next ticket, while tickets already classified keep their priority and due time. A duplicate category name is rejected. Each saved change is confirmed. | **Design.** DFD 7.0. PF: IT manager maintains category rules |
| FR-14 | The system shall let the IT manager add and change technician records with name, skill area and availability. | A new available technician appears in the list for a matching ticket. A technician set to unavailable no longer appears. A record without name or skill area is rejected. Each saved change is confirmed. | **Design.** DFD 7.0. PF: IT manager maintains technician records |
| FR-15 | The system shall report the number of tickets per category for a chosen period, with an optional category or technician filter. | On a fixed test set, the counts equal the expected values, and their sum equals the number of matching tickets created in the period. An end date before the start date is rejected. | **Design.** DFD 6.4. PF: IT manager reviews workload |
| FR-16 | The system shall report the median time to resolve and the number of overdue and reopened tickets for a chosen period. | On a fixed test set with known times, all three values equal the values calculated by hand. A ticket is overdue if it was resolved after its due time, or is still unresolved after it. A ticket reopened twice counts as one reopened ticket. A period without resolved tickets shows "no data" for the median. | **Design.** DFD 6.4. PF: IT manager reviews service quality |

## 4. Quality check

Each requirement was checked with the same seven questions.

| Criterion | Question |
| --- | --- |
| Consistent | Does it agree with the other requirements and with the diagrams? |
| Complete | Are the actor, input, result and error case stated? |
| Feasible | Can two students build it with Python, Flask and SQLite? |
| Required | Would a step of the helpdesk process be missing without it? |
| Accurate | Does it describe the real need correctly, based on evidence outside the team? |
| Traceable | Does it name a source and a DFD process? |
| Verifiable | Can a test decide whether it passes or fails? |

"Yes" means the check passed. O1 to O3 refer to the open points below the table.

| ID | Consistent | Complete | Feasible | Required | Accurate | Traceable | Verifiable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FR-01 | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| FR-02 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-03 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-04 | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| FR-05 | O2 | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-06 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-07 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-08 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-09 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-10 | O3 | Yes | Yes | Yes | Yes | Yes | Yes |
| FR-11 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-12 | Yes | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-13 | O2 | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-14 | O2 | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-15 | O2 | Yes | Yes | Yes | O1 | Yes | Yes |
| FR-16 | O2 | Yes | Yes | Yes | O1 | Yes | Yes |

**Open points**

- **O1, team decisions:** the parts marked as team decisions in section 3 have no outside evidence. They should be confirmed with a helpdesk employee or kept as stated assumptions.
- **O2, diagram labels:** the diagrams use FR-05 for both filtering and reports, and FR-13 for all reference data. This document moves reports to FR-15 and FR-16 and technician records to FR-14. No data flow changes, but these labels need an update:
  - Pages 3 and 12: process 6.0 becomes FR-04, FR-05, FR-15, FR-16. Process 7.0 becomes FR-13, FR-14.
  - Page 9: 6.1 becomes FR-04, FR-05, FR-15, FR-16. 6.2 becomes FR-04, FR-05, FR-15, FR-16. 6.3 becomes FR-04, FR-05. 6.4 becomes FR-15, FR-16.
- **O3, attachment:** page 1 stores the attachment in D5, but on page 7 the flow "requester reply" and the store D5 do not list it. The attachment should be added there.

## 5. Requirements traceability matrix

The [use cases](04_uml/use_case_narratives.md) and [current DFD process numbers](03_dfd/README.md#process-crosswalk) follow the conventional flows. A to D refer to the subsystems in section 3. The administrator signs in with the `manager` role. File paths are relative to the repository root.

The tests for FR-01 through FR-14 are in [tests/test_lifecycle.py](../tests/test_lifecycle.py). FR-15 and FR-16 use [tests/test_reports.py](../tests/test_reports.py). Each row identifies executable checks. The matrix records coverage, not stakeholder acceptance.

| Requirement | Subsystem and use case | Actor | DFD | Endpoints | Implementation | Automated tests |
| --- | --- | --- | --- | --- | --- | --- |
| FR-01 | A · UC-01 Submit support request | Requester | 1.2, 1.3 | `POST /api/desk/tickets` | `desk.py → submit`<br>`lifecycle.py → register`<br>`templates/index.html` | `test_FR_01_FR_03_registration_and_confirmation`<br>`test_FR_01_storage_failure_rolls_back` |
| FR-02 | A · UC-02 Correct request form | Requester | 1.2 | `POST /api/desk/tickets` | `auth.py → payload`<br>`lifecycle.py → register`<br>`lifecycle.py → email` | `test_FR_02_all_errors_atomic`<br>`test_FR_02_required_fields_and_boundary` |
| FR-03 | A · UC-03 Receive ticket confirmation | Requester | 1.3 | `POST /api/desk/tickets` | `desk.py → submit`<br>`lifecycle.py → register`<br>`lifecycle.py → notify` | `test_FR_01_FR_03_registration_and_confirmation`<br>`test_FR_03_mail_failure_keeps_ticket` |
| FR-04 | A · UC-04 Track own tickets | Requester | 1.4 | `GET /api/desk/tickets`<br>`GET /api/desk/tickets/{id}`<br>`GET /?view=history`<br>`GET /?ticket={id}` | `app.py → home`<br>`desk.py → listing`<br>`desk.py → detail`<br>`lifecycle.py → scope`<br>`lifecycle.py → search`<br>`lifecycle.py → history` | `test_FR_04_FR_05_visibility_and_filters`<br>`test_FR_04_FR_05_mixed_history` |
| FR-05 | B · UC-05 Filter tickets | Helpdesk agent | 2.1 | `GET /api/desk/tickets`<br>`GET /desk` | `desk.py → listing`<br>`lifecycle.py → search`<br>`staff_pages.py → queue` | `test_FR_04_FR_05_visibility_and_filters`<br>`test_FR_04_FR_05_mixed_history` |
| FR-06 | B · UC-06 Classify ticket | Helpdesk agent | 2.1 | `GET /api/desk/tickets?queue=triage`<br>`GET /api/desk/categories`<br>`POST /api/desk/tickets/{id}/classify` | `desk.py → categories`<br>`lifecycle.py → search`<br>`lifecycle.py → classify` | `test_FR_06_FR_07_FR_13_rules_and_order`<br>`test_FR_06_FR_07_FR_08_queue_order` |
| FR-07 | B · UC-07 Prioritise ticket | Helpdesk agent | 2.2 | `POST /api/desk/tickets/{id}/classify` | `lifecycle.py → change`<br>`lifecycle.py → classify` | `test_FR_06_FR_07_FR_13_rules_and_order`<br>`test_FR_06_FR_07_FR_08_queue_order` |
| FR-08 | B · UC-08 Assign ticket | Helpdesk agent | 2.3 | `GET /api/desk/tickets?queue=assignment`<br>`GET /api/desk/tickets/{id}/candidates`<br>`POST /api/desk/tickets/{id}/assign` | `lifecycle.py → search`<br>`desk.py → candidates`<br>`lifecycle.py → candidates`<br>`lifecycle.py → change`<br>`lifecycle.py → notify` | `test_FR_06_FR_07_FR_08_queue_order`<br>`test_FR_08_FR_14_skills_availability_workload` |
| FR-09 | C · UC-09 Work on ticket | Support technician | 2.4 | `GET /api/desk/tickets/{id}`<br>`POST /api/desk/tickets/{id}/note` | `desk.py → detail`<br>`lifecycle.py → get`<br>`lifecycle.py → change`<br>`lifecycle.py → event` | `test_FR_09_FR_10_history_reply_and_attachment` |
| FR-10 | C · UC-10 Request more information | Support technician | 2.5 | `POST /api/desk/tickets/{id}/question`<br>`POST /api/desk/tickets/{id}/reply`<br>`GET /api/desk/tickets/{id}/attachments/{entry}` | `lifecycle.py → change`<br>`lifecycle.py → notify`<br>`desk.py → attachment` | `test_FR_09_FR_10_history_reply_and_attachment` |
| FR-11 | C · UC-11 Resolve ticket | Support technician | 3.1 | `POST /api/desk/tickets/{id}/resolve` | `lifecycle.py → change`<br>`lifecycle.py → notify` | `test_FR_11_FR_12_resolution_reopen_and_closure` |
| FR-12 | C · UC-12 Confirm or reject solution | Requester | 3.2 | `POST /api/desk/tickets/{id}/feedback` | `lifecycle.py → change`<br>`lifecycle.py → event`<br>`lifecycle.py → notify` | `test_FR_11_FR_12_resolution_reopen_and_closure` |
| FR-13 | D · UC-13 Maintain categories and priority rules | IT manager | 2.6 | `GET /admin/setup`<br>`GET /api/desk/categories`<br>`POST /api/desk/categories`<br>`POST /api/desk/rules` | `staff_pages.py → setup`<br>`desk.py → categories`<br>`desk.py → category`<br>`desk.py → rule`<br>`lifecycle.py → classify` | `test_FR_06_FR_07_FR_13_rules_and_order` |
| FR-14 | D · UC-14 Maintain technician records | IT manager | 2.6 | `GET /admin/setup`<br>`POST /api/desk/technicians` | `staff_pages.py → setup`<br>`desk.py → technician`<br>`lifecycle.py → candidates` | `test_FR_08_FR_14_skills_availability_workload` |
| FR-15 | D · UC-15 View ticket volume report | IT manager | 3.3 | `GET /admin/reports`<br>`GET /api/desk/reports` | `staff_pages.py → reports`<br>`desk.py → reports`<br>`lifecycle.py → report`<br>`templates/staff/reports.html` | `test_FR_15_counts_and_filters`<br>`test_FR_15_FR_16_invalid_period_and_access` |
| FR-16 | D · UC-16 View service quality report | IT manager | 3.3 | `GET /admin/reports`<br>`GET /api/desk/reports` | `staff_pages.py → reports`<br>`desk.py → reports`<br>`lifecycle.py → report`<br>`templates/staff/reports.html` | `test_FR_16_resolution_times_and_reopens`<br>`test_FR_15_FR_16_invalid_period_and_access` |

All ticket action POSTs go through `desk.py` → `update` and `lifecycle.py` → `change`. The shared access checks are in `auth.py` → `identity` and `lifecycle.py` → `scope`. Additional permission checks include `test_agent_actions_are_closed_to_others` and `test_administration_and_governance_need_the_administrator` in [tests/test_auth.py](../tests/test_auth.py), and `test_each_role_opens_only_its_own_pages` in [tests/test_staff_portal.py](../tests/test_staff_portal.py).

**Scope and interpretation**

- FR-01 preserves ordinary form values. The literal unchanged-value criterion has an exception for detected secrets in the subject and description. `signals.py` → `redact` masks them before storage, as checked by `test_sr01_desk_submission_and_missing_inputs` in [tests/test_signals.py](../tests/test_signals.py). Unrestricted verbatim storage is not claimed.
- FR-03, FR-08 and FR-10 through FR-12 verify one local `outbox` record per notice with the expected recipient and content. External mail delivery is outside this prototype.
- FR-15 and FR-16 share an inclusive UTC creation period (`start`, `end` in YYYY-MM-DD) and optional `category` and `technician_id` filters. The reports include unclassified tickets and exclude AI-only records. They use the current resolution time, including closed tickets, and compare unresolved tickets with the time of the report. Each ticket with a resolved-to-open transition counts once. An empty median is JSON `null` and appears as “no data” on the page.

## 6. Additional smart-system requirements

These requirements are not part of the conventional system and do not count towards the 16 above. They come from the smart data flow diagrams (pages 11 to 15), the existing prototype and the project assignment. Acceptance criteria, alarm lines and test IDs will be set when each part is developed.

| ID | Requirement | Source | Extends |
| --- | --- | --- | --- |
| SR-01 | Record the trigger, its source and derived signals for each ticket sent to the AI component. | DFD 2.1, assignment item 6 | FR-01, FR-12 |
| SR-02 | Suggest a category with a confidence value, without sending name, email or phone fields to the model. | DFD 2.2, assignment item 7 | FR-06 |
| SR-03 | Use keyword rules when the model is off, too slow or not available. | DFD 2.3, assignment item 7 | FR-06, FR-07 |
| SR-04 | Send suggestions that are uncertain, unsafe, contested or chosen for a spot check to a human review queue. | DFD 2.4, 2.6, assignment item 7 | FR-06 |
| SR-05 | Suggest an approved knowledge base article for a ticket. An administrator maintains the articles. | [app.py](../app.py), PF | FR-11 |
| SR-06 | Warn the IT manager when one category dominates the labelled examples. | DFD 9.2, assignment item 6 | FR-13 |
| SR-07 | Use corrections and reopened tickets to prepare an update for the next cycle. | DFD 9.1, 9.3, 9.5, assignment item 8 | FR-12 |
| SR-08 | Apply an update to examples or threshold only after approval by the IT manager. | DFD 9.4, assignment item 8 | FR-13 |
| SR-09 | Calculate recall, calibration error, escalation rate, PSI and p95 latency for each cycle and show them in a chart. | DFD 8.1, 8.5, assignment items 6 and 9 | FR-16 |
| SR-10 | When a measure crosses its alarm line, switch to the fallback and notify the IT manager. | DFD 8.2 to 8.4, assignment item 9 | None |
| SR-11 | Switch the AI component on again only with manager approval and measures inside all alarm lines. | DFD 8.6, assignment items 8 and 9 | None |
| SR-12 | Record AI-related decisions, updates and safety actions in an audit log. | DFD D11, assignment item 10 | None |
| SR-13 | Save the requester's answer to a recommended article as an input event, and hand the ticket to staff if the article failed or a person is requested. Use the answer for the next decision on the same incident, and leave out failed articles until it is solved. | Assignment items 6 and 8, UC-20 | FR-12 |
| SR-14 | Warn the IT manager when new tickets are spread unevenly over categories or channels. | Assignment item 6 | FR-15 |
| SR-15 | Keep high-stakes or irreversible actions pending until a second person approves them with a written reason. | Assignment item 7 | None |

[SR-13 and SR-14](08_feedback_and_balance.md) are built and tested in [test_feedback.py](../tests/test_feedback.py) and [test_imbalance.py](../tests/test_imbalance.py). The effect on later decisions is tested in [test_feedback_loop.py](../tests/test_feedback_loop.py).

[SR-01 input acquisition](07_input_acquisition.md) records submission and feedback events with derived counts. [Signal tests](../tests/test_signals.py) cover the inputs and redaction boundary.

**Status of SR-03:** the rules exist as a separate [rule-based baseline](06_baseline.md) that names an article or a support queue, tested in [test_baseline.py](../tests/test_baseline.py). The AI demo switches to these rules when the model fails, is too slow or is uncertain.

**Status of SR-05:** article recommendations are built, and an administrator maintains the articles on the knowledge base page (UC-27). An edited article needs a new check before it is shown directly. The page is tested in [test_staff_portal.py](../tests/test_staff_portal.py).

**SR-12** is implemented for article decisions, human reviews, alerts, mode changes and article changes in the [decision audit log](11_decision_audit.md). The document describes verification and the remaining scope for future learning updates. An administrator can verify the log on a page (UC-28). The link between written reviewer reasons and the log is described in [governance patterns](12_governance_patterns.md#pattern-7-human-review).

**Status of SR-04 and SR-15:** the review queue for article suggestions and the approval of high-stakes actions are built and described in [human oversight](09_human_oversight.md). They are tested in [test_oversight.py](../tests/test_oversight.py). The review of category suggestions follows with SR-02.

**Status of SR-09 to SR-11:** measured cycles, charts, alerts, the switch to the rules and the checked recovery are described in [monitoring](10_monitoring.md) and tested in [test_alarms.py](../tests/test_alarms.py). The default limits currently refuse a recovery of the live engine, so the team must confirm the limits.

**Decision still open:** the smart diagrams save a confident category suggestion automatically, while the problem framing says that staff remain responsible for classification. The team must choose one rule before SR-02 is built.

## 7. Security requirements

These non-functional requirements support FR-04, FR-09 and FR-12, which need to know who is acting. SEC-01 to SEC-04 are team decisions based on UC-17. SEC-05 comes from assignment item 10 (Unit 10, Pattern 4) and UC-26. They do not count towards the 16 functional requirements. The tests of SEC-01 to SEC-04 are in [tests/test_auth.py](../tests/test_auth.py).

| ID | Requirement | Verified by |
| --- | --- | --- |
| SEC-01 | Users sign in with a local account. Passwords have at least 12 characters and are stored only as salted hashes. Five wrong passwords block the account for 15 minutes. | `test_password_is_stored_only_as_salted_hash`, `test_wrong_and_unknown_sign_in_look_the_same`, `test_repeated_failures_block_the_account_for_a_while` |
| SEC-02 | A session ends after 8 hours, after sign-out and after a password reset. Every change in a session needs a CSRF token. | `test_session_expires`, `test_sign_out_also_stops_a_copied_cookie`, `test_changes_need_the_csrf_token` |
| SEC-03 | Every route needs a session unless it is listed as public, and each role can use only its own actions. | `test_every_other_route_needs_sign_in`, `test_administration_and_governance_need_the_administrator`, `test_agent_actions_are_closed_to_others` |
| SEC-04 | Students see and change only their own tickets. Support technicians see and change only tickets assigned to them. | `test_students_cannot_answer_for_an_ai_ticket_of_someone_else`, `test_FR_04_FR_05_visibility_and_filters`, `test_FR_09_FR_10_history_reply_and_attachment` |
| SEC-05 | A signed-in user can export only the own profile, tickets, feedback and AI decisions as JSON. Exports are limited for each account, and every request is logged. | `test_export_never_contains_data_of_another_user`, `test_nobody_can_name_another_user`, `test_rate_limit_counts_each_account_and_ends`, `test_every_export_request_is_logged` in [test_pattern_4_data_export.py](../tests/compliance/test_pattern_4_data_export.py) |

University single sign-on is not implemented.
