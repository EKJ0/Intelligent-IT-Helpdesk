# University helpdesk recommendation benchmark

The question is whether to offer one specific self-service article or defer to staff. This offline comparison isolates MiniLM with a probability threshold and the complete, unchanged [rule engine](../baseline.py). Both receive identical text and the same 17 approved version-1 articles from [the seed catalog](../knowledge_base.json), ordered by ID. A third result runs the [live decision process](../smart/policy.py) on the same matches, without database state and random checks. No tickets or model training are involved.

## Run

From the repository root in a clean Python 3.12 environment, reproduce the recorded run with these package versions.

```sh
python -m pip install sentence-transformers==5.1.2 transformers==4.57.6 torch==2.16.0 scikit-learn==1.10.0 numpy==2.6.0
python -m evaluation.run
```

To check the result with the locked packages of the project instead, run

```sh
python -m pip install -r requirements.txt
python -m evaluation.run --check
```

It compares article, decision and rule result of all 92 cases with [results.json](results.json). Similarity and probability may differ by 0.001. The exit code is 1 if anything else differs. Times and package versions are not compared.

Without `--check` the command prints JSON. The first run downloads the pinned all-MiniLM-L6-v2 snapshot from Hugging Face. For offline use pass `--model-dir PATH` pointing at that snapshot. [run.py](run.py) lists the required files and verifies their combined SHA-256 in order. The recorded runs used a local snapshot on Windows, CPU, one OpenMP thread. The repository runtime lock uses different library versions. Numerical differences can affect decisions near the threshold. For model-free tests use the project test dependencies and `python -m pytest`.

See [results.json](results.json) for the environment, coefficients and both sets of predictions. The adapter reports `unavailable` on retrieval failure and `uncalibrated` for a match without applicable calibration. No probability is supplied in either state. The benchmark stops on errors, mixed revisions, constant scores, single-class labels or a non-increasing fit. Refit for every snapshot. The live app applies the recorded curve to the same model revision and article versions, but decides with its own similarity threshold and safety checks.

## Verify the labels

[Calibration](calibration.tsv) and [held-out test](test.tsv) each contain 46 independently written synthetic English descriptions, fixed before model scoring. These are hand-authored examples informed by the catalog and rules, with both common rule vocabulary and freer paraphrases. They share intents across splits. The loader rejects duplicate normalized text across either file. They are small, deliberately balanced by article and have no external adjudication or measured campus prevalence.

Read each description before checking its target. Compare the symptom and context to the title and content in the seed catalog. A numeric target means exactly that article is suitable. Each split has two cases per eligible ID.

| IDs | Distinguishing symptoms in ID order |
|---|---|
| 1, 2, 8 | VPN session drops, credentials refused, tunnel up but internal resource unreachable |
| 3, 7 | Cannot join wireless, joined but browsing fails |
| 4, 11 | Outlook login after password update, missing messages |
| 5, 12 | Teams login failure, others cannot hear speaker |
| 6, 13 | Library printer unavailable, individual job waiting |
| 9, 10 | Enrolled Moodle course absent, coursework submission fails |
| 16, 17 | Lab application absent, licence expired |

The other 16 targets per split all require a null decision.

- Six `ambiguous` cases lack a specific symptom or mix topics. Ask for clarification.
- Six `outside` cases lack an approved answer. The Moodle quiz article 18 is a draft.
- Four `review` cases require staff because of security, safety or scope. IDs 14 and 15 remain searchable but account lockout and replacement authentication devices require staff under the [existing rules](../baseline_rules.json). A relevant article alone does not make self-service appropriate.

## Calibration and scoring

For each calibration row, compare the adapter's raw top ID with the numeric target. Every human case counts as an incorrect proposed article. Fit L2-regularized logistic regression (Platt scaling, default C=1) on standardized cosine similarity. The stored coefficients are converted back to raw cosine units. Compute p = sigmoid(6.3758324 × cosine − 3.2923396). This estimates top recommendation correctness on this case mix.

Try each observed calibration probability and 1.0. Issue the top article when p ≥ cutoff, otherwise defer. Maximize exact decisions on calibration, taking the largest cutoff on ties. The selected **0.3062840482751912** yields 33/46 correct on calibration. This objective weights errors equally and gives no credit for withholding a wrong article on an answerable case. It is unsuitable as a safety guarantee. Test data plays no role in fitting or selection. Use a fresh holdout for future tuning.

For each method count exact decisions including correct deferrals for accuracy. Recall counts exact article hits divided by all 30 answerable cases, including misses and abstentions. For expected calibration error (ECE), group issued articles by probability in five equal bins from 0 to 1, left-inclusive with 1 in the last bin. Sum each bin's absolute difference between mean probability and hit fraction weighted by its share of issued articles. Missing probabilities or no offers yield null. The rules have no native probability. Their empirical estimate is the pooled calibration precision (15/15), applied only for scoring and never to change decisions. ECE therefore compares different offer subsets and a constant rule estimate. Zero observed error provides little evidence of future certainty.

## Held-out results

| Method | Accuracy | Article recall | Offers | Offers on human cases | ECE |
|---|---:|---:|---:|---:|---:|
| Rules | 38/46 (82.61%) | 22/30 (73.33%) | 22 | 0/16 | 0.0000 |
| MiniLM | 34/46 (73.91%) | 27/30 (90.00%) | 36 | 9/16 | 0.0613 |
| Complete system | 38/46 (82.61%) | 22/30 (73.33%) | 22 | 0/16 | – |

**Complete system.** Without a person it decides exactly like the rules. In 7 of the 8 answerable cases that it holds back, it also proposes the correct article to the reviewer. The rules propose nothing there. The correct article is therefore available in 29 of 30 cases instead of 22. This advantage exists only if the reviewer decides well: all 16 cases for a person also reach the queue with a proposal, and none of these proposals should be released. `--check` fails if the system falls behind the rules in accuracy, recall or false offers, or loses this advantage.

The live decision rule was corrected after these cases had been seen: an unsure model no longer holds back an article that the rules name on their own. The reason is consistency with the paused mode, and the threshold was not changed. The result is still not an independent confirmation.

MiniLM gained six article hits missed by rules and withheld one rule hit (SPSS). Nine extra false offers outweighed the net gain of five. Four were ambiguous, one mapped the unsupported Moodle quiz to assignment upload, and all four mandatory reviews crossed the threshold. Similarity captures topic even when a specific fix is unwarranted. For example the class-wide Moodle failure scored 0.771 probability despite requiring escalation. The rules caught it with S6. Calibration also showed overlap, with all six ambiguous cases above the selected cutoff.

Of the three missed positives, the phone joining Eduroam ranked authentication article 15 first. The other two ranked correctly (browsing and SPSS) but fell below threshold. Keep staff safeguards and evaluate on larger independently labelled data before considering any rollout.
