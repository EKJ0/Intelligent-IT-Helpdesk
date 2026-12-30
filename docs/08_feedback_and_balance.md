# Solution feedback and balance of incoming tickets

This part covers SR-13 and SR-14. Both use the events described in [input acquisition](07_input_acquisition.md).

## Solution feedback (SR-13)

A signed-in requester can give one answer to a recommended article. It works for articles from the AI demo and from the [rule-based baseline](06_baseline.md). The code is in [feedback.py](../feedback.py).

| Answer | Input event | AI demo ticket | Support form ticket |
| --- | --- | --- | --- |
| `helpful` | `solution_helpful` | Status resolved | Status closed, the article is saved as the solution |
| `failed` | `solution_failed` | Handed over to staff | Stays in the staff queue, the answer appears in the history |
| `needs_human` | `human_requested` | Handed over to staff, also possible if no article was found | Stays in the staff queue, the answer appears in the history |

**Handover.** The AI demo ticket becomes a normal open ticket. It appears in the triage list of the helpdesk with a support queue, the shown article and the comment. The category that came from the article is removed, so staff classify it. The requester gets a notice and can follow the ticket in the desk. Before this change, a failed article only changed a status that staff could not see.

No second article is suggested automatically, and the answer does not change the model or its threshold. It does change the next decision, as described [below](#closed-feedback-loop).

### Closed feedback loop

An **incident** is a problem of one person. Tickets belong to the same incident if the text is the same, ignoring case and spaces, or if the requester enters the ID of an own earlier ticket. Before each decision, `incident` in [signals.py](../signals.py) reads the stored answers:

| Input from earlier answers | Effect on the next decision |
| --- | --- |
| Articles that failed since the incident was last solved | Model and rules leave them out. A reviewer cannot release them either (HTTP 409). |
| Any earlier failure, also of a technician's solution | Reason `contested`, so a person checks the suggestion |
| A person was requested and the incident is not solved | Reason `human_requested`, so a person checks the suggestion |
| `helpful` or `solved` | Ends the incident. Nothing is excluded any more, but earlier failures still lead to a review. |

Each step changes stored data. A shown article sets the ticket status to `solution_suggested` and adds a recommendation. A held suggestion keeps the status `escalated` and fills the waiting review. The answer then sets the status to resolved, closed or open.

The support form also leaves out failed articles, but only if the signed-in person owns the email address. A visitor could otherwise find out something about earlier tickets.

`python -m scripts.feedback_cycles` runs [five connected cycles](../scripts/feedback_cycles.py) with the real routes:

| Cycle | Input | Decision | Feedback |
| --- | --- | --- | --- |
| 1 | Nothing | Article 1 is shown | It worked, ticket resolved |
| 2 | Incident solved | Article 1 is shown again | It failed, ticket goes to staff |
| 3 | Article 1 excluded | Another article is held, and the helpdesk releases it | It failed, ticket goes to staff |
| 4 | Both articles excluded | Held, and the helpdesk passes it to a technician | The technician's solution worked, ticket closed |
| 5 | Nothing excluded, two failures | Article 1 is held for a person | Person requested, ticket goes to staff |

The script stops with an error if a decision ignored earlier feedback. The tests are in [test_feedback_loop.py](../tests/test_feedback_loop.py).

**Limits.** A reworded text without the earlier ticket ID counts as a new incident. Solving one ticket ends the incident for later decisions, but other tickets about it stay open until staff close them.

### What is stored

| Table | Content |
| --- | --- |
| `recommendations` | Ticket, article ID and version as shown, method (`model`, `rules` or `human` if a reviewer chose another article), similarity |
| `signals` | The new input event with time, source and counts |
| `feedback` | Answer, comment, next action, and links to the ticket, recommendation and signal |

Recommendations are recorded from this version on. Answers to older tickets are saved without this link.

**Duplicates.** Each ticket accepts one answer. A second one is rejected with HTTP 409 and changes nothing. A database lock and a unique ticket ID also cover two clicks at the same moment. Answer, event and next action are saved together or not at all.

Feedback on a technician's solution (`solved` or `not solved`) still follows FR-12.

## Balance of incoming tickets (SR-14)

The check shows whether one group dominates the new tickets or is missing. Results from such a sample would mostly describe the dominant group. The code is in [smart/imbalance.py](../smart/imbalance.py).

| Distribution | Groups | Origin |
| --- | --- | --- |
| Category | The nine support queues | Set by the baseline rules when a ticket arrives. It is an estimate, not a category confirmed by staff. |
| Channel | `desk` (support form) and `ai_demo` | Source of the submission event |

The expected shares are in [input_reference.json](../input_reference.json). **They are a team assumption: all groups are equal. They were not measured at a university.** Change the weights when real, anonymised numbers are available.

### Rules

For each distribution the system counts the tickets of the last 30 days.

| Result | Condition |
| --- | --- |
| `not_enough_data` | Fewer than 50 tickets. No flags are set. |
| `over_represented` | Share of the group is more than 25 percentage points above its expected share |
| `missing` | The group has no ticket, although at least 5 were expected |
| `balanced` | Enough tickets and no flag |

**Example.** With 50 tickets, an expected VPN share of 11% and 20 VPN tickets, the share is 40%. The difference is 29 points, so VPN is flagged.

The limits are team choices and can be changed in `.env`:

| Setting | Default |
| --- | --- |
| `HELPWISE_IMBALANCE_MIN_SAMPLE` | 50 |
| `HELPWISE_IMBALANCE_WINDOW_DAYS` | 30 |
| `HELPWISE_IMBALANCE_MAX_EXCESS` | 0.25 |

**False flags.** If 50 tickets really came from equal groups, a calculation with the binomial distribution gives at most about a 2.5% chance that any category is flagged as missing. A false `over_represented` flag has a chance below 0.1% in both distributions.

### Where the flags appear

Administrators see them on the start page under "Balance of incoming tickets" and in `GET /api/dashboard` as `input_balance`. The values are calculated from the stored events on each request and are separate from the [monitoring cycles](10_monitoring.md).

A flag is only a notice. It does not switch off the AI, because an uneven mix is not proof of wrong suggestions.

## Limits

- Tickets from before the signal table or without a support queue are not counted. Tickets without a queue are shown as `unknown`.
- Many tickets from one person can cause a flag. The check does not look at single users.
- SR-06, the balance of labelled training examples, is a different check and is not built yet.

Tests: [test_feedback.py](../tests/test_feedback.py) and [test_imbalance.py](../tests/test_imbalance.py).
