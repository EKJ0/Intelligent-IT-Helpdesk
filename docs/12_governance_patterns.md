# Governance patterns from Unit 10

The team selected three patterns. Each one is part of the running application and has its own tests. The [law map](../README.md#governance-patterns-and-law-map) shows the related articles, risks and accountable roles.

| Pattern | Requirement | Code | Tests |
| --- | --- | --- | --- |
| 4 Data Export API | SEC-05, UC-26 | [data_export.py](../data_export.py), [oversight.py](../oversight.py) | [test_pattern_4_data_export.py](../tests/compliance/test_pattern_4_data_export.py) |
| 6 Decision Audit Log | SR-12 | [smart/audit.py](../smart/audit.py), [description](11_decision_audit.md) | [test_audit.py](../tests/test_audit.py) |
| 7 Human Review | SR-04, UC-19 | [smart/review.py](../smart/review.py), [feedback.py](../feedback.py), [schema.sql](../schema.sql) | [test_pattern_7_human_review.py](../tests/compliance/test_pattern_7_human_review.py) |

[test_all_patterns.py](../tests/compliance/test_all_patterns.py) follows one case through all three. GitHub Actions runs these tests in the separate job **Governance compliance** on every push and pull request ([workflow](../.github/workflows/tests.yml)). They can be run locally:

```bash
python -m pytest tests/compliance tests/test_audit.py
```

## Pattern 4: Data Export API

A signed-in person opens `GET /api/export`, or **Download my data (JSON)** on the start page or in the ticket desk. The answer is the file `helpwise-export.json`.

| Part | Content |
| --- | --- |
| `profile` | Email, name, role, contact details from the support form, and the own technician record if there is one |
| `tickets` | All own tickets with text, status, category, priority, solution and history. Files are listed with their download address. |
| `feedback` | Answers to suggested articles and to the solution of a technician |
| `ai_decisions` | For each ticket: article shown, method (model, rules or human), similarity, model version, explanation, routing reasons and steps of the human review |

**Access.** The account comes only from the session. The address has no field for another person, and a request with any parameter is refused with 403. All roles can export, but staff also get only their own data and not the tickets they work on.

**Limits.** Each account can export 5 times in one hour (`HELPWISE_EXPORT_LIMIT`, 1 to 100). After that the answer is 429 with `Retry-After`. The count is stored in SQLite, so a restart or parallel requests do not avoid it.

**Log.** The table `export_requests` stores account, time and result (`exported`, `rate_limited`, `refused`) of every request by a signed-in account. A request without sign-in gets 401 and is not logged. A completed export is also an event in the audit log. If the log cannot be written, no data is sent.

**Not included, and why:**

- Names and email addresses in the ticket history are replaced with "IT support", because they are data of other people. Free text written by staff is exported as it is.
- The written reason of a reviewer is internal. The export only says that a reason was recorded. The team should confirm this choice, because a person could ask for it separately.
- While a proposal is withheld for review or the review is withdrawn, the export says `proposal_withheld` and does not name the article. Otherwise the export would bypass the review.
- Password hash, sign-in counters, notices, input signals and requests for high-stakes actions are not included. A full answer to an access request needs a check by a person.

The public form accepts any email address without proof. A ticket that somebody else submitted with this address therefore also appears in the export, as it does in the ticket desk.

## Pattern 7: Human Review

The [review queue](09_human_oversight.md) already required a person and a written reason. It is now linked to the audit log:

| Event in the audit log | When | Link |
| --- | --- | --- |
| `review` | A reviewer approves, overrides or asks a question | Decision ID, routing reasons, `contested`, `overridden`, proposed and selected article, and a keyed hash of the written reason |
| `contest` | The requester says that a shown article failed, or asks for a person | Contested article, who chose it (`model`, `rules` or `human`) and the state of the review |

Decision, reason and audit event are saved in one transaction. If one part fails, nothing is saved. The reviewer sees the number of the audit record next to each decision.

**Preserved.** Rules in the database refuse to change, delete or replace a saved decision, its reviewer or its reason, and to change the routing reasons of a review. A new decision is added and never replaces the older one. Erasing the text of a ticket keeps the reasons.

**Verified.** The audit log holds only a hash of the reason, so it contains no free text. The command compares every decision with its record:

```bash
python -m flask --app app verify-audit
```

It fails if a reason, reviewer, decision, article or routing reason was changed, or if a decision or its record is missing, even if somebody removed the database rules first. The [limits of the audit log](11_decision_audit.md#integrity-privacy-and-remaining-risks) apply here too.

**Limits.** Decisions from before this link have no record and cannot be verified. They are accepted if they are older than the first linked decision. A negative demo answer hands the ticket to staff. A contested proposal before release enters review. The support form without AI is outside the audit log.
