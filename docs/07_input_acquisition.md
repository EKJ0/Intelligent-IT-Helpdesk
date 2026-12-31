# Input acquisition (SISE item 6)

[SR-01](02_requirements.md) connects FR-01 submission and FR-12 feedback to the input stage of the [agent loop](05_smart_architecture.md). In the [UML](04_uml/README.md) this supplies the trigger, source and text length for UC-20 and incident context for UC-24. A signal describes an observed event. It makes no claim that a prediction was made.

## Choice of trigger

| Candidate | Information available | Benefit and limitation | Decision |
| --- | --- | --- | --- |
| New IT ticket | Description, submission time, ticket ID and prior similar requests | Available before the first decision for every accepted request. Descriptions may omit the cause. | Primary trigger for acquisition and, on the AI route, semantic retrieval. |
| Failed solution feedback | Ticket, unsuccessful outcome and article or resolution history | Direct evidence that the previous attempt failed. It arrives later and only when the requester responds. | Subsequent input. Record the failure and keep the existing escalation or reopening action. |
| Scheduled monitoring | Time window, labelled results and service statistics | Can identify changes across many requests but cannot provide timely advice for a specific new ticket. | Reserved for monitoring. No scheduler is introduced. Reading the dashboard creates no ticket signals. |

## Event flow

1. Validate the request. Reject missing, non-text or short descriptions (fewer than 15 trimmed characters). The conventional form also validates contact fields. Invalid submissions produce no ticket or signal.
2. [signals.py](../signals.py) masks recognizable secrets before storage. [tickets.py](../tickets.py) and [lifecycle.py](../lifecycle.py) write one submission event in the ticket transaction. A unique index prevents a second submission event for that ticket.
3. For the authenticated AI demo, [app.py](../app.py) passes only the sanitized description to the existing recommendation policy. The initial ticket is saved as escalated with a waiting [review](09_human_oversight.md) before inference, so model failure cannot lose the request. A successful decision updates that ticket. If only redaction markers remain, retrieval is skipped.
4. Conventional submissions run the [offline baseline](06_baseline.md) independently. A redaction marker retains the S1 security handoff. The conventional form never invokes the model.
5. Accepted feedback adds a signal in the same transaction as the outcome. A failed recommendation or a request for a person hands the demo ticket to the staff desk ([details](08_feedback_and_balance.md)). A rejected staff solution reopens the conventional ticket. Both contribute to later failure counts. They also change the [next decision](08_feedback_and_balance.md#closed-feedback-loop) on the same incident. No automatic retry, retraining or scoring change occurs. Missing feedback is unknown.

## Signal record

The [SQLite schema](../schema.sql) adds `signals` to existing databases without manufacturing past events. The application derives metadata from stored tickets and accepted actions. Clients cannot supply counts or override event metadata.

| Field | Meaning |
| --- | --- |
| `id`, `ticket_id` | Unique event ID and link to its ticket. |
| `source` | `desk` for the full support form or `ai_demo` for the authenticated description-only workflow. |
| `event_type` | `ticket_submitted`, `solution_failed` (failed or not solved), `solution_helpful` (helpful or solved), or `human_requested` (the requester wants a person). |
| `occurred_at` | Server UTC timestamp in ISO 8601 format. Submission uses the ticket creation time. |
| `history_id`, `article_id` | Desk events link to the exact creation or feedback history entry. Article IDs identify baseline hints at submission or the recommended article at article feedback. The initial AI signal precedes article selection. |
| `description_length` | Character count after masking and trimming, including internal spaces. |
| `incident_key` | SHA-256 digest of the masked, case-folded description with whitespace collapsed. A follow-up ticket gets the key of the earlier ticket. Used for equality comparisons. |
| `repeated_incident_count` | Other recorded submissions with the same source, requester email and incident key at event time. |
| `previous_failed_solutions` | Earlier failure events in that same group, including earlier unsuccessful resolutions of this ticket. The current outcome is excluded. |

For example, a synthetic first submission has counts (0, 0). Its first failure also has (0, 0). A second matching submission has (1, 1). Reworded descriptions may be missed and identical wording can describe different incidents. The public form's email is self-reported, so desk counts are kept separate from authenticated demo counts.

## Privacy and checks

The signal table contains no free text or contact details. The incident digest and ticket link still permit correlation. Treat this data as sensitive. The AI receives no separate requester fields, comments or attachments.

The redactor covers common labelled credentials, authorization headers, token formats, URL credentials and private-key blocks. For labelled secrets it masks the rest of the line, which may also remove useful context. It processes new descriptions, form subjects and resolution feedback comments. It cannot guarantee detection of arbitrary secrets or personal details embedded in prose. It does not scan old records or uploaded files. Use synthetic or properly anonymized examples.

Run `python -m pytest tests/test_signals.py tests/test_lifecycle.py tests/test_baseline.py`. The [signal tests](../tests/test_signals.py) inspect the text reaching retrieval, event timing, missing fields, requester isolation, repeat counts and failed feedback. The [lifecycle tests](../tests/test_lifecycle.py) verify links to reopening and closure history.
