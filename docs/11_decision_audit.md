# Unit 10 · Pattern 6 · Decision Audit Log

## Purpose and accountability

The governance question is what the system proposed, what actually happened, who intervened and which evidence changed the decision mode. The SQLite table `decision_audit` implements D11 for the following actions. It starts at deployment. No synthetic history is backfilled.

| Requirement | Evidence | Responsible role |
|---|---|---|
| SR-12, D11 | Ordered, authenticated decision records and retention review dates | Service owner maintains the control. An independent auditor checks continuity. |
| SR-04, UC-19 | Reviewer approval, replacement article, handoff or information request linked to the original proposal | Helpdesk reviewer checks suitability and records the reason in the restricted review workflow. |
| SR-10, UC-22 | Monitoring cycle ID, source, alarm measures, previous and resulting mode, alert actions | Model owner investigates quality and drift. IT administrator handles service failures and escalation. |
| SR-11, UC-23 | Approved or refused recovery with administrator reference and check cycle | IT administrator requests recovery. The passing check remains mandatory. |
| SR-15 | Blocked suggestions remain distinguishable from issued articles. Separate high-stakes approval records stay in the operational workflow. | Service owner checks compliance with the two-person approval process. |

See [requirements](02_requirements.md), [oversight](09_human_oversight.md) and [monitoring](10_monitoring.md). This scope covers AI-form decisions and their controls. Conventional desk processing, individual offline evaluation predictions and attempted requests rejected before a decision are outside this chain. The recovery cycle is the evidence for the batch check. UC-24 reads incident signals. It does not deploy a model or modify a threshold.

## Reading a decision

Each row contains an integer sequence, previous hash, exact JSON payload and record hash. Every payload has a schema version, event type, UTC timestamp, optional actor pseudonym, retention interval and review date.

- A `decision` identifies the subject and ticket by separate keyed references. The input hash covers the exact redacted, trimmed issue text supplied to the decision path. Earlier incident state, article contents and account data are outside that hash. This record cannot reproduce all model inputs on its own.
- `model_article_id` and `similarity` describe retrieval. `confidence` is a calibrated probability when available. A missing probability is null with status `uncalibrated` for a match or `unavailable` without one. The default adapter gives a probability only for the evaluated model revision and article versions. The model version may be absent on skipped or failed calls. `model_status` distinguishes a match, unavailability, a pause and a skipped call.
- `recommended_outcome` and `article_version` describe the policy candidate. `method` identifies model or rules. `route`, `issued_article_id`, `fallback_status`, safety reason codes and the pause flag describe the result after commit-time checks. A changed catalog or mid-call pause can block a suggestion. A superseded result does not override earlier human action.
- A `review` is a new event with the same ticket and subject references. Compare proposed and selected article versions. An override with no selected article hands the ticket to staff. A request for information may precede another decision. The original pending entry stays unchanged. The written rationale stays in the operational review record under its access controls. `decision_id` and `reason_hash` link and protect it. `routing_reasons`, `contested` and `overridden` show why the case came to a person and whether the proposal was replaced.
- A `contest` records that the requester rejected a shown article or asked for a person instead. A `data_export` records a completed export of own data. Both are described in [governance patterns](12_governance_patterns.md).
- A `catalog_change` records that an administrator added, edited or withdrew an article on the knowledge base page, with article ID, version and approval. The text of the article is not included. Imports from the command line are not recorded.
- A `mode_change` records a transition between AI and fallback. Another alarm while paused or a completed recovery check with failing results produces a `mode_check`. Alert acknowledgements, escalations and resolutions have separate `alert` events. Automatic alarms have no human actor. Use the cycle ID to inspect measures, limits and recovery evidence. No ticket subject applies to system events.

The application writes each event in the same SQLite transaction as the action. The initial recoverable ticket already exists before retrieval. If audit insertion fails, the article, review or mode change rolls back. A failed monitoring transaction can therefore leave the previous AI mode active. Treat write failures as incidents and suspend service externally if necessary.

## Verify and preserve evidence

An administrator can start the same check on the page **Audit log** (`/admin/audit`), with an optional earlier checkpoint. The page shows the result, the current checkpoint and the latest 50 records with shortened pseudonyms.

From the repository root, with the application's database and original key available, run

```sh
python -m flask --app app verify-audit
```

The command also compares every linked reviewer decision with its record. A successful run prints one checkpoint in the form `sequence:record_hash`. Preserve it in an independently controlled append-only location at each daily review and before database maintenance. Check that the database path is the intended one. A new empty log has sequence zero and 64 zeroes. On the next review substitute the earlier saved value in

```sh
python -m flask --app app verify-audit --checkpoint "<previous-sequence>:<previous-hash>"
```

The previous checkpoint must be present even if new records have been appended. The command exits nonzero on verification failure. Preserve the database, journal, key and previous checkpoints securely. Escalate to the IT administrator and independent auditor, investigate affected decisions, and validate a trusted backup before resuming. Never repair a mismatch by rewriting hashes. The verifier checks integrity and continuity. It cannot establish that a logged decision was fair or correct.

For authorized local inspection, use a read-only database connection and select the few fields needed. For example, this query follows the latest decision and review on a ticket without disclosing input text.

```sql
SELECT sequence, json_extract(payload,'$.timestamp') AS utc,
       json_extract(payload,'$.event') AS event,
       json_extract(payload,'$.recommended_outcome') AS proposal,
       json_extract(payload,'$.reviewer_outcome') AS reviewer_outcome,
       json_extract(payload,'$.selected_article_id') AS selection
FROM decision_audit
WHERE json_extract(payload,'$.ticket_ref') = :ticket_ref
ORDER BY sequence;
```

## Integrity, privacy and remaining risks

SQLite serializes the write transactions. Triggers reject edits, deletes, replacement and out-of-order inserts. The first previous hash is 64 zeroes. HMAC-SHA256 authenticates the domain `audit-v1`, a NUL separator, decimal sequence, colon, previous hex hash, colon and the exact UTF-8 payload. The writer uses sorted keys, compact JSON and finite numbers. Verification scans in order from genesis, checks links and hashes, then compares the count with SQLite's AUTOINCREMENT high-water mark. Appending checks the tail only. Run full verification regularly.

Separate HMAC domains for subject, actor, ticket, input and written reason prevent using plain email or input hashes for linkage. The chain excludes descriptions, contact details, explanations, comments, questions, answers and free-text reasons. Stable pseudonyms, identical input hashes, timestamps and rare decisions still allow correlation. Restrict database and backup access. Operational tables have separate access and retention needs.

The local demo generates a persistent random 32-byte binary key beside the database with suffix `.audit-key`. Keep it out of version control. For deployment set `HELPWISE_AUDIT_KEY_FILE` to a pre-provisioned random 32-byte binary key in protected storage before first use. Share the same key across workers and restores. Restrict access through OS permissions and keep an independently protected backup. The session secret rotates separately. A lost key prevents verification. Changing the key requires a controlled chain transition and preservation of the previous verification material.

A privileged database operator can bypass triggers or restore both the rows and sequence counter. External checkpoints detect rollback past a witnessed prefix. Changes after the latest checkpoint, compromise of the application or signing key, missing events from direct database activity, and incorrect host time remain risks. The prototype has no independent time authority, automatic checkpoint publication or protection against a compromised writer.

## Retention assumption

The proposed classroom policy is a review **365 days** after each event, measured in UTC. This is a design assumption pending university approval. The privacy lead and records owner should confirm the period, access, holds and backup expiry before using real data. The review date does not delete individual events. The prototype retains them until an authorized operator acts. Plan whole-chain archival, a verified final checkpoint, successor chain and approved disposal of expired archives and keys after holds end. Automated rotation and disposal are outside this prototype. Erasing operational text leaves pseudonymous audit evidence and does not make the remaining data anonymous.

Run `python -m pytest tests/test_audit.py tests/test_alarms.py` to exercise the controls on disposable data.
