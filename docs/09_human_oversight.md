# Decision engine and human oversight

This part covers SR-03, SR-04 and SR-15. The AI may only suggest an article. A person decides in uncertain and risky cases, and nothing in HelpWise runs a high-stakes action automatically.

| Part | Content |
| --- | --- |
| [smart/policy.py](../smart/policy.py) | Decision engine |
| [smart/review.py](../smart/review.py) | Review queue and decisions of the reviewer |
| [approvals.py](../approvals.py) | Requests and approval of high-stakes actions |
| [oversight.py](../oversight.py) | Routes and role checks |
| [staff_pages.py](../staff_pages.py) | Pages for reviews (`/desk/reviews`) and approvals (`/admin/approvals`) |
| [test_oversight.py](../tests/test_oversight.py) | Tests |

## Decision engine (SR-03, SR-04)

The model and the [rule-based baseline](06_baseline.md) both check the text. If the model is certain, its article is used. If the model fails, exceeds its timeout (default five seconds) or is uncertain, the article of the matching rule is used instead. The article is shown directly only if none of these reasons applies:

| Reason | Condition |
| --- | --- |
| `unsafe` | A stop rule S1 to S6 matches (for example security, passwords, data loss or danger), or this version of the article is not on the low-risk list of the baseline |
| `low_confidence` | A returned match falls below the configured threshold (default 0.70) or its approved version no longer matches. It does not apply if the rules name the same article on their own. That article is then shown as a rule suggestion, as it would be without the model. |
| `contested` | A qualifying model match and a rule name different articles, the usual steps were already tried (S7), or a solution already failed for the same [incident](08_feedback_and_balance.md#closed-feedback-loop) |
| `human_requested` | The requester asked for a person, and the incident is not solved |
| `no_recommendation` | Neither the model nor the rules name an article |
| `spot_check` | Random selection of suggestions without any other reason. The default share is 10%, set with `HELPWISE_SPOT_CHECK_RATE`. |
| `no_decision` | Initial placeholder retained after interruption or a blocked automatic release |

If the model fails or the AI is [paused](10_monitoring.md), and exactly one low-risk rule matches, that article can be released only if all other checks pass, including the spot check.

The similarity is not a probability. The reviewer also sees the confidence, a probability from the [recorded calibration](../evaluation/README.md). It is estimated on 46 synthetic cases and is missing if the model, an article version or the first choice changed. The decision uses the similarity. 0.70 corresponds to a confidence of 0.76. The threshold and the spot-check share are team choices and have not been validated.

## Review queue (SR-04)

Every AI ticket is saved together with a waiting review. The review is removed only when the engine finds no reason for it. If the program crashes, the ticket therefore stays in the queue. The queue is stored in SQLite and survives a restart.

The requester only learns that a person checks the request. The article and the reason are not shown.

The helpdesk role sees the request, the suggested article, similarity, explanation and reasons. Each decision needs a written reason with at least 10 characters:

| Decision | Result |
| --- | --- |
| Approve | The article is shown to the requester. This is refused if the article was changed or withdrawn in the meantime. |
| Override | Another approved article is shown, unless it already failed for this incident, or the ticket goes to the staff desk without an article |
| Request information | The requester gets a question. After the answer, the ticket waits for the reviewer again. |

Each decision is linked to the [audit log](12_governance_patterns.md#pattern-7-human-review) and cannot be changed later. If the requester rejects a shown article or asks for a person, this is logged as a contested decision.

A second decision on a finished review is rejected. A requester who has not answered can ask for a person during review or after a suggestion. This withdraws an open review and hands the ticket to the desk.

## High-stakes actions (SR-15)

The [grid in the README](../README.md#stakes-and-reversibility) places all actions by stakes and reversibility. These two are high-stakes and hard to reverse:

| Action | Why it needs approval |
| --- | --- |
| `unlock_account` | It opens access to an account, and the request could come from somebody else |
| `erase_ticket_text` | It cannot be undone |

1. A helpdesk agent, or the technician assigned to the ticket, requests the action with a reason. It is saved as `pending` and changes nothing.
2. An administrator approves or rejects it with a reason. Nobody can decide on an own request, even after a role change.
3. Only an approval runs the action. If it fails, all changes are undone and the request stays pending.

Both actions affect only data inside HelpWise. There is no connection to university accounts. The unlock action needs a ticket from the staff desk and a local student or staff account. Erasing removes description, subject, cause, solution steps, history texts, files, comments, questions, answers and notices. It keeps name, contact details, device number, status, times and the written reasons for decisions. Do not write private details into a reason. Copies of the database file, such as backups, are not changed.

## Protection in the database

Rules in [schema.sql](../schema.sql) also refuse these changes if the program has a mistake:

- showing an article while its review is open,
- approving or overriding a review without a saved decision and reason,
- deleting a review that has a routing reason, or changing this reason,
- changing, deleting or replacing a saved decision, its reviewer or its written reason,
- running an action without a second person and a reason, or saving it as already executed.

A person with direct access to the database file could still remove these rules.

## Limits

- All reviews share one queue. There is no assignment to a certain reviewer and no time limit.
- Only article suggestions are reviewed. SR-02 derives a category link from a released article. Desk classification stays with staff.
- Operational records retain person, time and reason. The [decision audit log](11_decision_audit.md) links pseudonymous review outcomes to the original decision and checks the written reason against a keyed hash (SR-12).
- The first request after a start can exceed the time limit, because the model must be loaded. The rules or a person then take over.
