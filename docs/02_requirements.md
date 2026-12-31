# HelpWise requirements

The [feature map](feature_traceability.md) connects each requirement to a stakeholder need, narrative, diagram, implementation and tests. These criteria describe the educational application. No interviews or field measurements are claimed.

## 1. Sources

The original design identified these public examples. They provide context for contact fields (G), tracking and confirmation (V1), assignment and closure (V2) and changing a request type (V3). Local validation limits, ordering, risk decisions and metrics are project choices. The [schema](../schema.sql), application and tests establish current behaviour.

| Code | Reference from the design record | Type |
|---|---|---|
| G | University of Göttingen, [support ticket form](https://www.uni-goettingen.de/en/support/662190.html), accessed 29 December 2026 | Real form |
| V1 | University of Vienna, [Creating and editing request](https://zid.univie.ac.at/en/servicedesk/creating-and-editing-request), accessed 29 December 2026 | Public user guide |
| V2 | University of Vienna, [Accepting, editing, closing request](https://zid.univie.ac.at/en/servicedesk/accepting-editing-closing-request), accessed 29 December 2026 | Public agent guide |
| V3 | University of Vienna, [Moving issue](https://zid.univie.ac.at/en/servicedesk/moving-issue), accessed 29 December 2026 | Public agent guide |

## 2. Scope

The full form is public. Private actions require the authorized role. A notice is a local outbox row. Desk tickets have a requester email, including demo tickets after handover. A queue hint is independent of classification. Dates in service reports refer to UTC creation dates.

## 3. Conventional functional requirements

| ID | Actor and required function | Acceptance criteria | Alternative or rejection |
|---|---|---|---|
| <a id="fr-01"></a>FR-01 | Requester · Submit support request | Submit name, email and description with optional department, phone, subject and device number. Match contact by email, mask recognizable secrets in subject and description, then save one open ticket, history and signal. | A repeat email updates the contact and creates another ticket. Invalid input goes to UC-02. Storage failure rolls back registration. |
| <a id="fr-02"></a>FR-02 | Requester · Correct request form | On submission validate nonblank name, email format and at least 15 trimmed description characters. Return faulty field names together. Resubmit corrected fields. | Unknown keys or non-text optional values also fail. Rejection creates no ticket or signal. |
| <a id="fr-03"></a>FR-03 | Requester · Receive ticket confirmation | After validation return the generated ID, UTC time, status and queue. Queue a confirmation with ID, time, subject and open status in outbox. | On notification OSError log a warning and keep the ticket and ID. A failed registration gives no receipt. |
| <a id="fr-04"></a>FR-04 | Requester · Track own tickets | Open history as the owner. Select open for all nonclosed tickets or closed for closed tickets. Inspect details, history or demo review status. | A different owner cannot retrieve the ticket. Pending proposals stay hidden. Answer a question via UC-10 or UC-19. |
| <a id="fr-05"></a>FR-05 | Agent · Filter tickets | Open the desk queue and combine status, category, priority, technician, support queue or subject and description keyword filters. Return matching desk tickets. | No matches give an empty list. Demo-only tickets are absent until handover. |
| <a id="fr-06"></a>FR-06 | Agent · Classify ticket | Choose an open unassigned case from triage ordered by creation time then ID. Select a configured category and submit with UC-07. | Reject an unknown category or already classified case. No partial classification is saved. |
| <a id="fr-07"></a>FR-07 | Agent · Prioritise ticket | Supply urgency and impact with UC-06. Look up the exact category, urgency and impact rule. Store priority and due time equal to creation plus response hours. Status stays open. | A missing rule rejects the whole change. Ask the administrator to check UC-13. |
| <a id="fr-08"></a>FR-08 | Agent · Assign ticket | Choose a classified unassigned open case ordered by priority then due time. Rank available skilled technicians by unresolved workload then ID. Recheck selection and record assignee, time, assigned status, history and notice. | No eligible technician leaves the case waiting. Reject a stale or unsuitable choice. |
| <a id="fr-09"></a>FR-09 | Technician · Work on ticket | Open an assigned case, inspect details and add a nonblank work note. Store author, time and in progress status. | Reject another technician’s case. While waiting, require a requester reply before resuming with a note. |
| <a id="fr-10"></a>FR-10 | Technician and requester · Request more information | Ask a question on assigned, open or in progress work. Queue notice and set waiting for reply. Owner replies with text and optionally one named base64 file. Keep waiting until UC-09 resumes work. | Reject invalid file encoding or a reply outside the waiting state. Roll back invalid changes. |
| <a id="fr-11"></a>FR-11 | Technician · Resolve ticket | On assigned, open or in progress work record cause and solution steps. Set resolved, timestamp the fix and queue a confirmation request. | Missing fields or waiting status prevent resolution. Without an answer the ticket remains resolved. |
| <a id="fr-12"></a>FR-12 | Requester · Confirm or reject solution | On an owned resolved desk ticket send solved with optional comment. Close, record history and signal and queue confirmation. | For not solved, reopen as open, retain technician, clear current fix and resolution time and notify technician. Reject other outcomes or states. |
| <a id="fr-13"></a>FR-13 | Administrator · Maintain categories and priority rules | Create or edit a category by ID. Set or replace the rule for a category, urgency and impact with priority low, medium, high or critical and integer hours from 1 to 87600. | Reject duplicate names, unknown categories or invalid values. A category may exist before rules do. |
| <a id="fr-14"></a>FR-14 | Administrator · Maintain technician records | Save name, valid email, Boolean availability and at least one existing skill category. Reusing the email updates availability and replaces skills. | Reject empty or unknown skills without replacing the record. Sign-in accounts are separate. |
| <a id="fr-15"></a>FR-15 | Administrator · View ticket volume report | Choose inclusive UTC creation dates and optional category or technician. Count desk tickets by current category and show the total. | Reject invalid or reversed dates. Empty cohort returns zero tickets. |
| <a id="fr-16"></a>FR-16 | Administrator · View service quality report | For the UC-15 cohort show median hours from creation to stored resolution, count cases past due at resolution or now, and count distinct tickets with a resolved to open history transition. | No resolution times gives a null median. Tickets without due dates cannot be overdue. |

## 4. Quality checks

Check valid and invalid transitions against [lifecycle.ACTIONS](../lifecycle.py) and [state tests](../tests/test_transitions.py). Verify role, ownership and assignment independently. A failed write should leave no partial change. FR-03 distinguishes a notification error from a failed ticket write. FR-06 and FR-07 share one transaction. FR-15 and FR-16 share one filtered population.

## 5. Traceability

FR-01 through FR-16 correspond to UC-01 through UC-16 in order. Use the [cross-reference](feature_traceability.md) for process numbers, shared controls and paths that cross the system boundary.

## 6. Assistance and governance requirements

| ID | Observable criterion |
|---|---|
| <a id="sr-01"></a>SR-01 | Record a submission event with source, owner-scoped incident key and derived features. Record accepted outcomes in their transaction. Pass only redacted description text to semantic retrieval. |
| <a id="sr-02"></a>SR-02 | Link an issued demo article to an existing category by name when possible. Leave the link empty on a miss. This is derived metadata. |
| <a id="sr-03"></a>SR-03 | During pause skip live semantic retrieval. On failure or timeout evaluate fixed rules. Without an eligible release retain a review. |
| <a id="sr-04"></a>SR-04 | Hold unsafe, weak, contested, sampled or missing suggestions and human requests. A weak model match does not hold back an article that the rules name on their own. Require a reason for review decisions. Recheck eligibility before release. |
| <a id="sr-05"></a>SR-05 | Retrieve approved versions only. Support versioned administrator edits and withdrawal. Record the version shown. |
| <a id="sr-06"></a>SR-06 | Retired. Incoming submission balance is covered by SR-14. |
| <a id="sr-07"></a>SR-07 | Retired. Incident feedback is covered by SR-13. |
| <a id="sr-08"></a>SR-08 | Retired. No learning update is deployed. Recovery is covered by SR-11. |
| <a id="sr-09"></a>SR-09 | Show FPR, article recall, ECE, escalation, score PSI and p95 retrieval latency by cycle. Preserve missing values and source. |
| <a id="sr-10"></a>SR-10 | On a breached limit atomically save cycle, role alerts, mode and audit evidence. Require reasons for acknowledgement or escalation. |
| <a id="sr-11"></a>SR-11 | Require a manager reason, pause, acknowledged alerts, stable alert set, complete model answers and passing required measures before recovery. |
| <a id="sr-12"></a>SR-12 | Append and verify linked decision evidence including reviews, contests, completed exports, page catalogue edits and mode changes. See [audit scope](11_decision_audit.md). |
| <a id="sr-13"></a>SR-13 | Accept one eligible article answer per ticket. Helpful resolves a demo or closes an eligible desk ticket. Failure or a human request routes to staff. Exclude failed articles for the same owner and unresolved incident. |
| <a id="sr-14"></a>SR-14 | Compare submission shares by support queue and channel to configured references. Suppress flags below minimum sample. |
| <a id="sr-15"></a>SR-15 | Require separate request and manager decision with reasons for local requester unlock or ticket text erasure. Execute only on approval. |

## 7. Security requirements

These non-functional requirements support FR-04, FR-09 and FR-12, which need to know who is acting. SEC-01 to SEC-04 are team decisions based on UC-17. SEC-05 comes from assignment item 10 (Unit 10, Pattern 4) and UC-26. They do not count towards the 16 functional requirements. See also [desk scope tests](../tests/test_lifecycle.py) and [tests/test_auth.py](../tests/test_auth.py).

| ID | Requirement | Verified by |
| --- | --- | --- |
| <a id="sec-01"></a>SEC-01 | Users sign in with a local account. Passwords have at least 12 characters and are stored only as salted hashes. Five wrong passwords block the account for 15 minutes. | `test_password_is_stored_only_as_salted_hash`, `test_wrong_and_unknown_sign_in_look_the_same`, `test_repeated_failures_block_the_account_for_a_while` |
| <a id="sec-02"></a>SEC-02 | A session ends after 8 hours, after sign-out and after a password reset. Authenticated state-changing requests require a CSRF token. | `test_session_expires`, `test_sign_out_also_stops_a_copied_cookie`, `test_changes_need_the_csrf_token` |
| <a id="sec-03"></a>SEC-03 | Every route needs a session unless it is listed as public, and each role can use only its own actions. | `test_every_other_route_needs_sign_in`, `test_administration_and_governance_need_the_administrator`, `test_agent_actions_are_closed_to_others` |
| <a id="sec-04"></a>SEC-04 | Students see and change only their own tickets. Support technicians see and change only tickets assigned to them. | `test_students_cannot_answer_for_an_ai_ticket_of_someone_else`, `test_FR_04_FR_05_visibility_and_filters`, `test_FR_09_FR_10_history_reply_and_attachment` |
| <a id="sec-05"></a>SEC-05 | A signed-in user can export only their own profile, tickets, feedback and AI decisions as JSON. Exports are limited for each account, and every request is logged. | `test_export_never_contains_data_of_another_user`, `test_nobody_can_name_another_user`, `test_rate_limit_counts_each_account_and_ends`, `test_every_export_request_is_logged` in [test_pattern_4_data_export.py](../tests/compliance/test_pattern_4_data_export.py) |

University single sign-on is not implemented.
