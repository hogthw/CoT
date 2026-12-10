"""
Comprehensive 4-Experiment Scientific Evaluation Suite for Verified-CoT Math Auto-Grader:

  Experiment 1: Main Benchmark & Ablation Study (5 strategies on ViMath-CoT-120)
                + 6x6 Confusion Matrix for Error Taxonomy (Appendix D.1 & D.2)
  Experiment 2: Handwriting OCR Noise Robustness (0%, 5%, 10%, 15%, 20% morphological noise)
                + OCR Guard Anomaly Detection Recall
  Experiment 3: Problem Difficulty Stratification (Easy 2-step vs Medium 3-step vs Hard Algebra)
                mirroring Wei et al. (2022) Table 3 (MAWPS stratification)
  Experiment 4: System Performance & Throughput Benchmark (p50, p95, p99 latency & throughput)

Run from CLI:
  python3 -m eval.experiments_suite
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.grader import ERROR_TAXONOMY, MathGrader
from backend.llm_client import LLMClient
from backend.ocr_guard import MORPHOLOGICAL_CONFUSIONS, analyze_ocr_risk
from eval.bigdata_pipeline import run_eda_pipeline
from eval.metrics import evaluate_predictions
from eval.run_benchmark import load_benchmark_dataset, run_benchmark

OUTPUT_DIR = ROOT_DIR / "outputs"
ERROR_ORDER = [
    "CORRECT",
    "CALCULATOR_ERROR",
    "ONE_STEP_MISSING",
    "SYMBOL_MAPPING_ERROR",
    "CORRECT_BY_CHANCE",
    "SEMANTIC_ERROR",
]


def _percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (p / 100.0)
    lo = int(idx)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = idx - lo
    return round(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac, 3)


def compute_confusion_matrix(cases: List[Dict[str, Any]], strategy: str = "verified_cot") -> Dict[str, Any]:
    idx_map = {c: i for i, c in enumerate(ERROR_ORDER)}
    k = len(ERROR_ORDER)
    matrix = [[0] * k for _ in range(k)]
    for c in cases:
        gt = c["ground_truth_error"]
        pred = c["predictions"].get(strategy, {}).get("error_type", "SEMANTIC_ERROR")
        if gt in idx_map and pred in idx_map:
            matrix[idx_map[gt]][idx_map[pred]] += 1
    return {
        "labels": ERROR_ORDER,
        "labels_vi": [ERROR_TAXONOMY[e]["label_vi"] for e in ERROR_ORDER],
        "matrix": matrix,
    }


def _inject_morphological_ocr_noise(solution: str, noise_rate: float, rng: random.Random) -> Tuple[str, bool]:
    """
    Simulate messy student handwriting OCR misreads by perturbing a fraction of digits
    inside equations using real morphological confusions (1<->7, 3<->8, 5<->6, 0<->8).
    """
    if noise_rate <= 0.0:
        return solution, False

    lines = solution.splitlines()
    perturbed = False
    new_lines = []
    for ln in lines:
        if "=" in ln and rng.random() < noise_rate * 2.5:
            # Find digit positions in the equation portion
            eq_pos = ln.find("=")
            # Perturb 1 confusable digit in this equation line
            candidates = [
                i for i, ch in enumerate(ln)
                if ch in MORPHOLOGICAL_CONFUSIONS and ch.isdigit() and abs(i - eq_pos) <= 18
            ]
            if candidates:
                pos = rng.choice(candidates)
                ch = ln[pos]
                alt = rng.choice(MORPHOLOGICAL_CONFUSIONS[ch])
                ln = ln[:pos] + alt + ln[pos + 1 :]
                perturbed = True
        new_lines.append(ln)
    return "\n".join(new_lines), perturbed


def run_ocr_robustness_experiment(data: Dict[str, Any], grader: MathGrader) -> Dict[str, Any]:
    """Experiment 2: Evaluate grading QWK and OCR Guard detection across 0%..20% noise."""
    problems_by_id = {p["id"]: p for p in data["problems"]}
    submissions = data["submissions"]
    noise_levels = [0.0, 0.05, 0.10, 0.15, 0.20]
    curves: List[Dict[str, Any]] = []

    for lvl in noise_levels:
        rng = random.Random(42 + int(lvl * 100))
        recs_direct = []
        recs_v_cot = []
        recs_verified = []
        perturbed_total = 0
        guard_detected = 0

        for sub in submissions:
            prob = problems_by_id[sub["problem_id"]]
            noisy_sol, was_perturbed = _inject_morphological_ocr_noise(sub["student_solution"], lvl, rng)
            if was_perturbed:
                perturbed_total += 1
                guard = analyze_ocr_risk(noisy_sol, prob["problem_text"])
                if guard["suspected_misreads"] or guard["risk_level"] != "none":
                    guard_detected += 1

            for sid, bucket in (("direct", recs_direct), ("vanilla_cot", recs_v_cot), ("verified_cot", recs_verified)):
                out = grader.grade(prob, noisy_sol, strategy=sid, use_external_if_configured=False)
                bucket.append(
                    {
                        "ground_truth_score": sub["ground_truth_score"],
                        "pred_score": out["score"],
                        "ground_truth_error": sub["ground_truth_error"],
                        "pred_error": out["error_type"],
                        "latency_ms": out["latency_ms"],
                    }
                )

        m_dir = evaluate_predictions(recs_direct)
        m_van = evaluate_predictions(recs_v_cot)
        m_ver = evaluate_predictions(recs_verified)
        guard_recall = round(100.0 * guard_detected / perturbed_total, 1) if perturbed_total > 0 else 100.0

        curves.append(
            {
                "noise_pct": int(lvl * 100),
                "perturbed_samples": perturbed_total,
                "direct_qwk": m_dir["qwk"],
                "vanilla_cot_qwk": m_van["qwk"],
                "verified_cot_qwk": m_ver["qwk"],
                "verified_cot_mae": m_ver["mae"],
                "ocr_guard_recall_pct": guard_recall,
            }
        )

    return {"curves": curves}


def run_difficulty_stratification(data: Dict[str, Any], main_report: Dict[str, Any]) -> Dict[str, Any]:
    """Experiment 3: Stratify accuracy & QWK by problem difficulty (Easy / Medium / Hard)."""
    prob_diff = {p["id"]: p.get("difficulty", "medium") for p in data["problems"]}
    tier_labels = {
        "easy": "Dễ (Toán 2 bước — P3, P4, P10)",
        "medium": "Trung bình (Toán 3–4 bước — P1, P2, P5, P7, P8, P9)",
        "hard": "Khó (Đại số & Lập phương trình — P6, P11, P12)",
    }
    tiers = []
    for diff_key in ("easy", "medium", "hard"):
        tier_cases = [c for c in main_report["cases"] if prob_diff.get(c["problem_id"]) == diff_key]
        row: Dict[str, Any] = {
            "difficulty": diff_key,
            "label": tier_labels[diff_key],
            "n_samples": len(tier_cases),
        }
        for sid in ("direct", "vanilla_cot", "verified_cot"):
            recs = [
                {
                    "ground_truth_score": c["ground_truth_score"],
                    "pred_score": c["predictions"][sid]["score"],
                    "ground_truth_error": c["ground_truth_error"],
                    "pred_error": c["predictions"][sid]["error_type"],
                }
                for c in tier_cases
            ]
            m = evaluate_predictions(recs)
            row[sid] = {
                "qwk": m["qwk"],
                "mae": m["mae"],
                "exact_acc": m["exact_acc"],
                "error_macro_f1": m["error_macro_f1"],
            }
        tiers.append(row)
    return {"tiers": tiers}


def run_system_performance_benchmark(data: Dict[str, Any], grader: MathGrader) -> Dict[str, Any]:
    """Experiment 4: System latency (p50, p95, p99) & throughput benchmark across strategies."""
    problems_by_id = {p["id"]: p for p in data["problems"]}
    submissions = data["submissions"]
    perf_rows = []

    for sid, label in (
        ("direct", "Direct Prompting"),
        ("vanilla_cot", "Vanilla CoT"),
        ("verified_cot", "Verified-CoT (Full + AST + OCR Guard)"),
    ):
        latencies: List[float] = []
        t_start = time.perf_counter()
        for sub in submissions:
            prob = problems_by_id[sub["problem_id"]]
            out = grader.grade(prob, sub["student_solution"], strategy=sid, use_external_if_configured=False)
            latencies.append(float(out["latency_ms"]))
        total_sec = max(1e-6, time.perf_counter() - t_start)
        latencies.sort()
        perf_rows.append(
            {
                "strategy": sid,
                "label": label,
                "n_samples": len(submissions),
                "total_ms": round(total_sec * 1000, 2),
                "avg_ms": round(sum(latencies) / len(latencies), 3),
                "p50_ms": _percentile(latencies, 50),
                "p95_ms": _percentile(latencies, 95),
                "p99_ms": _percentile(latencies, 99),
                "throughput_per_sec": round(len(submissions) / total_sec, 1),
            }
        )
    return {"benchmarks": perf_rows}


def run_all_experiments(
    llm_client: Optional[LLMClient] = None,
    use_external: bool = False,
    export_json: bool = True,
) -> Dict[str, Any]:
    data = load_benchmark_dataset()
    grader = MathGrader(llm_client=llm_client)

    main_report = run_benchmark(llm_client=llm_client, use_external=use_external)
    confusion = compute_confusion_matrix(main_report["cases"], strategy="verified_cot")
    ocr_exp = run_ocr_robustness_experiment(data, grader)
    diff_exp = run_difficulty_stratification(data, main_report)
    perf_exp = run_system_performance_benchmark(data, grader)
    eda_exp = run_eda_pipeline(export_files=export_json)

    full_report = {
        "metadata": data["metadata"],
        "exp1_main_and_ablation": main_report,
        "exp1_confusion_matrix": confusion,
        "exp2_ocr_robustness": ocr_exp,
        "exp3_difficulty_stratification": diff_exp,
        "exp4_system_performance": perf_exp,
        "eda": eda_exp,
    }

    if export_json:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUTPUT_DIR / "experiments_report.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(full_report, f, ensure_ascii=False, indent=2)

    return full_report


if __name__ == "__main__":
    rep = run_all_experiments(use_external=False, export_json=True)
    print(rep["exp1_main_and_ablation"]["markdown_report"])
    print("\n=== Thí nghiệm 2: Độ vững trước nhiễu chữ viết tay OCR (0% - 20%) ===")
    for row in rep["exp2_ocr_robustness"]["curves"]:
        print(
            f"  Nhiễu {row['noise_pct']:2d}% ({row['perturbed_samples']:2d} mẫu bị nhiễu): "
            f"Direct QWK={row['direct_qwk']:.3f} | Vanilla={row['vanilla_cot_qwk']:.3f} | "
            f"Verified-CoT={row['verified_cot_qwk']:.3f} | OCR Guard phát hiện={row['ocr_guard_recall_pct']}%"
        )
    print("\n=== Thí nghiệm 3: Phân tầng theo độ khó bài toán ===")
    for t in rep["exp3_difficulty_stratification"]["tiers"]:
        print(
            f"  {t['label']} (n={t['n_samples']}): "
            f"Direct QWK={t['direct']['qwk']:.3f} -> Vanilla={t['vanilla_cot']['qwk']:.3f} -> "
            f"Verified-CoT={t['verified_cot']['qwk']:.3f} (F1={t['verified_cot']['error_macro_f1']}%)"
        )
    print("\n=== Thí nghiệm 4: Hiệu năng hệ thống ===")
    for b in rep["exp4_system_performance"]["benchmarks"]:
        print(
            f"  {b['label']:38s}: avg={b['avg_ms']:.2f}ms | p95={b['p95_ms']:.2f}ms | "
            f"throughput={b['throughput_per_sec']} bài/giây"
        )
