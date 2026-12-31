# Use case narratives

[Feature map and test links](../feature_traceability.md) · [UML](README.md) · [Requirements](../02_requirements.md)

The full form in UC-01–03 accepts public submissions. UC-17 establishes a local session. Other private actions require that session and the stated role. A requester is a student or staff member. Agent means helpdesk agent. Technician means assigned support technician for ticket actions. Administrator means the manager role. UC-18 and UC-24 are internal steps observed through UC-20.

## UC-01

**Submit support request** · Requester · [FR-01](../02_requirements.md#fr-01)

| Step | Narrative |
|---|---|
| Goal | Report a fault without an account. |
| Trigger and preconditions | The requester opens the full support form. |
| Main flow | Submit name, email and description with optional department, phone, subject and device number. Match contact by email, mask recognizable secrets in subject and description, then save one open ticket, history and signal. |
| Alternatives and exceptions | A repeat email updates the contact and creates another ticket. Invalid input goes to UC-02. Storage failure rolls back registration. |
| Postconditions | The desk can find the ticket by ID, regardless of whether a rule offered advice. |

## UC-02

**Correct request form** · Requester · [FR-02](../02_requirements.md#fr-02)

| Step | Narrative |
|---|---|
| Goal | Avoid a lost or unusable request. |
| Trigger and preconditions | The form has been submitted with invalid fields. |
| Main flow | On submission validate nonblank name, email format and at least 15 trimmed description characters. Return faulty field names together. Resubmit corrected fields. |
| Alternatives and exceptions | Unknown keys or non-text optional values also fail. Rejection creates no ticket or signal. |
| Postconditions | The requester can retry without creating a duplicate from the invalid submission. |

## UC-03

**Receive ticket confirmation** · Requester · [FR-03](../02_requirements.md#fr-03)

| Step | Narrative |
|---|---|
| Goal | Keep proof of registration. |
| Trigger and preconditions | Registration has allocated a ticket ID. |
| Main flow | After validation return the generated ID, UTC time, status and queue. Queue a confirmation with ID, time, subject and open status in outbox. |
| Alternatives and exceptions | On notification OSError log a warning and keep the ticket and ID. A failed registration gives no receipt. |
| Postconditions | The requester can retain the ID even if the local confirmation failed. |

## UC-04

**Track own tickets** · Requester · [FR-04](../02_requirements.md#fr-04)

| Step | Narrative |
|---|---|
| Goal | See progress without exposing others’ cases. |
| Trigger and preconditions | The owner opens ticket history. |
| Main flow | Open history as the owner. Select open for all nonclosed tickets or closed for closed tickets. Inspect details, history or demo review status. |
| Alternatives and exceptions | A different owner cannot retrieve the ticket. Pending proposals stay hidden. Answer a question via UC-10 or UC-19. |
| Postconditions | The view exposes only owned records. Reading leaves status unchanged. |

## UC-05

**Filter tickets** · Agent · [FR-05](../02_requirements.md#fr-05)

| Step | Narrative |
|---|---|
| Goal | Find the right case in a busy queue. |
| Trigger and preconditions | The agent opens the desk list. |
| Main flow | Open the desk queue and combine status, category, priority, technician, support queue or subject and description keyword filters. Return matching desk tickets. |
| Alternatives and exceptions | No matches give an empty list. Demo-only tickets are absent until handover. |
| Postconditions | Only the selection changes. |

## UC-06

**Classify ticket** · Agent · [FR-06](../02_requirements.md#fr-06)

| Step | Narrative |
|---|---|
| Goal | Put an unclassified case in the correct service area. |
| Trigger and preconditions | An open, unassigned ticket lacks a category. |
| Main flow | Choose an open unassigned case from triage ordered by creation time then ID. Select a configured category and submit with UC-07. |
| Alternatives and exceptions | Reject an unknown category or already classified case. No partial classification is saved. |
| Postconditions | A successful classification moves the open case from triage to the assignment list. |

## UC-07

**Prioritise ticket** · Agent · [FR-07](../02_requirements.md#fr-07)

| Step | Narrative |
|---|---|
| Goal | Give comparable incidents consistent deadlines. |
| Trigger and preconditions | The agent has chosen a category and assessed impact and urgency. |
| Main flow | Supply urgency and impact with UC-06. Look up the exact category, urgency and impact rule. Store priority and due time equal to creation plus response hours. Status stays open. |
| Alternatives and exceptions | A missing rule rejects the whole change. Ask the administrator to check UC-13. |
| Postconditions | The deadline and priority are saved with the category or all three remain unset. |

## UC-08

**Assign ticket** · Agent · [FR-08](../02_requirements.md#fr-08)

| Step | Narrative |
|---|---|
| Goal | Route work to an available specialist. |
| Trigger and preconditions | An open classified ticket has no technician. |
| Main flow | Choose a classified unassigned open case ordered by priority then due time. Rank available skilled technicians by unresolved workload then ID. Recheck selection and record assignee, time, assigned status, history and notice. |
| Alternatives and exceptions | No eligible technician leaves the case waiting. Reject a stale or unsuitable choice. |
| Postconditions | Only a successful assignment changes status and technician scope. |

## UC-09

**Work on ticket** · Technician · [FR-09](../02_requirements.md#fr-09)

| Step | Narrative |
|---|---|
| Goal | Preserve investigation details. |
| Trigger and preconditions | The technician is assigned and selects a case for investigation. |
| Main flow | Open an assigned case, inspect details and add a nonblank work note. Store author, time and in progress status. |
| Alternatives and exceptions | Reject another technician’s case. While waiting, require a requester reply before resuming with a note. |
| Postconditions | An accepted note is part of the timeline. |

## UC-10

**Request more information** · Technician and requester · [FR-10](../02_requirements.md#fr-10)

| Step | Narrative |
|---|---|
| Goal | Obtain missing evidence. |
| Trigger and preconditions | The assigned technician needs clarification before resolving the issue. |
| Main flow | Ask a question on assigned, open or in progress work. Queue notice and set waiting for reply. Owner replies with text and optionally one named base64 file. Keep waiting until UC-09 resumes work. |
| Alternatives and exceptions | Reject invalid file encoding or a reply outside the waiting state. Roll back invalid changes. |
| Postconditions | The question and any accepted reply remain in history. |

## UC-11

**Resolve ticket** · Technician · [FR-11](../02_requirements.md#fr-11)

| Step | Narrative |
|---|---|
| Goal | Explain a fix to the requester. |
| Trigger and preconditions | The technician has identified a cause and can propose steps. |
| Main flow | On assigned, open or in progress work record cause and solution steps. Set resolved, timestamp the fix and queue a confirmation request. |
| Alternatives and exceptions | Missing fields or waiting status prevent resolution. Without an answer the ticket remains resolved. |
| Postconditions | The owner can accept or reject a recorded fix through UC-12. |

## UC-12

**Confirm or reject solution** · Requester · [FR-12](../02_requirements.md#fr-12)

| Step | Narrative |
|---|---|
| Goal | Reopen an unsuccessful staff fix. |
| Trigger and preconditions | A desk resolution awaits owner feedback. |
| Main flow | On an owned resolved desk ticket send solved with optional comment. Close, record history and signal and queue confirmation. |
| Alternatives and exceptions | For not solved, reopen as open, retain technician, clear current fix and resolution time and notify technician. Reject other outcomes or states. |
| Postconditions | The old resolution remains in history even if the current fix is cleared. |

## UC-13

**Maintain categories and priority rules** · Administrator · [FR-13](../02_requirements.md#fr-13)

| Step | Narrative |
|---|---|
| Goal | Keep service policy consistent. |
| Trigger and preconditions | A new service or response policy needs configuration. |
| Main flow | Create or edit a category by ID. Set or replace the rule for a category, urgency and impact with priority low, medium, high or critical and integer hours from 1 to 87600. |
| Alternatives and exceptions | Reject duplicate names, unknown categories or invalid values. A category may exist before rules do. |
| Postconditions | Subsequent classifications read the saved rule. |

## UC-14

**Maintain technician records** · Administrator · [FR-14](../02_requirements.md#fr-14)

| Step | Narrative |
|---|---|
| Goal | Keep assignment choices current. |
| Trigger and preconditions | Staffing, skills or availability have changed. |
| Main flow | Save name, valid email, Boolean availability and at least one existing skill category. Reusing the email updates availability and replaces skills. |
| Alternatives and exceptions | Reject empty or unknown skills without replacing the record. Sign-in accounts are separate. |
| Postconditions | New candidate searches reflect the saved roster. |

## UC-15

**View ticket volume report** · Administrator · [FR-15](../02_requirements.md#fr-15)

| Step | Narrative |
|---|---|
| Goal | Understand demand by service. |
| Trigger and preconditions | The administrator requests a volume breakdown. |
| Main flow | Choose inclusive UTC creation dates and optional category or technician. Count desk tickets by current category and show the total. |
| Alternatives and exceptions | Reject invalid or reversed dates. Empty cohort returns zero tickets. |
| Postconditions | The report leaves tickets and assignments unchanged. |

## UC-16

**View service quality report** · Administrator · [FR-16](../02_requirements.md#fr-16)

| Step | Narrative |
|---|---|
| Goal | Spot delays and repeat work. |
| Trigger and preconditions | The administrator requests service measures for a date range. |
| Main flow | For the UC-15 cohort show median hours from creation to stored resolution, count cases past due at resolution or now, and count distinct tickets with a resolved to open history transition. |
| Alternatives and exceptions | No resolution times gives a null median. Tickets without due dates cannot be overdue. |
| Postconditions | The report leaves history and monitoring mode unchanged. |

## UC-17

**Sign in** · All roles · [SEC-01](../02_requirements.md#sec-01) [SEC-02](../02_requirements.md#sec-02) [SEC-03](../02_requirements.md#sec-03) [SEC-04](../02_requirements.md#sec-04)

| Step | Narrative |
|---|---|
| Goal | Protect private actions. |
| Trigger and preconditions | A user with a local account requests private access. |
| Main flow | Submit local credentials. On success reset failures, issue a signed session and CSRF token and load the role’s desk. Recheck the account and session version on requests. |
| Alternatives and exceptions | Wrong, unknown and locked accounts receive a common error. Expiry or sign-out requires another login. |
| Postconditions | A successful login grants role-scoped access. A failed attempt creates no authenticated session. |

## UC-18

**Derive article category** · Requester · [SR-02](../02_requirements.md#sr-02) [SR-05](../02_requirements.md#sr-05)

| Step | Narrative |
|---|---|
| Goal | Understand the topic of a released recommendation. |
| Trigger and preconditions | The demo is releasing an approved article. |
| Main flow | When an automatic or reviewed demo article is issued, look up its category by name and set the ticket category ID when found. |
| Alternatives and exceptions | No match leaves a null link. No released article means no derived category. Handover clears the link. |
| Postconditions | The recommendation keeps its article ID and version even if the category lookup fails. |

## UC-19

**Review AI suggestion** · Agent and requester · [SR-04](../02_requirements.md#sr-04) [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Prevent unsafe advice from reaching users. |
| Trigger and preconditions | A demo review awaits a decision or a requested answer. |
| Main flow | Inspect a pending review, evidence and routing reasons. Give a written reason and approve a current eligible proposal or replace it with an approved article. Save the decision and audit event. |
| Alternatives and exceptions | Ask a question and return to pending on answer, or override without article for staff handover. Reject missing reasons, stale approval, excluded article or competing final decision. |
| Postconditions | The review remains actionable, waits for an answer or ends with a recorded decision. |

## UC-20

**Get article recommendation** · Requester · [SR-01](../02_requirements.md#sr-01) [SR-03](../02_requirements.md#sr-03) [SR-04](../02_requirements.md#sr-04) [SR-05](../02_requirements.md#sr-05) [SR-13](../02_requirements.md#sr-13)

| Step | Narrative |
|---|---|
| Goal | Find guidance despite unfamiliar terminology. |
| Trigger and preconditions | A requester opens the demo or responds to an eligible article. |
| Main flow | Submit a signed-in demo description. Save the ticket before retrieval. Issue an eligible safe article or hold for UC-19. Accept one answer. Helpful sets demo resolved or closes an open unassigned full-form article ticket. |
| Alternatives and exceptions | Invalid input creates no ticket. Timeout or pause uses rules with review gates. Failed or needs_human sends demo to desk or keeps full form open. A pending demo allows needs_human. No answer leaves state unchanged. |
| Postconditions | A demo remains held, has a suggestion, resolves or enters the desk. An accepted answer creates one feedback row. |

## UC-21

**View monitoring dashboard** · Administrator · [SR-09](../02_requirements.md#sr-09) [SR-14](../02_requirements.md#sr-14)

| Step | Narrative |
|---|---|
| Goal | Distinguish missing evidence from poor performance. |
| Trigger and preconditions | The administrator opens the dashboard. |
| Main flow | Read stored cycles, six measures, limits, mode and alerts. Inspect submission balance by queue and source. |
| Alternatives and exceptions | Unavailable metrics remain missing. Small samples give no balance flag. Reading alone starts no cycle. |
| Postconditions | No cycle or alert is created by viewing the page. |

## UC-22

**Receive AI alarm** · Administrator · [SR-10](../02_requirements.md#sr-10) [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Stop unreliable semantic releases. |
| Trigger and preconditions | An administrator starts a measurement cycle. |
| Main flow | Start a cycle. When a limit is breached commit measurements, alerts by responsible role, pause and audit together. Acknowledge with reason. |
| Alternatives and exceptions | Escalate for another person to acknowledge. A write failure rolls back the cycle. A clean cycle cannot clear a pause. |
| Postconditions | A committed alarm leaves semantic retrieval paused pending UC-23. |

## UC-23

**Approve AI recovery** · Administrator · [SR-11](../02_requirements.md#sr-11) [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Avoid restarting an unhealthy model. |
| Trigger and preconditions | The administrator requests restoration after a pause. |
| Main flow | While paused acknowledge alerts and supply a reason. Run the current engine on 46 held-out cases. Recheck readiness before committing. On pass resolve alerts and enable semantic retrieval. |
| Alternatives and exceptions | Reject changed alert state. Unanswered cases, missing required metrics or alarms leave the service paused and record the failed check. |
| Postconditions | Only a passed check can re-enable semantic calls. |

## UC-24

**Apply incident feedback** · Requester · [SR-01](../02_requirements.md#sr-01) [SR-04](../02_requirements.md#sr-04) [SR-13](../02_requirements.md#sr-13)

| Step | Narrative |
|---|---|
| Goal | Avoid repeating failed instructions. |
| Trigger and preconditions | A new demo request has an owner and incident key. |
| Main flow | Submit a repeat description or reference an earlier owned ticket. Exclude failed article IDs and consider earlier human requests and failures in review routing. |
| Alternatives and exceptions | Reject a foreign link. A helpful outcome resets exclusions and human requests. Historical failures still count. An unlinked paraphrase can start a different incident. |
| Postconditions | The policy has a scoped list of exclusions and review reasons for this decision. |

## UC-25

**Approve high-stakes action** · Agent or assigned technician and administrator · [SR-15](../02_requirements.md#sr-15)

| Step | Narrative |
|---|---|
| Goal | Prevent unilateral unlocking or erasure. |
| Trigger and preconditions | A desk ticket requires a protected action. |
| Main flow | Request a HelpWise requester unlock or ticket text erasure with a reason. A different administrator approves with reason. Execute and record the action together. |
| Alternatives and exceptions | Rejection leaves the target unchanged. Reject self-approval or repeat decisions. Execution failure leaves the request pending. |
| Postconditions | The decision is recorded on completion. Approval cannot be reused. |

## UC-26

**Export own data** · All roles · [SEC-05](../02_requirements.md#sec-05) [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Inspect personal records without disclosure to others. |
| Trigger and preconditions | An authenticated account requests a copy of its data. |
| Main flow | Request an own-account JSON export without parameters. Check account limit, collect profile, own tickets, feedback and decisions. Log and return the file. |
| Alternatives and exceptions | Withhold pending proposals. Log parameter or rate refusals. A log failure prevents delivery. |
| Postconditions | A successful export counts toward the hourly limit and has audit evidence. |

## UC-27

**Maintain knowledge base** · Administrator · [SR-05](../02_requirements.md#sr-05) [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Keep guidance accurate and withdraw obsolete advice. |
| Trigger and preconditions | The administrator needs to add, correct or withdraw guidance. |
| Main flow | Create a version-one article or edit a current version and approval. Record the page change in audit. Only approved rows enter retrieval. |
| Alternatives and exceptions | Reject invalid or stale edits. A changed version loses automatic low-risk eligibility. Withdrawal removes the article from future retrieval. |
| Postconditions | The current approved snapshot determines future retrieval eligibility. |

## UC-28

**Verify audit log** · Administrator · [SR-12](../02_requirements.md#sr-12)

| Step | Narrative |
|---|---|
| Goal | Detect altered decision evidence. |
| Trigger and preconditions | The administrator wants to verify decision evidence. |
| Main flow | With the audit key available, verify record order, integrity and linked review decisions. Save the returned checkpoint externally for a later comparison. |
| Alternatives and exceptions | Supply an earlier checkpoint to check continuity. A mismatch or changed linked reason fails verification without repairing records. |
| Postconditions | A successful result supplies a checkpoint. The application does not publish it externally. |
