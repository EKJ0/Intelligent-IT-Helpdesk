# SISE presentation — from a VPN fault to controlled recovery

**Question for the audience** — How does a failed suggestion change the next decision, and what happens when retrieval itself fails?

[Run the script](../scripts/sise_demo.py) from the repository root. It uses real Flask routes through test clients, separate signed-in sessions, CSRF checks and one isolated SQLite database. No web server is required. Each run creates eight synthetic tickets and checks every transition. A failed check stops the run with a nonzero exit.

## Prepare a fresh environment

Use PowerShell, Python 3.12 and a new environment directory. The host pip installs into the venv even on Python distributions where ensurepip is unavailable. Replace `py -3.12` with the path to your Python 3.12 executable if needed. Start with `HELPWISE_AUDIT_KEY_FILE` unset so the demonstration can create a separate key.

```powershell
$envDir = Join-Path $env:TEMP 'sise-final-312'
py -3.12 -m venv --without-pip $envDir
$python = Join-Path $envDir 'Scripts\python.exe'
py -3.12 -m pip --python $python install -r requirements.txt -r requirements-test.txt
py -3.12 -m pip --python $python check
```

Download the pinned weights before the presentation. This uses the file list and revision from [evaluation/run.py](../evaluation/run.py). The script verifies the combined digest before inference. A missing or mismatched snapshot fails the live run.

```powershell
$model = Join-Path $env:TEMP 'sise-final-mini'
@'
from evaluation.run import MODEL, REVISION, FILES
from pathlib import Path
import subprocess, sys
for name in FILES:
    target = Path(sys.argv[1]) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f'https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}'
    subprocess.run(['curl.exe', '-fsSL', '--retry', '2', '-o', str(target), url], check=True)
'@ | & $python - $model
```

## Run live

Keep the same PowerShell session. This command uses the local model without network access.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:OMP_NUM_THREADS = '1'
$env:HF_HUB_DISABLE_PROGRESS_BARS = '1'
& $python -B -u -m scripts.sise_demo --model-dir $model
```

With an activated development environment on any platform use `python -m scripts.sise_demo --model-dir PATH_TO_SNAPSHOT`. Omitting `--model-dir` lets the Hub resolve the pinned files from its cache or online when enabled. There is no automatic switch to replay.

By default the final PASS line prints a fresh temporary evidence directory. Add `--output PATH` to keep the run in a new folder of your choice outside the repository. Existing folders are refused. Repeated runs leave the development database and previous evidence alone.

## Speaking notes and expected observations

| Step | On screen | Point to explain |
|---|---|---|
| 1 · Normal | Sam reports repeated VPN disconnections. Ticket 1 shows article 1, *VPN disconnects repeatedly*, at about 0.747 similarity. Helpful feedback resolves it. | The article covers the symptom. Similarity is a ranking score, not the probability of a successful repair. |
| 2 · Failure | Sam repeats the same description. Ticket 2 receives article 1 again. The scripted answer is now failed. | A successful fix left article 1 eligible. Failure moves the ticket to the staff desk and excludes the article for this unresolved incident. |
| 3 · Review | Ticket 3 references ticket 2. The VPN connects but the campus portal is unreachable. Article 1 is excluded. Article 8 scores about 0.637. The requester cannot see the proposal and gets HTTP 403 on attempted self-approval. | The prior failure requires a review. Model and rules both name article 8, but this cannot clear the hold. An authorized agent records why portal guidance fits and approves it. Sam sees article 8 and answers helpful. Ticket 2 remains with staff. |
| 4 · Alarm | An injected outage affects three classroom display issues with no suitable rule. The first snapshot gives 4/5 = 80% and no alarm. The next gives 5/6 = 83.33%. The IT administrator inbox shows a new escalation alert for manager@example.test. | Ticket 2’s handover and ticket 3’s initial hold count alongside the display holds. Later reviewer approval does not rewrite the automatic decision. Only a value strictly above the limit triggers the alarm. |
| 5 · Fallback | Robin submits the same VPN text. Ticket 7 shows article 1 by rules with null similarity and zero retrieval calls. Robin answers helpful. | A second owner isolates service mode from Sam’s failure history. The paused service bypasses retrieval entirely. |
| 6 · Recovery | An agent gets 403. An administrator gets 409 before acknowledgement. After acknowledgement, the outage still prevents all 46 model answers. Recovery is refused. After removal of the fault, all 46 cases run, the check passes and the alert resolves. Ticket 8 uses the model again. | Acknowledgement cannot turn AI back on. The recovery service checks the current engine with independent case labels before restoring service. |
| 7 · Persistence | A new Flask instance reopens the database and verifies the earlier checkpoint. Expect 15 ordered events, one linked reviewer decision and PASS. | Find the contest, review, pause, refused mode check and restoration in the printed history. |

## Low confidence in the browser

The script shows no review caused only by low confidence. Show it in the running application:

1. Start `python app.py` a few minutes early. Sign in as `manager@example.test`, open **Knowledge base** and select **Rebuild article index**. Loading the model can take longer than the limit of five seconds. If an error appears, wait and select it again until 17 articles are reported. Without this step the first request uses the rules or goes to a person.
2. As `sam@example.test` submit "Teams picks up silence when I speak into my headset." No article is shown.
3. As `agent@example.test` open **AI reviews**. The reason is low confidence. Article 12 has a similarity of about 0.67 and a confidence of about 0.72.

## What is computed and what is controlled

- **Live inference.** The CPU [retriever](../smart/retrieval.py) encodes the approved SQLite catalogue with all-MiniLM-L6-v2 at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The VPN examples come from [test.tsv](../evaluation/test.tsv). Recovery uses the same labelled split. This exercise demonstrates behaviour and cannot establish independent service quality.
- **Scripted behaviour.** Accounts, requester answers, agent decisions, written reasons and display incidents are synthetic. The script acts through authorized sessions. Feedback changes incident state without retraining the model. See [feedback and balance](08_feedback_and_balance.md).
- **Fault injection.** Only the adapter boundary returns an injected unavailable result during the display probes and the first acknowledged recovery. The application calculates both snapshots from saved decisions. The script never writes fabricated scores, alarm values, mode flags or recovery results. Alerts are local inbox records.
- **Presentation settings.** Before intake, spot checks are disabled, the similarity cutoff stays at 0.70 and retrieval has a 30-second timeout. The demo uses maximum escalation 0.80 and maximum p95 5000 ms. Application defaults are 0.65 and 500 ms. The first allows a strict boundary comparison with six tickets, the second a slow classroom computer. All other limits are the application defaults. See [monitoring](10_monitoring.md).
- **Explicit rehearsal.** Run `& $python -m scripts.sise_demo --replay` for an offline rehearsal with [recorded matches](../evaluation/results.json). The header and report say REPLAY. A stored model method then represents a recorded response. Neither replay nor injected outage timing measures MiniLM.

## Verify and inspect

```powershell
& $python -B -m pytest -q -p no:cacheprovider --tb=short tests/test_sise_demo.py tests/test_evaluation.py tests/test_alarms.py tests/test_feedback_loop.py
```

The [presentation test](../tests/test_sise_demo.py) checks the replay path and stored recovery results. Use the live command separately to exercise the weights.

In the printed evidence directory, inspect `report.json` for mode, limits, events, verification result and four cycles. The two small ticket snapshots can measure escalation only. Missing metrics are expected. The third and fourth cycles record the refused and successful checks.

Fresh Windows verification used Python 3.12.14 and the locked packages. Successful live recovery measured FPR 0/16, recall 22/30, escalation 24/46, ECE about 0.056 and PSI about 0.131. p95 was between 16 and 200 ms in several runs. Timing, checkpoint hashes and small floating-point differences vary.

Keep `demo.db` and `demo.db.audit-key` private. The earlier `review.checkpoint` sits beside the database to demonstrate continuity across application restart. Independent external checkpoint custody is outside this exercise. See [audit limits](11_decision_audit.md).
