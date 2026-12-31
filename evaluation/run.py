"""Run from the repository root with python -m evaluation.run.

With --check the run is compared with the recorded results.json. Decisions must be the same.
"""
import argparse
import csv
import hashlib
import json
import platform
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import baseline
from config import MODEL_NAME as MODEL, MODEL_REVISION as REVISION, Settings
from smart import policy
from smart.adapter import SemanticAdapter
from smart.calibration import fit

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parent / 'knowledge_base.json'
RESULTS = HERE / 'results.json'
TOLERANCE = 1e-3  # Other library versions change scores in the last digits
FILES = ['modules.json', 'config.json', 'config_sentence_transformers.json',
         'sentence_bert_config.json', 'special_tokens_map.json', 'tokenizer.json',
         'tokenizer_config.json', 'vocab.txt', '1_Pooling/config.json', 'model.safetensors']


def read_cases(path, articles, seen):
    valid = {str(a['id']) for a in articles if baseline.is_low_risk(a)}
    cases = []
    with path.open(encoding='utf8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            target, text = row['target'], row['description']
            key = baseline.normalise(text)
            if (not key.strip() or key in seen or None in row
                    or target not in valid | {'ambiguous', 'outside', 'review'}):
                raise ValueError(f'Invalid or duplicate example: {row}')
            seen.add(key)
            cases.append((text, target, int(target) if target in valid else None))
    if not cases:
        raise ValueError('Empty split')
    return cases


def metrics(rows):
    """Rows contain (expected, decision, probability of issued recommendation)."""
    positives = sum(y is not None for y, _, _ in rows)
    issued = [(p, y == pred) for y, pred, p in rows if pred is not None]
    ece = None
    if issued and all(p is not None for p, _ in issued):
        gaps = [0.] * 5
        for p, hit in issued:
            gaps[min(4, int(p * 5))] += p - hit
        ece = sum(map(abs, gaps)) / len(issued)
    return dict(n=len(rows), correct=sum(y == pred for y, pred, _ in rows),
                accuracy=sum(y == pred for y, pred, _ in rows) / len(rows),
                positives=positives, issued=len(issued),
                hits=sum(hit for _, hit in issued),
                recall=sum(hit for _, hit in issued) / positives if positives else None,
                false_offers=sum(y is None and pred is not None for y, pred, _ in rows),
                ece=ece)


def retrieve(adapter, text):
    result = adapter.retrieve(text)
    if result.error_status:
        raise RuntimeError(f'unavailable: {result.error_status} {result.explanation}')
    return result


class Answered:
    """Gives the decision engine a match that was already retrieved."""

    def __init__(self, result):
        self.result, self.model_version = result, result.model_version

    def retrieve(self, description, exclude=()):
        return self.result


def system(result, text, articles):
    """The live decision without random spot checks: (article shown, article proposed to a reviewer)."""
    decision = policy.assess(Answered(result), text, Settings.similarity_threshold, articles=articles)
    return decision['article_id'], decision['review']['article_id'] if 'review' in decision else None


def evaluate(adapter, articles, calibration, test):
    samples = [(retrieve(adapter, text), y) for text, _, y in calibration]
    curve = fit(samples)
    if curve is None:
        raise RuntimeError('uncalibrated: insufficient or unusable calibration data')
    offers = [(baseline.decide(text, articles)['article_id'], y) for text, _, y in calibration]
    hits = [pred == y for pred, y in offers if pred is not None]
    rate = sum(hits) / len(hits) if hits else None

    rules, semantic, combined, audit, timings = [], [], [], [], []
    for text, target, y in test:
        rule = baseline.decide(text, articles)
        start = perf_counter()
        raw = retrieve(adapter, text)
        timings.append((perf_counter() - start) * 1000)
        result = curve.apply(raw)
        p = result.calibrated_confidence
        if p is None:
            raise RuntimeError(result.calibration_status)
        pred = result.article_id if p >= curve.threshold else None
        semantic.append((y, pred, p))
        rules.append((y, rule['article_id'], rate))
        shown, proposed = system(result, text, articles)
        combined.append((y, shown, proposed))
        audit.append(dict(description=text, target=target, rule=rule['rule'],
                          baseline=rule['article_id'], top=result.article_id,
                          similarity=result.raw_similarity, probability=p, semantic=pred,
                          system=shown, proposed=proposed))
    calibration_predictions = [
        dict(description=text, target=target, baseline=rule_id, top=r.article_id,
             similarity=r.raw_similarity, probability=curve.apply(r).calibrated_confidence)
        for (text, target, _), (r, _), (rule_id, _) in zip(calibration, samples, offers)
    ]
    complete = metrics([(y, shown, None) for y, shown, _ in combined])
    complete['correct_proposals'] = sum(y is not None and proposed == y for y, _, proposed in combined)
    return dict(catalog=[[a['id'], a['version']] for a in articles],
                calibration=dict(n=len(samples), rule_offers=len(hits), rule_precision=rate,
                                 **asdict(curve)),
                held_out=dict(baseline=metrics(rules), semantic=metrics(semantic),
                              system=complete),
                predictions=audit, calibration_predictions=calibration_predictions,
                held_out_latency_ms=timings)


def better(values, rules):
    """No worse than the rules in every automatic measure, and more correct articles with a reviewer."""
    return (values['accuracy'] >= rules['accuracy'] and values['recall'] >= rules['recall']
            and values['false_offers'] <= rules['false_offers']
            and values['hits'] + values['correct_proposals'] > rules['hits'])


def differences(report, recorded):
    """Compare a new run with the recorded one, case by case. An empty list means reproduced."""
    result = [] if report['catalog'] == recorded['catalog'] else ['The catalog is different']
    for split in ('calibration_predictions', 'predictions'):
        if len(report[split]) != len(recorded[split]):
            result.append(f'{split}: {len(report[split])} cases instead of {len(recorded[split])}')
            continue
        for new, old in zip(report[split], recorded[split]):
            for key, value in old.items():
                close = (abs(new[key] - value) <= TOLERANCE if key in ('similarity', 'probability')
                         else new[key] == value)
                if not close:
                    result.append(f"{split}, {old['description']!r}: {key} is {new[key]} instead of {value}")
    return result


def pinned_snapshot(folder=None):
    """Resolve and verify the same MiniLM files for evaluation and the live demo."""
    if not folder:
        from huggingface_hub import snapshot_download
        folder = Path(snapshot_download(MODEL, revision=REVISION, allow_patterns=FILES))
    digest = hashlib.sha256()
    for name in FILES:
        digest.update((folder / name).read_bytes())
    if digest.hexdigest() != 'd03c667c666f52427f48bb0d0f73cbe7c204e5ca7e5282466b093a67a72024b1':
        raise RuntimeError('unavailable: model files differ from pinned snapshot')
    return folder, digest.hexdigest()


def run(folder=None):
    """Load the pinned model and evaluate it. Needs the packages of requirements.txt."""
    articles = sorted((a for a in json.loads(CATALOG.read_text(encoding='utf8')) if a['approved']),
                      key=lambda a: a['id'])
    seen = set()
    splits = [read_cases(HERE / f'{name}.tsv', articles, seen) for name in ('calibration', 'test')]
    folder, digest = pinned_snapshot(folder)
    import torch
    torch.set_num_threads(1)
    adapter = SemanticAdapter(str(folder), lambda: articles, timeout_seconds=300)
    adapter.load_model().to('cpu')
    adapter.model_version = f'{MODEL}@{REVISION}'
    report = evaluate(adapter, articles, *splits)
    report['environment'] = dict(python=platform.python_version(), model_sha256=digest,
                                 packages={k: version(k) for k in ('sentence-transformers',
                                           'transformers', 'torch', 'scikit-learn', 'numpy')})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, help='Offline copy of pinned snapshot')
    parser.add_argument('--check', action='store_true', help='Compare with results.json, exit 1 on a difference')
    args = parser.parse_args()
    report = run(args.model_dir)
    if not args.check:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    found = differences(report, json.loads(RESULTS.read_text(encoding='utf8')))
    for method in ('baseline', 'semantic'):
        values = report['held_out'][method]
        print(f"{method}: accuracy {values['accuracy']:.2%}, recall {values['recall']:.2%}, "
              f"false offers {values['false_offers']}, ECE {values['ece']:.4f}")
    values, rules = report['held_out']['system'], report['held_out']['baseline']
    print(f"system: accuracy {values['accuracy']:.2%}, recall {values['recall']:.2%}, false offers "
          f"{values['false_offers']}, correct proposals for the reviewer {values['correct_proposals']}")
    if not better(values, rules):
        found.append('The complete system does not beat the rules')
    if found:
        sys.exit('\n'.join(['Not reproduced:', *found]))
    print(f"Reproduced: all {len(report['predictions'])} held-out and "
          f"{len(report['calibration_predictions'])} calibration decisions are the same.")


if __name__ == '__main__':
    main()
