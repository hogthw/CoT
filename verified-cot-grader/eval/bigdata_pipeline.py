"""
Partitioned Map-Reduce Data Engineering & Exploratory Data Analysis (EDA) Pipeline.

Supports:
  - Ingesting JSONL / CSV submission streams (ViMath-CoT-120 or imported batches)
  - Parallel sharded feature extraction (Map phase) across worker partitions
  - Statistical aggregation & feature-score correlation analysis (Reduce phase)
  - Exporting engineered feature matrix (CSV) & EDA summary (JSON) for ML/AI analysis

Run from CLI:
  python3 -m eval.bigdata_pipeline
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.math_verifier import verify_solution_steps
from eval.metrics import compute_pearson

DEFAULT_JSONL = ROOT_DIR / "data" / "vimath_cot_120.jsonl"
OUTPUT_DIR = ROOT_DIR / "outputs"


def _extract_record_features(rec: Dict[str, Any]) -> Dict[str, Any]:
    """Map phase: extract 12 quantitative features from a single student submission."""
    sol = rec.get("student_solution", "")
    ver = verify_solution_steps(sol)
    summary = ver["summary"]
    steps = ver["steps"]

    char_len = len(sol)
    word_count = len(re.findall(r"\S+", sol))
    step_count = summary["total_steps"]
    eq_count = summary["total_equations"]
    valid_eq_ratio = round(summary["valid_equations"] / eq_count, 4) if eq_count > 0 else 0.0
    calc_err_cnt = summary["calculator_errors"]
    alg_err_cnt = summary["algebra_errors"]
    ecf_cnt = sum(1 for st in steps if st.get("is_error_carried_forward"))
    has_answer_marker = 1 if re.search(r"(đáp số|đáp án|vậy|kết quả)", sol, flags=re.IGNORECASE) else 0

    exp_ans = rec.get("expected_answer")
    stu_ans = ver["final_answer"]
    answer_match = (
        1
        if (exp_ans is not None and stu_ans is not None and abs(float(exp_ans) - float(stu_ans)) <= 1e-4 * max(1.0, abs(float(exp_ans))))
        else 0
    )

    diff_map = {"easy": 1, "medium": 2, "hard": 3}
    diff_num = diff_map.get(str(rec.get("difficulty", "medium")).lower(), 2)

    return {
        "id": rec.get("id", ""),
        "problem_id": rec.get("problem_id", ""),
        "class_name": rec.get("class_name", ""),
        "grade": rec.get("grade", ""),
        "difficulty": rec.get("difficulty", "medium"),
        "topic": rec.get("topic", ""),
        "ground_truth_score": float(rec.get("ground_truth_score", 0.0)),
        "ground_truth_error": rec.get("ground_truth_error", ""),
        # 12 Engineered Features
        "char_len": char_len,
        "word_count": word_count,
        "step_count": step_count,
        "equation_count": eq_count,
        "valid_eq_ratio": valid_eq_ratio,
        "calc_error_count": calc_err_cnt,
        "algebra_error_count": alg_err_cnt,
        "ecf_count": ecf_cnt,
        "has_answer_marker": has_answer_marker,
        "answer_matches_expected": answer_match,
        "difficulty_level": diff_num,
        "eq_per_step": round(eq_count / max(1, step_count), 4),
    }


def _map_partition(partition: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [_extract_record_features(rec) for rec in partition]


def run_eda_pipeline(
    jsonl_path: Optional[Path] = None,
    num_partitions: int = 4,
    export_files: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    path = jsonl_path or DEFAULT_JSONL
    records: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    # Partition data into shards & run parallel Map phase
    k = max(1, min(num_partitions, len(records)))
    shards: List[List[Dict[str, Any]]] = [[] for _ in range(k)]
    for i, rec in enumerate(records):
        shards[i % k].append(rec)

    featured: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=k) as pool:
        for part_res in pool.map(_map_partition, shards):
            featured.extend(part_res)
    featured.sort(key=lambda r: r["id"])

    # Reduce phase: EDA aggregations
    n = len(featured)
    scores = [r["ground_truth_score"] for r in featured]
    numeric_cols = [
        ("char_len", "Độ dài ký tự"),
        ("word_count", "Số từ"),
        ("step_count", "Số bước lập luận"),
        ("equation_count", "Số biểu thức / phương trình"),
        ("valid_eq_ratio", "Tỉ lệ biểu thức hợp lệ"),
        ("calc_error_count", "Số lỗi tính toán"),
        ("algebra_error_count", "Số lỗi đại số"),
        ("ecf_count", "Số bước lỗi dây chuyền (ECF)"),
        ("answer_matches_expected", "Khớp đáp số cuối (0/1)"),
        ("difficulty_level", "Mức độ khó (1-3)"),
    ]

    feature_stats: List[Dict[str, Any]] = []
    for col, label in numeric_cols:
        vals = [float(r[col]) for r in featured]
        mean = sum(vals) / max(1, n)
        var = sum((v - mean) ** 2 for v in vals) / max(1, n)
        std = math.sqrt(var)
        corr = compute_pearson(vals, scores)
        feature_stats.append(
            {
                "feature": col,
                "label": label,
                "mean": round(mean, 3),
                "std": round(std, 3),
                "min": round(min(vals), 3) if vals else 0,
                "max": round(max(vals), 3) if vals else 0,
                "corr_with_score": corr,
            }
        )

    def group_counts(key: str) -> List[Dict[str, Any]]:
        buckets: Dict[str, List[float]] = {}
        for r in featured:
            buckets.setdefault(str(r[key]), []).append(r["ground_truth_score"])
        out = []
        for gval, gscores in sorted(buckets.items()):
            out.append(
                {
                    "group": gval,
                    "count": len(gscores),
                    "percent": round(100.0 * len(gscores) / max(1, n), 1),
                    "avg_score": round(sum(gscores) / len(gscores), 3),
                }
            )
        return out

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    eda_report = {
        "pipeline": {
            "engine": "Partitioned Map-Reduce Python Pipeline (Spark-Schema Compatible)",
            "partitions": k,
            "source_file": str(path.name),
            "total_records": n,
            "num_features": len(numeric_cols) + 2,
            "processing_time_ms": elapsed_ms,
            "throughput_rec_per_sec": round(n / max(1e-4, elapsed_ms / 1000.0), 1),
        },
        "target_summary": {
            "mean_score": round(sum(scores) / max(1, n), 3),
            "std_score": round(math.sqrt(sum((s - sum(scores) / max(1, n)) ** 2 for s in scores) / max(1, n)), 3),
            "min_score": min(scores) if scores else 0.0,
            "max_score": max(scores) if scores else 2.0,
        },
        "by_error_class": group_counts("ground_truth_error"),
        "by_difficulty": group_counts("difficulty"),
        "by_grade": group_counts("grade"),
        "by_class": group_counts("class_name"),
        "feature_stats": feature_stats,
    }

    if export_files:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        feat_csv = OUTPUT_DIR / "features_vimath_120.csv"
        if featured:
            with open(feat_csv, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(featured[0].keys()))
                writer.writeheader()
                writer.writerows(featured)
        eda_json = OUTPUT_DIR / "eda_summary.json"
        with open(eda_json, "w", encoding="utf-8") as f:
            json.dump(eda_report, f, ensure_ascii=False, indent=2)

    return eda_report


if __name__ == "__main__":
    rep = run_eda_pipeline()
    print(f"Pipeline hoàn tất: {rep['pipeline']['total_records']} bản ghi trong {rep['pipeline']['processing_time_ms']} ms ({rep['pipeline']['throughput_rec_per_sec']} rec/s)")
    print("Phân bố 6 nhóm lỗi:")
    for item in rep["by_error_class"]:
        print(f"  - {item['group']:22s}: {item['count']:3d} ({item['percent']:4.1f}%) | TB={item['avg_score']}")
    print("Top đặc trưng tương quan mạnh nhất với điểm:")
    for fs in sorted(rep["feature_stats"], key=lambda x: abs(x["corr_with_score"]), reverse=True)[:5]:
        print(f"  - {fs['feature']:24s}: r = {fs['corr_with_score']:+.4f} (mean={fs['mean']}, std={fs['std']})")
