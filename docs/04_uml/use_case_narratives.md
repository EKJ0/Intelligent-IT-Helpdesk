# Use case narratives

These narratives describe the use cases in the [use case diagram](01_use_case.svg). Actors, requirement links and DFD processes are listed in the [README](README.md#use-cases-and-requirements).

Two rules apply to all use cases:

- **Signed in** means that UC-17 was completed and the session has the required role. Without it, the system shows the sign-in page and changes nothing.
- **Alternative flows** still reach a useful result. **Exception flows** end with an error message, and stored data is not changed unless the text says so.

## Conventional use cases

### UC-01 Submit support request

| | |
| --- | --- |
| Actor | University student / staff |
| Requirement | FR-01 |
| Trigger | The requester has an IT problem and opens the support form. |
| Preconditions | The form is available. Signing in is not required. |
| Main flow | 1. The system shows the form and the privacy notice.<br>2. The requester enters name, email and request text, and optionally department, phone, subject and device number.<br>3. The system checks the form.<br>4. The system finds or creates the contact by email.<br>5. The system chooses a support queue with the rules of the [baseline](../06_baseline.md) and saves one ticket with status open.<br>6. The system confirms the ticket (UC-03). |
| Alternative flows | 3a. A field is faulty: continue with UC-02.<br>4a. The email is already known: the contact is updated and no second contact is created.<br>5a. Exactly one low-risk article rule matches: the approved article is also shown. The ticket stays open.<br>6a. Smart system: an article may be recommended (UC-20). |
| Exception flows | 5a. The database cannot be written: an error is shown and no ticket is created. |
| Postconditions | One new open ticket is linked to the requester. |

### UC-02 Correct request form

| | |
| --- | --- |
| Actor | University student / staff |
| Requirement | FR-02 |
| Trigger | The check in UC-01 finds at least one faulty field. |
| Preconditions | A form was submitted. |
| Main flow | 1. The system names every faulty field and keeps the valid values.<br>2. The requester corrects the fields and submits again.<br>3. The system accepts the form and UC-01 continues. |
| Alternative flows | 3a. A field is still faulty: return to step 1. |
| Exception flows | 2a. The requester leaves the page: no ticket is created. |
| Postconditions | The form is valid, or nothing has been saved. |

### UC-03 Receive ticket confirmation

| | |
| --- | --- |
| Actor | University student / staff |
| Requirement | FR-03 |
| Trigger | UC-01 has saved a ticket. |
| Preconditions | The ticket has an ID and a creation time. |
| Main flow | 1. The system sends one confirmation with ticket ID, creation time, subject and status to the requester's email address.<br>2. The system shows the ticket ID on the page. |
| Alternative flows | 1a. The subject is empty: the confirmation is sent without a subject. |
| Exception flows | 1b. The email cannot be sent: the ticket stays saved and the page still shows its ID. |
| Postconditions | The requester knows the ticket ID. |

### UC-04 Track own tickets

| | |
| --- | --- |
| Actor | University student / staff |
| Requirement | FR-04 |
| Trigger | The requester wants to know the state of a ticket. |
| Preconditions | The requester is signed in. |
| Main flow | 1. The requester opens the ticket list and chooses open or closed.<br>2. The system shows only the requester's own matching tickets.<br>3. The requester opens a ticket.<br>4. The system shows status, comments and resolution. |
| Alternative flows | 2a. No ticket matches: an empty list is shown. |
| Exception flows | 3a. The ticket belongs to someone else or does not exist: an access error is shown without ticket data. |
| Postconditions | No data has changed. |

### UC-05 Filter tickets

| | |
| --- | --- |
| Actor | Helpdesk agent |
| Requirement | FR-05 |
| Trigger | The agent needs an overview or looks for a certain ticket. |
| Preconditions | The agent is signed in. |
| Main flow | 1. The agent chooses one or more of status, category, priority, technician and keyword.<br>2. The system shows the tickets that match all filters. |
| Alternative flows | 2a. No ticket matches: an empty list is shown. |
| Exception flows | 1a. A filter value does not exist: an error is shown. |
| Postconditions | No data has changed. |

### UC-06 Classify ticket

| | |
| --- | --- |
| Actor | Helpdesk agent |
| Requirement | FR-06 |
| Trigger | At least one open ticket has no category. |
| Preconditions | The agent is signed in. The category list is not empty. |
| Main flow | 1. The system shows the oldest unclassified ticket.<br>2. The agent reads it and chooses one category from the list.<br>3. The system accepts the category and continues with UC-07. |
| Alternative flows | 1a. Smart system: the category is suggested by UC-18, so the agent only handles tickets sent to review (UC-19). |
| Exception flows | 2a. The category is not in the list: it is rejected and the ticket stays unclassified. |
| Postconditions | The category is accepted. It is saved together with priority and due time in UC-07. |

### UC-07 Prioritise ticket

| | |
| --- | --- |
| Actor | Helpdesk agent |
| Requirement | FR-07 |
| Trigger | A category was chosen in UC-06. |
| Preconditions | The agent is signed in. Priority rules exist for the category. |
| Main flow | 1. The agent enters urgency and impact.<br>2. The system finds the matching priority rule.<br>3. The system calculates the due time as creation time plus response time.<br>4. The system saves category, priority and due time. |
| Alternative flows | 1a. The agent changes urgency or impact before saving: the system looks up the rule again. |
| Exception flows | 2a. No rule matches: an error is shown and the ticket stays unclassified. |
| Postconditions | The ticket is classified and waits for assignment. Its status is still open. |

### UC-08 Assign ticket

| | |
| --- | --- |
| Actor | Helpdesk agent |
| Requirement | FR-08 |
| Trigger | A classified ticket has no technician. |
| Preconditions | The agent is signed in. The ticket has category, priority and due time. |
| Main flow | 1. The system shows waiting tickets by highest priority, then earliest due time.<br>2. The agent selects a ticket.<br>3. The system lists available technicians with the right skill, lowest workload first.<br>4. The agent chooses a technician.<br>5. The system saves the technician and assignment time and sets the status to assigned.<br>6. The system notifies the technician. |
| Alternative flows | 3a. No technician is suitable: the list is empty and the ticket keeps waiting. |
| Exception flows | 4a. The technician has become unavailable: the choice is rejected and the list is loaded again. |
| Postconditions | The ticket has one technician and the status assigned. |

### UC-09 Work on ticket

| | |
| --- | --- |
| Actor | Support technician |
| Requirement | FR-09 |
| Trigger | The technician receives an assignment or reopen notice. |
| Preconditions | The technician is signed in and assigned to the ticket. |
| Main flow | 1. The technician opens the ticket.<br>2. The system shows subject, description, device number, priority, due time and history.<br>3. The technician saves a work note.<br>4. The system stores the note with author and time and sets the status to in progress. |
| Alternative flows | 3a. Information is missing: continue with UC-10.<br>3b. The problem is solved: continue with UC-11. |
| Exception flows | 1a. The technician is not assigned to the ticket: access is rejected. |
| Postconditions | The history contains the note and the status is in progress. |

### UC-10 Request more information

| | |
| --- | --- |
| Actor | Support technician, with the student or staff member who answers |
| Requirement | FR-10 |
| Trigger | The technician needs more information. |
| Preconditions | The technician is signed in and assigned to the ticket. |
| Main flow | 1. The technician writes a question.<br>2. The system stores it, sets the status to waiting for reply and notifies the requester.<br>3. The requester signs in and replies.<br>4. The system stores the reply with author and time and shows it to the technician.<br>5. The technician records the next work note (UC-09) and the status returns to in progress. |
| Alternative flows | 3a. The requester adds a file: the system stores it with the reply.<br>3b. The requester does not reply: the ticket keeps the status waiting for reply. |
| Exception flows | 1a. The technician is not assigned: the question is rejected.<br>3c. Another person replies: the reply is rejected. |
| Postconditions | Question and reply are part of the ticket history. |

### UC-11 Resolve ticket

| | |
| --- | --- |
| Actor | Support technician |
| Requirement | FR-11 |
| Trigger | The technician has found a solution. |
| Preconditions | The technician is signed in and assigned to the ticket. |
| Main flow | 1. The technician enters cause and solution steps.<br>2. The system saves them with the time and sets the status to resolved.<br>3. The system sends the solution to the requester and asks for confirmation (UC-12). |
| Alternative flows | 1a. The ticket was reopened: the new cause and steps replace the earlier ones. |
| Exception flows | 1b. Cause or steps are missing: the resolution is rejected.<br>1c. The technician is not assigned: the resolution is rejected. |
| Postconditions | The ticket is resolved and waits for the requester's answer. |

### UC-12 Confirm or reject solution

| | |
| --- | --- |
| Actor | University student / staff |
| Requirement | FR-12 |
| Trigger | The requester receives a solution. |
| Preconditions | The requester is signed in and owns the ticket. The status is resolved. |
| Main flow | 1. The requester answers that the problem is solved.<br>2. The system sets the status to closed.<br>3. The system saves the feedback and the status change in the history.<br>4. The system sends a closure confirmation. |
| Alternative flows | 1a. The problem is not solved: the system sets the status to open, keeps the technician, saves the comment and status change, and sends the comment to the technician. Smart system: UC-18 starts again.<br>1b. The ticket was solved by an article and has no technician: the ticket returns to open and is handled from UC-06 or UC-08. |
| Exception flows | 1c. The person is not the owner or the ticket is not resolved: the feedback is rejected. |
| Postconditions | The ticket is closed, or open again with the reason in the history. |

### UC-13 Maintain categories and priority rules

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | FR-13 |
| Trigger | A category or priority rule must be added or changed. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The system shows the current categories and rules.<br>2. The administrator adds or changes an entry.<br>3. The system checks and saves it.<br>4. The system confirms the change. |
| Alternative flows | 2a. The administrator cancels: nothing is saved. |
| Exception flows | 3a. The category name already exists or a required value is missing: the change is rejected. |
| Postconditions | The next ticket uses the change. Classified tickets keep their priority and due time. |

### UC-14 Maintain technician records

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | FR-14 |
| Trigger | A technician joins, or a skill or availability changes. |
| Preconditions | The administrator is signed in. The needed categories exist. |
| Main flow | 1. The system shows the technician records.<br>2. The administrator adds or changes name, university email, skill area or availability.<br>3. The system checks and saves the record.<br>4. The system confirms the change. |
| Alternative flows | 2a. The technician is set to unavailable: the technician keeps current tickets but is not offered for new ones. |
| Exception flows | 3a. Name or skill area is missing: the record is rejected. |
| Postconditions | UC-08 uses the new data. |

### UC-15 View ticket volume report

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | FR-15 |
| Trigger | The administrator wants to review the workload. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The administrator chooses a period and, if needed, a category or technician.<br>2. The system counts the tickets created in the period for each category.<br>3. The system shows the counts and their sum. |
| Alternative flows | 2a. No ticket matches: the report shows zero. |
| Exception flows | 1a. The end date is before the start date: the request is rejected. |
| Postconditions | No data has changed. |

### UC-16 View service quality report

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | FR-16 |
| Trigger | The administrator wants to review the service quality. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The administrator chooses a period.<br>2. The system calculates the median time to resolve and counts overdue and reopened tickets.<br>3. The system shows the three values. |
| Alternative flows | 2a. No ticket was resolved: the median shows "no data". |
| Exception flows | 1a. The end date is before the start date: the request is rejected. |
| Postconditions | No data has changed. |

### UC-17 Sign in

| | |
| --- | --- |
| Actor | University student / staff, IT technician, Administrator |
| Requirement | Needed for FR-04, FR-09 and FR-12, specified in SEC-01 to SEC-04 |
| Trigger | A user opens the ticket desk without a session. |
| Preconditions | An account with a role exists. Accounts are created by command line. |
| Main flow | 1. The system shows the sign-in page.<br>2. The user enters email and password.<br>3. The system compares the password with the stored hash.<br>4. The system creates a session and opens the ticket desk for the role. |
| Alternative flows | 1a. The user already has a valid session: the desk opens directly.<br>4a. The user signs out later: all sessions of the account end. |
| Exception flows | 3a. The email is unknown, the password is wrong or the account is blocked: the same error is shown and no session is created. Five wrong passwords block the account for 15 minutes. |
| Postconditions | The session belongs to the account. Email and role are read from the database for each request. |

## Smart use cases

### UC-18 Get category suggestion

| | |
| --- | --- |
| Actor | AI model (supporting actor). The result is used by the helpdesk agent. |
| Requirement | SR-01, SR-02, SR-03 |
| Trigger | A ticket is registered (UC-01) or reopened (UC-12). |
| Preconditions | The ticket is saved. Approved examples, category keywords and a default priority rule for each category exist. |
| Main flow | 1. The system stores the trigger, its source and the derived signals.<br>2. The system sends subject, description and approved example texts to the model, without the name, email and phone fields.<br>3. The model returns similarity scores.<br>4. The system derives a category and a confidence value.<br>5. The system stores the prediction.<br>6. The confidence reaches the threshold, so the system saves category, default priority and due time. |
| Alternative flows | 2a. The AI is switched off, or 3a. the model is too slow or not available: keyword rules suggest the category, the method "keywords" is stored, and the flow continues at step 5.<br>6a. The confidence is below the threshold: the ticket goes to the review queue (UC-19). |
| Exception flows | 4a. Model and keyword rules both give no category: the ticket goes to the review queue without a suggestion. |
| Postconditions | The ticket is classified or waits for review. A prediction record exists. |

### UC-19 Review AI suggestion

| | |
| --- | --- |
| Actor | Helpdesk agent |
| Requirement | SR-04, SR-12 |
| Trigger | A ticket is in the review queue. |
| Preconditions | The agent is signed in. |
| Main flow | 1. The system shows ticket, suggested article or category, confidence, explanation and routing reason.<br>2. The agent approves the suggestion and enters a reason.<br>3. The system saves the decision with the reason, writes an audit entry and marks the review as done.<br>4. For an article, the system shows it to the requester. For a category, it saves category, priority and due time and stores a labelled example. |
| Alternative flows | 2a. The agent overrides the suggestion: another approved article or category is saved, or the ticket goes to the staff triage list.<br>2b. The agent requests information: the requester answers the question, and the ticket returns to the queue. |
| Exception flows | 2c. The reason is missing: the decision is rejected.<br>2d. The article was changed or withdrawn: it cannot be approved.<br>2e. Another agent has already decided: the second decision is rejected. |
| Postconditions | A person has decided, and the reason is stored. A labelled example can be used in UC-24. |

### UC-20 Get article recommendation

| | |
| --- | --- |
| Actor | University student / staff, with the AI model as supporting actor |
| Requirement | SR-05, SR-13 |
| Trigger | UC-01 has saved a ticket. |
| Preconditions | At least one approved article exists. |
| Main flow | 1. The system reads earlier feedback on the same incident and sends the ticket text to the model. Articles that failed are left out.<br>2. The model returns similarity scores.<br>3. The best score reaches the threshold and no reason for a review applies, so the system shows the article and stores the recommendation.<br>4. The requester marks the article as helpful.<br>5. The system saves the article steps as the solution, sets the status to resolved and continues with UC-12. |
| Alternative flows | 3a. The suggestion is uncertain, unsafe, contested or chosen for a spot check: no article is shown, and a person decides in UC-19.<br>4a. The article is not helpful, or the requester asks for a person: the answer is saved as an input event and the ticket goes to the staff triage list with its support queue. The next decision on this incident uses the answer.<br>4b. The requester gives no feedback: the ticket stays open for staff. |
| Exception flows | 1a. The model is too slow or not available: a matching low-risk rule names the article. Without a rule, or if the AI is off, a person decides in UC-19. |
| Postconditions | The ticket is resolved by an article or remains open for staff. |

### UC-21 View monitoring dashboard

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-09, SR-14 |
| Trigger | The administrator wants to check the AI component. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The administrator chooses a range of cycles.<br>2. The system shows recall, calibration error, escalation rate, PSI and p95 latency for each cycle in a chart.<br>3. The system shows alarms, recent audit entries and flags for unevenly spread incoming tickets. |
| Alternative flows | 2a. A measure cannot be calculated, for example without labelled cases: it is shown as "no data".<br>3a. There are too few new tickets for the balance check: "not enough data" is shown. |
| Exception flows | 1a. The range is invalid: the request is rejected. |
| Postconditions | No data has changed. |

### UC-22 Receive AI alarm

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-10, SR-12 |
| Trigger | A cycle has ended and a measure has crossed its alarm line. |
| Preconditions | Alarm lines are stored in the settings. The AI is switched on. |
| Main flow | 1. The system stores the measures of the cycle with the alarm.<br>2. The system switches the AI off, so keyword rules take over.<br>3. The system writes an audit entry.<br>4. The system puts an alert with measure, value, alarm line and cycle into the inbox of the responsible person.<br>5. The administrator acknowledges the alert and enters a reason. |
| Alternative flows | 1a. Several measures cross their lines: each responsible person gets one alert with all own measures.<br>5a. The administrator escalates the alert: it goes to the other responsible person, and somebody else must acknowledge it.<br>2a. The AI is already off: it stays off and the administrator is still notified. |
| Exception flows | 1b. Cycle, alert or switch cannot be saved: nothing is saved, and an error is shown. |
| Postconditions | The AI is off until UC-23 is completed. |

### UC-23 Approve AI recovery

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-11, SR-12 |
| Trigger | The administrator wants to switch the AI on again. |
| Preconditions | The administrator is signed in. The AI is off. All alerts are acknowledged. |
| Main flow | 1. The system shows the latest measures and alarm lines.<br>2. The administrator approves the recovery and enters a reason.<br>3. The system tests the current model and rules with labelled cases and checks that all required measures are inside their alarm lines.<br>4. The system switches the AI on, resolves the alerts and saves the attempt. |
| Alternative flows | 2a. The administrator does not approve: the AI stays off. |
| Exception flows | 3a. A required measure is missing or outside its line, or a new alert arrives: recovery is refused and the AI stays off. |
| Postconditions | The AI is on with a recorded approval, or still off. |

### UC-24 Decide on learning update

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-06, SR-07, SR-08, SR-12 |
| Trigger | A cycle has ended and new corrections or reopened tickets exist. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The system collects corrections and reopened tickets.<br>2. The system checks the share of each category.<br>3. The system shows the new examples, the new threshold and the expected effect.<br>4. The administrator approves the update and enters a reason.<br>5. The system approves the examples, saves the threshold and writes an audit entry.<br>6. The next cycle uses the update. |
| Alternative flows | 2a. One category dominates: an imbalance warning is shown with the proposal.<br>4a. The administrator rejects the update: examples and threshold stay unchanged. |
| Exception flows | 5a. The update cannot be saved completely: all parts are undone and the old values stay active. |
| Postconditions | The next cycle uses the approved update, or the previous values. |

### UC-25 Approve high-stakes action

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-15 |
| Trigger | An IT technician has requested a high-stakes action for a ticket and entered a reason. |
| Preconditions | The administrator is signed in. The request is pending, and nothing has been changed. |
| Main flow | 1. The system shows ticket number, action, requester of the action and reason.<br>2. The administrator approves the action and enters a reason.<br>3. The system saves the approval, runs the action and adds a history entry. |
| Alternative flows | 2a. The administrator rejects the request with a reason: the action is not run. |
| Exception flows | 2b. The reason is missing, or the administrator made the request: the decision is rejected.<br>2c. The request was already decided: the second decision is rejected.<br>3a. The action fails: all changes are undone and the request stays pending. |
| Postconditions | The action was run with the approval of a second person, or nothing has changed. |

### UC-26 Export own data

| | |
| --- | --- |
| Actor | University student / staff. All other signed-in roles can use it too. |
| Requirement | SEC-05 |
| Trigger | The user wants a copy of the own data. |
| Preconditions | The user is signed in. |
| Main flow | 1. The user chooses "Download my data".<br>2. The system checks how many exports the account made in the last hour.<br>3. The system collects profile, tickets, feedback and AI decisions of this account.<br>4. The system logs the export and sends a JSON file. |
| Alternative flows | 3a. A suggestion still waits for a person: the export says so and does not name the article. |
| Exception flows | 1a. The request names another person or has any other parameter: it is refused and logged.<br>2a. The limit is reached: the request is refused with a waiting time and logged.<br>4a. The log cannot be written: no data is sent. |
| Postconditions | The user has the own data, and the request is logged. |

### UC-27 Maintain knowledge base

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-05, SR-12 |
| Trigger | An article is missing, wrong or outdated. |
| Preconditions | The administrator is signed in. |
| Main flow | 1. The system shows all articles with version and approval.<br>2. The administrator changes title, category, content or approval.<br>3. The system asks for confirmation if the article is on the low-risk list.<br>4. The system saves the article as a new version and writes an audit entry. |
| Alternative flows | 2a. The administrator adds an article: it gets version 1 and stays a draft unless it is approved.<br>2b. The administrator removes the approval: the article is no longer recommended.<br>3a. The administrator does not confirm: nothing is saved. |
| Exception flows | 4a. A field is empty or too long: the article is rejected.<br>4b. Somebody else changed the article in the meantime, or nothing was changed: the article is not saved. |
| Postconditions | The new version is stored. A person checks it before it is recommended, until the team has added it to the low-risk list. |

### UC-28 Verify audit log

| | |
| --- | --- |
| Actor | Administrator |
| Requirement | SR-12 |
| Trigger | A regular check is due, or a record is in doubt. |
| Preconditions | The administrator is signed in. The audit key is available. |
| Main flow | 1. The administrator starts the verification.<br>2. The system checks all records, their order and the linked reviewer decisions.<br>3. The system shows the number of records and the current checkpoint.<br>4. The administrator saves the checkpoint outside HelpWise. |
| Alternative flows | 1a. The administrator enters an earlier checkpoint: the system also checks that this record still exists. |
| Exception flows | 2a. A record or decision was changed or removed: the system reports that the verification failed and changes nothing. |
| Postconditions | The result is known. The log is unchanged. |
