# SISE monitoring cycles

Sign in as an administrator and open **Monitoring dashboard**. Opening the page only reads existing records. Each measurement button saves one new cycle and evaluates its alarms. There is no scheduler. Both measurement actions can pause semantic retrieval. Eligible rule suggestions remain possible.

## Two distinct populations

- **Replay held-out benchmark** (`POST /api/demo/evaluate`) reads the 46 recorded semantic decisions, synthetic targets, calibrated probabilities and per-call timings in [results.json](../evaluation/results.json). It recomputes the measures from rows, ignoring the summary. It reproduces the benchmark's thresholded AI, without the live safety policy. Repeating it checks the same evidence. To measure another run, follow the [evaluation instructions](../evaluation/README.md) and replace the report after checking it.
- **Measure recent tickets** (`POST /api/monitoring/cycles`) snapshots up to 46 most recent completed AI-form decisions by descending ticket ID, including rules fallback, review and degraded routes. The window matches the benchmark size. Snapshots may overlap. The conventional form, pre-instrumentation tickets and decisions superseded by a person before commit are excluded. The prediction log records the top model candidate and the initial article actually shown after all checks. A later human suggestion cannot change the automatic decision. Outcomes reflect feedback available at snapshot time. A later snapshot can include new feedback or labels without rewriting earlier cycles.

A **positive example** has one independently verified low-risk article that should be shown. A **negative example** requires a human because of ambiguity, unsupported scope or mandatory review. A **positive prediction** issues any article automatically. A **negative prediction** withholds it. On positives the article ID must also match for retrieval success. A wrong ID on a positive is a recall miss, outside the negative denominator.

For tickets, a trusted operator can enter or correct an independently adjudicated label from the project root with `python -m flask --app app label-ticket 42 1` or `python -m flask --app app label-ticket 42 human`. Use the actual ticket number and an approved low-risk article ID or the literal word `human`. Review the original issue against the catalog without relying on the prediction. Unreviewed tickets remain unknown. Helpful feedback supports an outcome count, and a failed article may have a better alternative. Neither establishes the independent target. Outcomes on initially issued articles are grouped as helpful, failed, needs_human or missing.

## Measures

| Measure | Calculation and eligible denominator | Minimum | Alarm |
|---|---|---:|---:|
| False positive rate (FPR) | Negative examples receiving an article / all labeled negatives (FP / (FP + TN)) | 5 negatives | > 0.0625 |
| Article recall | Correct ID issued / all labeled positives, including wrong IDs and deferrals | 5 positives | < 0.65 |
| Expected calibration error (ECE) | Sum over bins of (bin size / N) × absolute difference between mean probability and fraction correct. N counts all labeled best matches with a valid calibrated probability, shown or withheld | 5 matches | > 0.10 |
| Escalation rate | Initial handoffs plus initially issued tickets later handed to staff by feedback, divided by all decisions. Each ticket counts once. Benchmark deferrals are its only handoffs | 5 decisions | > 0.65 |
| Population Stability Index (PSI) | Sum over bins of (current share − reference share) × ln(current share / reference share) | 30 valid scores in each population | > 0.25 |
| p95 retrieval latency | Ascending observation at one-based rank ceil(0.95 × N) among finite nonnegative durations in milliseconds | 20 timed calls | > 500 ms |

Unlabeled tickets contribute to escalation, latency and PSI when those observations exist. Invalid or absent scores and timings are excluded from their respective denominators. A metric below its minimum is null, with a reason and sample count, and cannot trigger or clear an alarm. The minimums are classroom guardrails against tiny denominators, not claims of statistical reliability. A five-case rate can move 20 percentage points in one observation. Twenty latency samples give one observation above the p95 rank. Thirty scores give an average of six per PSI bin before skew.

**ECE** uses [0,.2), [.2,.4), [.4,.6), [.6,.8), [.8,1]. Empty bins contribute zero. A labeled negative receiving a recommendation has correctness zero. The probability states how likely the best match is correct, so withheld matches count too. A `human` label makes every match incorrect. Cosine similarity never substitutes for probability. The live adapter applies the recorded curve to the evaluated model and article versions. Otherwise live ECE remains unavailable. The benchmark comparison in evaluation/README.md uses issued articles only and is therefore slightly different. The benchmark uses its independently fitted calibration curve.

**PSI** monitors raw top cosine similarity including withheld candidates, using [−1,.2), [.2,.4), [.4,.6), [.6,.8), [.8,1]. The fixed reference is the 46 calibration predictions of the pinned MiniLM benchmark, counts **[3, 6, 14, 20, 3]**. Add 0.5 to each count on both sides and divide by that population's valid N + 2.5. This keeps empty bins finite. A new benchmark file can change the reference. Each cycle retains its file hash, both histograms and cuts. Compare like model versions and catalogs. A change in model, excluded articles or routing mix can also shift scores. The separate intake balance check monitors queue and channel shares.

**Timing** uses perf_counter around the retrieval call, including index work and failed calls. Skipped calls have no duration. The replay uses recorded timings, excluding calibration and JSON parsing. Live timing includes adapter response validation, excluding ticket writes and downstream routing.

## Evidence and limits

| Held-out replay | Measured result |
|---|---:|
| FPR | 9/16 = 56.25% |
| Recall | 27/30 = 90.00% |
| ECE | 0.05634 on 46 matches |
| Escalation | 10/46 = 21.74% |
| PSI | 0.13145 with counts [1, 9, 9, 25, 2] |
| p95 | 18.22 ms at rank 44 of 46 |

These are provisional choices for the complete decision process, which showed 22 of 30 suitable articles and no wrong one and handed over 24 of 46 cases. One wrong offer in 16 cases gives the FPR limit. Recall may fall by about two cases. The escalation limit leaves room for the 10% spot checks and some failed answers. ECE allows about four additional points. The PSI limit is approximately twice the observed calibration-to-test shift. On one laptop the p95 of a warm model was between 16 and 200 ms, depending on the load. The latency limit of 500 ms is meant to catch a clearly slow service and not this variation. The recorded model alone crosses the FPR limit, so the replay shows an alarm. These small synthetic samples cannot establish campus service levels. The monitored limits are separate from the recommendation cutoff.

Override the six `HELPWISE_MONITOR_*` settings in [.env.example](../.env.example) and restart. Equality is permitted.

## Dashboard

Administrators open `/monitoring`. It has one chart for each of the six measures. A chart shows the value of each cycle and its alarm limit as a dashed line. Limits are stored with each cycle, so a later change appears as a step. Benchmark replays, ticket snapshots and recovery checks have their own colour and are not connected, because they measure different things. A triangle marks a crossed limit, and a cross marks a cycle without enough data. The same values are available as a table and in `GET /api/dashboard`.

## Alarm and fallback (SR-10)

A crossed limit commits the cycle, role alerts, semantic pause and mode audit event together. If one part fails, nothing is saved. Even the benchmark replay can trigger this. A broken score or time is left out and counted as missing. If the benchmark file is damaged, nothing is measured and the page shows an error.

| Responsible | Measures | Setting |
|---|---|---|
| Model owner | FPR, recall, ECE, PSI | `HELPWISE_MODEL_OWNER_EMAIL` |
| IT administrator | Escalation rate, p95 latency | `HELPWISE_ADMIN_EMAIL` |

While the AI is paused, new requests use the [fixed rules](06_baseline.md), and the model is not called. A single eligible rule can release a low-risk article if incident and sampling checks also pass. Other demo requests go to the [review queue](09_human_oversight.md). The conventional form continues to create open desk tickets. A model answer that was still running when the alarm arrived is not shown.

## Alert inbox

| Status | Meaning |
|---|---|
| `new` | Nobody has reacted yet |
| `acknowledged` | An administrator has seen it |
| `escalated` | Passed to the other responsible role. A different administrator must acknowledge it. |
| `resolved` | Closed by a passed recovery check |

Each step needs a written reason and is stored with person and time. All administrators see all alerts, so an alert is not lost if an address has no account. No email is sent.

## Recovery (SR-11)

Recovery requires a pause and the following checks.

1. An administrator asks for it with a written reason.
2. All alerts are acknowledged.
3. The current model, rules and cutoff decide the 46 held-out cases, and the model answers every case.
4. FPR, recall, escalation rate, PSI and p95 can be measured and are inside the current limits. ECE is missing if the model or an article version has no calibration. If a value exists, it must pass too.
5. No new alert arrives during the check.

Completed checks save a cycle, recovery result and audit event. A failing measurement leaves the pause in place. Requests rejected before measurement or during the final alert recheck do not create a recovery cycle. A rule in the database also refuses to switch the AI on without a passed check in the newest cycle. After a recovery, ticket cycles count only new decisions, so old cases do not raise the same alarm again.

The cases name articles on the low-risk list. If one of these articles was edited or withdrawn, recovery is refused before the check starts. The team must first check the new version and update `baseline_rules.json`.

The fixed cases show whether model, catalog and rules still work. They cannot show that the requests of users have returned to normal. The administrator judges this, and the next ticket cycle measures it.

## Recovery with the default limits

| Measure | Complete live process | Default limit |
|---|---:|---:|
| FPR | 0/16 = 0% | at most 6.25% |
| Recall | 22/30 = 73.3% | at least 65% |
| ECE | 0.056 | at most 0.10 |
| Escalation | 24/46 = 52.2% | at most 65% |
| PSI | 0.131 | at most 0.25 |

A working model passes the recovery check. The limits were chosen with the same 46 cases, so passing shows that model, catalogue and rules still work as evaluated. It is no independent proof of quality. A real recovery also measures the time.

## Reproducible scenario

```bash
python -m scripts.alarm_scenario
```

[The script](../scripts/alarm_scenario.py) sends 92 synthetic requests through the real application with a temporary database. It uses the recorded answers of the pretrained model to these texts. The model is not loaded, so p95 has no meaning in this run.

| Step | Result |
|---|---|
| 46 normal requests | No alarm, PSI 0.131, ECE 0.056, escalation 52.2% |
| 46 vague, unsupported or sensitive requests | Alarm, PSI 0.414, ECE 0.410, escalation 100% |
| New VPN request | Article from the rules, no model call |
| Recovery without acknowledged alerts | Refused |
| Recovery while the model is offline | Refused |
| Recovery with the recorded model answers | Passed |
| New VPN request | Article from the model again |

The second group uses 32 different texts, and 14 of them are sent twice. The tests are in [test_alarms.py](../tests/test_alarms.py) and [test_monitoring.py](../tests/test_monitoring.py). Invented evaluation rows from older versions stay in their old table and are not shown.
