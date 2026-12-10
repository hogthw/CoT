"""
Academic Evaluation Metrics for Automated Math Grading & Error Taxonomy:
  - QWK (Quadratic Weighted Kappa) — standard inter-rater agreement metric
  - Pearson Correlation (r)
  - MAE (Mean Absolute Error) & RMSE (Root Mean Square Error)
  - Exact Score Match (%) & Within-0.25 Tolerance Accuracy (%)
  - Macro-F1 & Accuracy for Error Taxonomy Classification (Appendix D.1 & D.2)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence


def compute_mae(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    if not y_true:
        return 0.0
    return sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true)


def compute_rmse(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    if not y_true:
        return 0.0
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / len(y_true))


def compute_exact_and_within_acc(
    y_true: Sequence[float], y_pred: Sequence[float], tol: float = 0.25
) -> Dict[str, float]:
    if not y_true:
        return {"exact_acc": 0.0, "within_tol_acc": 0.0}
    n = len(y_true)
    exact = sum(1 for a, b in zip(y_true, y_pred) if abs(a - b) <= 1e-6)
    within = sum(1 for a, b in zip(y_true, y_pred) if abs(a - b) <= tol + 1e-6)
    return {
        "exact_acc": round(100.0 * exact / n, 2),
        "within_tol_acc": round(100.0 * within / n, 2),
    }


def compute_pearson(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    n = len(y_true)
    if n < 2:
        return 0.0
    mean_t = sum(y_true) / n
    mean_p = sum(y_pred) / n
    num = sum((a - mean_t) * (b - mean_p) for a, b in zip(y_true, y_pred))
    den_t = math.sqrt(sum((a - mean_t) ** 2 for a in y_true))
    den_p = math.sqrt(sum((b - mean_p) ** 2 for b in y_pred))
    if den_t * den_p < 1e-12:
        return 0.0
    return round(num / (den_t * den_p), 4)


def compute_qwk(
    y_true: Sequence[float],
    y_pred: Sequence[float],
    max_score: float = 2.0,
    step: float = 0.25,
) -> float:
    """
    Compute Quadratic Weighted Kappa (QWK) on discretized quarter-point bins [0, 0.25, ..., max_score].
    """
    if not y_true:
        return 0.0
    n_bins = int(round(max_score / step)) + 1
    if n_bins <= 1:
        return 1.0

    def to_bin(val: float) -> int:
        b = int(round(val / step))
        return max(0, min(n_bins - 1, b))

    t_bins = [to_bin(v) for v in y_true]
    p_bins = [to_bin(v) for v in y_pred]
    n = len(t_bins)

    # Observed confusion matrix O and histograms
    O = [[0.0] * n_bins for _ in range(n_bins)]
    hist_t = [0.0] * n_bins
    hist_p = [0.0] * n_bins
    for tb, pb in zip(t_bins, p_bins):
        O[tb][pb] += 1.0
        hist_t[tb] += 1.0
        hist_p[pb] += 1.0

    num = 0.0
    den = 0.0
    for i in range(n_bins):
        for j in range(n_bins):
            w = ((i - j) ** 2) / ((n_bins - 1) ** 2)
            expected = (hist_t[i] * hist_p[j]) / n
            num += w * O[i][j]
            den += w * expected

    if den < 1e-12:
        return 1.0 if num < 1e-12 else 0.0
    return round(1.0 - (num / den), 4)


def compute_error_classification_metrics(
    y_true: Sequence[str], y_pred: Sequence[str]
) -> Dict[str, Any]:
    if not y_true:
        return {"error_acc": 0.0, "macro_f1": 0.0, "per_class": {}}
    n = len(y_true)
    acc = 100.0 * sum(1 for a, b in zip(y_true, y_pred) if a == b) / n
    classes = sorted(set(y_true) | set(y_pred))
    per_class: Dict[str, Dict[str, float]] = {}
    f1s: List[float] = []
    for cls in classes:
        tp = sum(1 for a, b in zip(y_true, y_pred) if a == cls and b == cls)
        fp = sum(1 for a, b in zip(y_true, y_pred) if a != cls and b == cls)
        fn = sum(1 for a, b in zip(y_true, y_pred) if a == cls and b != cls)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        support = sum(1 for a in y_true if a == cls)
        per_class[cls] = {
            "precision": round(prec * 100, 1),
            "recall": round(rec * 100, 1),
            "f1": round(f1 * 100, 1),
            "support": support,
        }
        if support > 0:
            f1s.append(f1)
    macro_f1 = 100.0 * (sum(f1s) / len(f1s)) if f1s else 0.0
    return {
        "error_acc": round(acc, 2),
        "macro_f1": round(macro_f1, 2),
        "per_class": per_class,
    }


def evaluate_predictions(
    records: List[Dict[str, Any]], max_score: float = 2.0
) -> Dict[str, Any]:
    """Evaluate a list of {ground_truth_score, pred_score, ground_truth_error, pred_error, latency_ms}."""
    yt_s = [float(r["ground_truth_score"]) for r in records]
    yp_s = [float(r["pred_score"]) for r in records]
    yt_e = [str(r["ground_truth_error"]) for r in records]
    yp_e = [str(r["pred_error"]) for r in records]
    avg_lat = sum(float(r.get("latency_ms", 0.0)) for r in records) / max(1, len(records))

    acc_dict = compute_exact_and_within_acc(yt_s, yp_s, tol=0.25)
    err_dict = compute_error_classification_metrics(yt_e, yp_e)

    return {
        "n_samples": len(records),
        "qwk": compute_qwk(yt_s, yp_s, max_score=max_score),
        "pearson_r": compute_pearson(yt_s, yp_s),
        "mae": round(compute_mae(yt_s, yp_s), 4),
        "rmse": round(compute_rmse(yt_s, yp_s), 4),
        "exact_acc": acc_dict["exact_acc"],
        "within_025_acc": acc_dict["within_tol_acc"],
        "error_acc": err_dict["error_acc"],
        "error_macro_f1": err_dict["macro_f1"],
        "per_class_error": err_dict["per_class"],
        "avg_latency_ms": round(avg_lat, 2),
    }
