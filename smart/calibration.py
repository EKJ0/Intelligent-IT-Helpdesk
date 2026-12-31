"""Platt scaling for a fixed model and approved catalog. Fitted offline, applied live."""
import json
import logging
from dataclasses import dataclass, replace
from math import exp, isfinite

from config import ROOT
from smart.adapter import RetrievalResult

RESULTS = ROOT / 'evaluation/results.json'


@dataclass(frozen=True)
class Calibrator:
    model_version: str
    slope: float
    intercept: float
    threshold: float

    def apply(self, result: RetrievalResult):
        score = result.raw_similarity
        probability = None
        if (not result.error_status and result.article_id is not None
                and result.model_version == self.model_version
                and score is not None and isfinite(score) and -1 <= score <= 1):
            z = self.slope * score + self.intercept
            probability = 1 / (1 + exp(-z)) if z >= 0 else exp(z) / (1 + exp(z))
        return replace(result, calibrated_confidence=probability)


def recorded(path=RESULTS):
    """Return the evaluated curve and its catalog, or (None, None). Then no probability is given."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        values = data['calibration']
        curve = Calibrator(*(values[k] for k in ('model_version', 'slope', 'intercept', 'threshold')))
        if not (isfinite(curve.slope) and curve.slope > 0 and isfinite(curve.intercept)):
            raise ValueError('Invalid calibration')
        return curve, data['catalog']
    except (OSError, ValueError, LookupError, TypeError):
        logging.getLogger(__name__).warning('No usable calibration', exc_info=True)
        return None, None


def fit(samples):
    """Take (retrieval, expected article or None) pairs from calibration only."""
    if not samples:
        return None
    version = samples[0][0].model_version
    scores, labels = [], []
    for result, expected in samples:
        score = result.raw_similarity
        if (result.error_status or result.article_id is None or result.model_version != version
                or score is None or not isfinite(score) or not -1 <= score <= 1):
            return None
        scores.append(score)
        labels.append(result.article_id == expected)
    if len(set(labels)) < 2 or len(set(scores)) < 2:
        return None

    from sklearn.linear_model import LogisticRegression

    # Standardise the feature before L2 regularisation.
    mean = sum(scores) / len(scores)
    scale = (sum((s - mean)**2 for s in scores) / len(scores))**0.5
    model = LogisticRegression().fit([[(s - mean) / scale] for s in scores], labels)
    slope = float(model.coef_[0, 0]) / scale
    intercept = float(model.intercept_[0]) - slope * mean
    if not isfinite(slope) or not isfinite(intercept) or slope <= 0:
        return None
    curve = Calibrator(version, slope, intercept, 0)
    probabilities = [curve.apply(r).calibrated_confidence for r, _ in samples]

    def correct(threshold):
        return sum((r.article_id if p >= threshold else None) == expected
                   for (r, expected), p in zip(samples, probabilities))

    # Include withholding all recommendations. Break ties conservatively.
    threshold = max([*probabilities, 1.0], key=lambda t: (correct(t), t))
    return replace(curve, threshold=threshold)
