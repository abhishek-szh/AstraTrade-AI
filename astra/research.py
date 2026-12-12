from time import perf_counter_ns

import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import FeatureConfig, Features
from .replay import replay


def evaluate(bars, model="logistic", risk=None):
    bars = list(bars)
    if len(bars) < 100:
        raise ValueError("Research requires at least 100 bars")
    if len({bar.instrument for bar in bars}) != 1 or any(
        later.time <= earlier.time for earlier, later in zip(bars, bars[1:])
    ):
        raise ValueError("Research requires one instrument and strictly increasing bar times")
    closes = np.array([bar.close for bar in bars])
    opens = np.array([bar.open for bar in bars])
    builder = Features(FeatureConfig())
    rows = [(i, vector) for i, bar in enumerate(bars[:-2])
            if (vector := builder.update(bar)) is not None]
    indices = np.array([i for i, _ in rows])
    features = np.array([vector for _, vector in rows])
    labels = (opens[indices + 2] > opens[indices + 1]).astype(int)
    probabilities, outcomes, latency, held_out, folds = [], [], [], [], []
    for train, test in TimeSeriesSplit(n_splits=5, gap=2).split(features):
        if np.unique(labels[train]).size != 2:
            raise ValueError("A training fold needs both positive and nonpositive outcomes")
        if model == "lightgbm":
            from lightgbm import LGBMClassifier

            estimator = LGBMClassifier(n_estimators=50, n_jobs=1, verbosity=-1,
                                       random_state=0, min_child_samples=5)
        elif model == "xgboost":
            from xgboost import XGBClassifier

            estimator = XGBClassifier(n_estimators=50, n_jobs=1, random_state=0)
        else:
            estimator = make_pipeline(StandardScaler(), LogisticRegression())
        estimator.fit(features[train], labels[train])
        predict = estimator.predict_proba
        if model == "lightgbm":
            def predict(rows):
                positive = estimator.booster_.predict(rows, num_threads=1)
                return np.column_stack((1 - positive, positive))
        predict(features[test[:1]])
        offset = len(probabilities)
        for index in test:
            row = features[index:index + 1]
            start = perf_counter_ns()
            probability = predict(row)[0, 1]
            latency.append((perf_counter_ns() - start) / 1000)
            probabilities.append(probability)
            outcomes.append(labels[index])
            held_out.append(indices[index])
        folds.append({"first_decision": bars[indices[test[0]]].time.isoformat(),
                      "last_decision": bars[indices[test[-1]]].time.isoformat(),
                      "brier": brier_score_loss(outcomes[offset:], probabilities[offset:]),
                      "event_rate": float(np.mean(outcomes[offset:])),
                      "mean_confidence": float(np.mean(probabilities[offset:]))})
    observed, predicted = calibration_curve(outcomes, probabilities, n_bins=5)
    start, end = held_out[0], held_out[-1]
    window = bars[start:end + 2]
    baseline = [4 * sum(closes[i-4:i+1]) > sum(closes[i-19:i+1])
                for i in held_out]
    model_result = replay(window, [p >= 0.55 for p in probabilities] + [False], risk)
    moving_average = replay(window, baseline + [False], risk)
    momentum = replay(window, [closes[i] > closes[i - 5] for i in held_out] + [False], risk)
    buy_and_hold = replay(window, [True] * len(window), risk)
    best_baseline = max(item["net_return"] for item in (moving_average, momentum, buy_and_hold, {"net_return": 0}))
    out_of_sample_candidate = (len(probabilities) >= 500
                               and model_result["net_return"] >= best_baseline + .01
                               and model_result["max_drawdown"] <= .10)
    return {
        "model": model, "holdout_predictions": len(probabilities),
        "brier_score": brier_score_loss(outcomes, probabilities),
        "calibration": [{"mean_prediction": p, "observed_frequency": o}
                        for p, o in zip(predicted.tolist(), observed.tolist())],
        "inference_us_p50": float(np.percentile(latency, 50)),
        "inference_us_p95": float(np.percentile(latency, 95)),
        "inference_us_p99": float(np.percentile(latency, 99)),
        "folds": folds,
        "brier_change_last_vs_prior": folds[-1]["brier"] - float(np.mean([f["brier"] for f in folds[:-1]])),
        "research_gate_passed": out_of_sample_candidate,
        "model_strategy": model_result,
        "moving_average": moving_average,
        "momentum": momentum,
        "buy_and_hold": buy_and_hold,
        "cash_baseline": replay(window, [False] * len(window), risk),
    }

