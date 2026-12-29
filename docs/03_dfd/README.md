# HelpWise AI conventional data flow diagrams

These diagrams cover [FR-01 to FR-16](../02_requirements.md). They describe the proposed service. The Flask starter implements only part of it. The smart extensions SR-01 to SR-14 are outside this boundary.

## Support form

The [University of Göttingen support form](https://www.uni-goettingen.de/en/support%2B%26%2Bticket%2Berstellen/662190.html) and the [team's field inventory](../../HelpWise-DFD/01_real_form_data_elements.png) distinguish fields marked mandatory from advice to the requester. HelpWise adds the request length rule in FR-02.

| Form element | Required on source form | HelpWise validation and destination |
| --- | --- | --- |
| Name | Yes | Reject an empty name. Save in D2. |
| Institute, department or organisation | No | Optional text in D2. |
| Email | Yes | Require a nonempty, valid email address. Reuse the D2 contact by email and link D1 to that contact. The form recommends a reachable work address. |
| Phone | No | Optional contact value in D2. No format rule specified. |
| Subject (Betreff) | No | Optional text in D1. Include in the receipt. |
| Request | Unmarked | Require at least 15 characters after trimming for the check. Store the original description in D1. The form asks for full error messages. |
| Device number (Gerätenummer / RIN) | No | Optional inventory identifier in D1. The department prefix is guidance. |
| Privacy notice | Acceptance by submission | Display before submission. No separate consent field or stored flag. |
| Screenshot | Later reply only | Optional attachment in D5 with the reply under FR-10. Preserve file contents. |

Return all faulty field names together and leave stores unchanged on rejection. Preserve valid submitted values. Each accepted submission creates a separate open ticket with a unique increasing ID and creation time. Send one confirmation containing ID, creation time, subject and status.

## External entities and boundary

| Entity | Inputs to HelpWise | Outputs from HelpWise |
| --- | --- | --- |
| Requester (student or staff) | Sign-in assertion, form, own-ticket filter, reply with optional attachment, outcome and comment | Session, privacy notice, corrections, receipt, own cases and comments, questions, solution, closure or errors |
| Helpdesk agent | Filters, category choice, urgency, impact and technician choice | Matches, oldest unclassified case, categories, ranked cases and candidates, errors |
| Support technician | Case selection, notes, questions, cause and solution steps | Assignment, case details, reply and attachment, reopen notice with comment, errors |
| IT manager | Category, rule and technician edits, report period and filters | Change confirmations, volume and quality reports, errors |

**Authentication assumption.** FR-04, FR-09 and FR-12 require identity checks but specify no sign-in method. Process 1.1 assumes the requester presents a signed university identity assertion. HelpWise verifies it using configured university trust information. The university issues it outside the diagram, with no direct service call. No password field is added to the public form. Staff actions assume an existing authenticated role. Protected inputs carry the actor's session and relevant ticket ID. An email entered on the form alone cannot authorise access.

**Implementation note.** The prototype has no connection to a university sign-in service. It replaces the assertion with local accounts, hashed passwords and a session for all roles ([auth.py](../../auth.py)). The diagrams still show the planned assertion.

## Reading the diagrams

Green rectangles represent external entities, blue rounded boxes represent processes and paired gold lines represent stores. Repeated symbols refer to the same participant or store. Arrows carry data. A slash groups named flows sharing the same endpoints, including alternative outcomes. Rows describe exchanges that can occur at different times.

| Diagram | Scope |
| --- | --- |
| [Context](01_context.svg) | Process 0 and external exchanges only |
| [Level 0](02_level_0.svg) | Three processes sharing five stores |
| [Child 1.0](03_child_1.svg) | Authentication, submission and tracking |
| [Child 2.0](04_child_2.svg) | Classification, assignment, handling and reference data |
| [Child 3.0](05_child_3.svg) | Resolution, feedback and reporting |

### Process crosswalk

The three parents regroup the [original seven processes](../../HelpWise-DFD/03_level_0.png). The original references in the requirements remain valid for those earlier diagrams. Use the new numbers below within this set.

| New child | Original process | Requirement |
| --- | --- | --- |
| 1.1 | Identity prerequisite | Supports FR-04 and FR-12 |
| 1.2 | 1.1–1.2 | FR-01, FR-02 |
| 1.3 | 1.3–1.5 | FR-01, FR-03 |
| 1.4 | 6.1–6.3 | FR-04 |
| 2.1 | 6.1–6.3 and 2.1–2.2 | FR-05, FR-06 |
| 2.2 | 2.3–2.4 | FR-07 |
| 2.3 | 3.1–3.4 | FR-08 |
| 2.4 | 4.1–4.2 | FR-09 |
| 2.5 | 4.3 | FR-10 |
| 2.6 | 7.0 | FR-13, FR-14 |
| 3.1 | 4.4–4.5 | FR-11 |
| 3.2 | 5.1–5.4 | FR-12 |
| 3.3 | 6.1, 6.2, 6.4 | FR-15, FR-16 |

### Shared stores

- **D1 Tickets** holds ID, requester email, subject, description, device number, status, creation time, category, priority, due time, technician, assignment time, cause, solution steps and resolution time.
- **D2 Requesters** holds name, email, department and phone.
- **D3 Category and priority rules** holds categories and the mapping from urgency and impact to priority and response time.
- **D4 Technicians** holds staff identity, name, skills and availability.
- **D5 History** holds ticket ID, author, time, notes, questions, replies, attachments, feedback and old and new statuses.

## Balance and rule review

- **Balance.** Context exchanges match the external flows of level 0. Each child preserves its parent's external and store flows. Verified identity, validated submission and selected case details remain internal to the relevant child. D1 and D5 carry work between parents.
- **Black holes and miracles.** Every process receives and produces data. Each store has a writer and a reader. All external and store exchanges pass through a process.
- **Gray holes.** The following checks trace derived outputs to their inputs. No unexplained output was identified under the stated identity assumption. The system clock supplies timestamps and the current time.

| Process | Inputs supporting the result |
| --- | --- |
| 1.1–1.4 | Verified identity and D1 ownership restrict tracking. D2 supplies existing contact details. The validated form, last ID and clock support registration and confirmation. |
| 2.1–2.3 | D1 supplies creation order and outstanding workloads. D3 validates category and maps agent assessments to priority and response time. Due time equals creation time plus response time. D4 supplies availability and skills. The agent chooses from eligible staff ranked by unresolved workload. |
| 2.4–2.6 | D1 identifies the assigned technician and requester. Their messages supply D5 content. A question sets waiting for reply and the next work note restores in progress. Manager edits are checked against D3 and D4 before saving. |
| 3.1–3.2 | The assigned technician supplies both cause and steps. Only the owner of a resolved case may confirm closure or reopen it. Reopening keeps the technician and forwards the comment. |
| 3.3 | Filter D1 by creation period and optional category or technician. Count by category and take the median of resolution minus creation times for resolved cases, returning no data if none qualify. Compare resolution time or current time with due time for overdue cases. Count distinct matching ticket IDs with resolved-to-open transitions in D5. |

## Edit and reproduce

Edit the process rows and internal links in [generate.py](generate.py). From the repository root run `python docs/03_dfd/generate.py` with Python 3.10 or newer. It uses the standard library, checks flow balance, process inputs and outputs, store usage and XML syntax, and writes five scalable SVG diagrams. The gray-hole review above is manual.
