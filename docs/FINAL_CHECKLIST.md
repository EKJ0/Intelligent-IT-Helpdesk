# Final submission checklist

Checked on 31 December 2026 against the 11 items and the marking rubric of the SISE Group Project. The status is the team's own check and does not predict marks.

- **Met:** the evidence exists and was run or inspected in this audit.
- **Met, with a limit:** it works, and the note names a restriction.
- **Open:** not verified yet, or a step for the team.

## Part A: Design

| Item and criterion | Status | Evidence |
|---|---|---|
| 1 Normal path | Met | State diagram in [problem framing](01_problem_framing.md#conventional-helpdesk), `ACTIONS` in [lifecycle.py](../lifecycle.py), [test_transitions.py](../tests/test_transitions.py) |
| 1 Deviation | Met | Column "When the normal path fails" in the same section |
| 1 Quantitative and qualitative lens | Met | [Observations](01_problem_framing.md#quantitative-and-qualitative-observations) |
| 2 At least 12 functional requirements with IDs | Met | FR-01 to FR-16 in [requirements](02_requirements.md#3-conventional-functional-requirements) |
| 2 Traced to sources and checked for quality | Met, with a limit | [Sources](02_requirements.md#1-sources) and [quality checks](02_requirements.md#4-quality-checks). The sources are public forms and guides. There was no interview. |
| 3 Real form | Met | [Field table](03_dfd/README.md#data-elements-of-the-real-form), compared with the public form on the day of the audit |
| 3 Context, Level 0 and at least 3 child diagrams | Met | [Context](03_dfd/01_context.svg), [Level 0](03_dfd/02_level_0.svg), five child diagrams in [03_dfd](03_dfd/README.md) |
| 3 Balanced, no black holes, miracles or gray holes | Met, with a limit | `python docs/03_dfd/generate.py` reports balanced boundaries. It cannot judge the meaning of a label. |
| 4 Use case diagram with at least 12 use cases | Met | [28 use cases](04_uml/01_use_case.svg) |
| 4 At least 4 sequence diagrams, including call and fallback of the AI | Met | Six diagrams in [04_uml](04_uml/README.md). The AI call and fallback are in [SD-4](04_uml/05_sequence_article_recommendation.svg). |
| 4 Class diagram with multiplicity | Met | [Class diagram](04_uml/07_class.svg). Every table of [schema.sql](../schema.sql) appears in it. |
| 4 Use case narratives | Met | [Narratives](04_uml/use_case_narratives.md) |
| 5 Not-smart traits | Met | [Table](05_smart_architecture.md#not-smart-traits-of-the-conventional-helpdesk), added in this audit |
| 5 PEAS, environment and agent type | Met | [Architecture](05_smart_architecture.md#agent-type-and-boundary) |
| 5 Agent loop with review and fallback that matches the modules | Met | [Runtime path](05_smart_architecture.md#runtime-path) |

## Part B: Build

| Item and criterion | Status | Evidence |
|---|---|---|
| 6 Signal captured, trigger from 3 candidates | Met | `record` in [signals.py](../signals.py), [choice of trigger](07_input_acquisition.md#choice-of-trigger), [test_signals.py](../tests/test_signals.py) |
| 6 Source stored with each record | Met | Column `source` in [schema.sql](../schema.sql), `test_sr01_desk_submission_and_missing_inputs` |
| 6 Derived signal | Met | Description length, repeated incidents and failed solutions, `test_sr01_feedback_becomes_previous_failure` |
| 6 Imbalance flag | Met | `check` in [smart/imbalance.py](../smart/imbalance.py), `test_dashboard_reports_flags_from_real_submissions` |
| 6 Drift over time | Met | `stability` (PSI) in [smart/measures.py](../smart/measures.py), stored for each cycle. `python -m scripts.alarm_scenario` shows a change from 0.131 to 0.414. |
| 7 Black box behind an adapter, choice justified | Met | `SemanticAdapter` in [smart/adapter.py](../smart/adapter.py), [model and adapter](../README.md#model-and-adapter), [contract tests](../tests/test_adapter_contract.py) |
| 7 Confidence returned | Met, with a limit | `calibrate` in [smart/retrieval.py](../smart/retrieval.py), `test_only_the_evaluated_model_gives_a_probability`. The value is empty after an error, or if the model, an article version or the first choice changed. |
| 7 Low confidence goes to the review queue | Met | `assess` in [smart/policy.py](../smart/policy.py), `test_low_confidence_waits_for_a_person`, [browser steps](13_sise_demonstration.md#low-confidence-in-the-browser) |
| 7 Fallback to a baseline without AI | Met | [baseline.py](../baseline.py), [test_fallback.py](../tests/test_fallback.py): missing model, timeout, unusable output, unsure model |
| 7 Evaluation: calibration | Met | `fit` in [smart/calibration.py](../smart/calibration.py), `python -m evaluation.run --check`. Calibration error 0.056 on 46 held-out cases. |
| 7 Evaluation: beats the baseline | Met, with a limit | `better` in [evaluation/run.py](../evaluation/run.py), `test_complete_system_against_the_rules`. Automatic decisions are **equal** to the rules (38/46). The advantage is the correct article for the reviewer: 29 of 30 cases instead of 22. The model alone is less accurate (34/46). |
| 8 Action changes state | Met | `apply_decision` in [tickets.py](../tickets.py), `submit` in [feedback.py](../feedback.py) |
| 8 Result is the next input | Met | `incident` in [signals.py](../signals.py), `test_same_text_gets_a_decision_that_depends_only_on_feedback` |
| 8 Script with at least 3 cycles | Met | `python -m scripts.feedback_cycles` runs five cycles |
| 8 Grid, human approval of high-stakes actions | Met | [Grid](../README.md#stakes-and-reversibility), [stakes.py](../stakes.py), `decide` in [approvals.py](../approvals.py), [test_oversight.py](../tests/test_oversight.py) |
| 9 At least 4 of 7 measures with alarm lines | Met | Six measures in [smart/measures.py](../smart/measures.py), limits in [config.py](../config.py). The slice gap is not implemented. |
| 9 Alarm notifies and triggers the fallback | Met, with a limit | `run_cycle` in [smart/monitoring.py](../smart/monitoring.py), `test_alarm_to_fallback_to_recovery`. The notification is an inbox entry in the application, not an email. |
| 9 Chart across cycles | Met | `/monitoring`, [static/monitoring.js](../static/monitoring.js), `test_page_has_a_chart_for_every_measure` |
| 10 Three Unit 10 patterns | Met | [data_export.py](../data_export.py) (4), [smart/audit.py](../smart/audit.py) (6), [smart/review.py](../smart/review.py) (7) |
| 10 One test for each pattern | Met | [Pattern 4](../tests/compliance/test_pattern_4_data_export.py), [Pattern 6](../tests/test_audit.py), [Pattern 7](../tests/compliance/test_pattern_7_human_review.py) |
| 10 Compliance check in CI | Met | Job "Governance compliance" in [tests.yml](../.github/workflows/tests.yml) |
| 10 Law map and accountable role | Met, with a limit | [Law map](../README.md#governance-patterns-and-law-map). It is a student assessment and no legal advice. |
| 11 Every requirement ID has a test | Met | Test names contain FR_01 to FR_16: [test_lifecycle.py](../tests/test_lifecycle.py), [test_reports.py](../tests/test_reports.py) |
| 11 Green CI on the final commit | **Open** | The last pushed commit `0a390e9` is [green](https://github.com/EKJ0/Intelligent-IT-Helpdesk/actions/runs/52958357428). The changes of this audit are not part of it. Check the run again after the final push. |

## Deliverables and rules

| Requirement | Status | Evidence |
|---|---|---|
| Repository with code, configuration, tests and CI | Met | Repository root |
| README: how to run, model choice, action grid, law map | Met | [README](../README.md) |
| Design documents for Part A in `/docs` | Met | [docs/README.md](README.md) |
| Work of both members visible, at least 12 proper commits | Met, with a limit | `git shortlog -sn` shows 17 and 14 commits. The assessor decides which ones count as proper. |
| Topic confirmed by the instructor | **Open** | Cannot be checked in the repository |
| Live demo with all members, individual oral exam | **Open** | Use the [demonstration guide](13_sise_demonstration.md) and [feature traceability](feature_traceability.md) |

## Technical checks

| Check | Result |
|---|---|
| Fast tests | 508 passed on Python 3.12 and on 3.14 |
| Tests with the real model | 9 passed on Python 3.14 |
| Demonstration `python -m scripts.sise_demo` | PASS with the real model: three connected requests, alarm, fallback, recovery, 15 verified audit events |
| Evaluation with the real model | All 92 recorded decisions reproduced |
| Clean installation | Fresh copy and new environment on Python 3.14: `pip check` clean, server starts, database and 17 approved articles are created |
| Permissions | `test_every_other_route_needs_sign_in` checks all routes. On the running server, private routes without sign-in answered 401 or redirected to the sign-in page. |
| Dependencies | `transformers` 5.24.1 had a known vulnerability (CVE-2026-145808) in a server mode that HelpWise does not use. Updated to 5.25.0. `pip-audit` then found no known vulnerability. |
| Links | No broken local link or section link. The external sources of the requirements and the model page answered. EUR-Lex blocks automated checks, so its six links need one manual click. |
| Diagrams | All 15 SVG files are valid. The UML files were drawn again from their sources without a difference in text. |
| Obsolete code | Unused imports and one outdated scenario setting removed. No other unused module, template or static file found. `HelpWise-DFD/` holds the earlier diagrams and is kept as history. |
| Secrets and local data | No key, `.env` or database is tracked. An early commit contains a `helpwise.db` with one synthetic ticket. Removing it would need a rewrite of the history. |

## Problems found and fixed in this audit

1. **Confidence was always empty in the live application.** The recorded calibration is now applied, and the model revision is pinned.
2. **An unsure model held back articles that the rules would have shown.** Pausing the AI therefore showed more correct articles (22 of 30) than using it (10 of 30). If both name the same article, the rules now decide. Safety rules, failed solutions and spot checks still require a person.
3. **A working model could not pass the recovery check with the default limits.** The limits now fit the complete process: recall 0.65, escalation 0.65 and p95 500 ms.
4. The list of not-smart traits and the field table of the real form were missing in the current documents.

## Before the presentation

1. Commit and push, then open the Actions page and check that all jobs of the final commit are green.
2. Start the application early and load the model as described in the [browser steps](13_sise_demonstration.md#low-confidence-in-the-browser). The first request after a start can exceed the limit of five seconds.
3. Run `python -m scripts.sise_demo` once on the computer of the presentation.
4. State the limits openly: small synthetic data set, automatic decisions equal to the rules, and a decision rule and alarm limits that were adjusted after the held-out cases had been seen.
