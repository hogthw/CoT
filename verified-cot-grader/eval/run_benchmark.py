"""
Benchmark & Ablation Study Runner for Verified-CoT Math Auto-Grader.

Compares 5 strategies on ViMath-CoT-Grade30:
  1. direct                    - Standard Prompting (Baseline 1)
  2. vanilla_cot               - Vanilla CoT Prompting (Baseline 2 — Wei et al., 2022)
  3. ablation_cot_after_score  - Ablation: Reasoning After Score (Wei et al., Section 3.3)
  4. ablation_no_verifier      - Ablation: Rubric CoT without Symbolic Math Verifier
  5. verified_cot              - Proposed: Verified-CoT (Rubric + Safe AST/Symbolic Verifier + Error Taxonomy)

Run from CLI:
  python3 -m eval.run_benchmark
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.grader import MathGrader
from backend.llm_client import LLMClient
from eval.metrics import evaluate_predictions


STRATEGY_META = [
    {
        "id": "direct",
        "name": "Direct Prompting (Baseline 1)",
        "group": "Baseline",
        "description": "Chấm điểm trực tiếp từ đề và đáp số cuối, không suy luận trung gian (Standard Prompting).",
    },
    {
        "id": "vanilla_cot",
        "name": "Vanilla CoT (Baseline 2 — Wei et al.)",
        "group": "Baseline",
        "description": "Suy luận từng bước bằng ngôn ngữ tự nhiên nhưng không có bộ kiểm chứng toán học.",
    },
    {
        "id": "ablation_cot_after_score",
        "name": "Ablation: Reasoning After Score",
        "group": "Ablation",
        "description": "Cho điểm trước rồi giải thích sau (mô phỏng Mục 3.3, Hình 5 bài báo gốc).",
    },
    {
        "id": "ablation_no_verifier",
        "name": "Ablation: Verified-CoT (không Verifier)",
        "group": "Ablation",
        "description": "Giữ đối chiếu biểu điểm từng bước nhưng tắt bộ kiểm chứng phép tính Python/AST.",
    },
    {
        "id": "verified_cot",
        "name": "Verified-CoT (Đề xuất)",
        "group": "Proposed",
        "description": "Phân rã biểu điểm + Kiểm chứng biểu thức số học & đại số + Phát hiện lỗi dây chuyền & phân loại lỗi D.1/D.2.",
    },
]


def load_benchmark_dataset(dataset_path: Optional[Path] = None) -> Dict[str, Any]:
    path = dataset_path or (ROOT_DIR / "data" / "benchmark_vn_math.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_benchmark(
    llm_client: Optional[LLMClient] = None,
    use_external: bool = False,
    strategies: Optional[List[str]] = None,
    dataset_path: Optional[Path] = None,
) -> Dict[str, Any]:
    data = load_benchmark_dataset(dataset_path)
    problems_by_id = {p["id"]: p for p in data["problems"]}
    submissions = data["submissions"]
    grader = MathGrader(llm_client=llm_client)

    chosen_ids = strategies or [s["id"] for s in STRATEGY_META]
    results_by_strategy: List[Dict[str, Any]] = []
    detailed_cases: List[Dict[str, Any]] = []

    case_map: Dict[str, Dict[str, Any]] = {}
    for sub in submissions:
        prob = problems_by_id[sub["problem_id"]]
        case_map[sub["id"]] = {
            "id": sub["id"],
            "problem_id": sub["problem_id"],
            "problem_title": prob["title"],
            "student_name": sub["student_name"],
            "ground_truth_score": sub["ground_truth_score"],
            "ground_truth_error": sub["ground_truth_error"],
            "note": sub.get("note", ""),
            "predictions": {},
        }

    for meta in STRATEGY_META:
        sid = meta["id"]
        if sid not in chosen_ids:
            continue
        records = []
        for sub in submissions:
            prob = problems_by_id[sub["problem_id"]]
            out = grader.grade(
                prob,
                sub["student_solution"],
                strategy=sid,
                use_external_if_configured=use_external,
            )
            records.append(
                {
                    "id": sub["id"],
                    "ground_truth_score": sub["ground_truth_score"],
                    "pred_score": out["score"],
                    "ground_truth_error": sub["ground_truth_error"],
                    "pred_error": out["error_type"],
                    "latency_ms": out["latency_ms"],
                }
            )
            case_map[sub["id"]]["predictions"][sid] = {
                "score": out["score"],
                "error_type": out["error_type"],
                "diff": round(out["score"] - sub["ground_truth_score"], 2),
            }

        metrics = evaluate_predictions(records, max_score=float(data["metadata"].get("max_score_scale", 2.0)))
        results_by_strategy.append(
            {
                "id": sid,
                "name": meta["name"],
                "group": meta["group"],
                "description": meta["description"],
                "metrics": metrics,
            }
        )

    detailed_cases = list(case_map.values())
    markdown_table = build_markdown_report(results_by_strategy, data["metadata"])

    return {
        "metadata": data["metadata"],
        "use_external_llm": use_external,
        "summary": results_by_strategy,
        "cases": detailed_cases,
        "markdown_report": markdown_table,
    }


def build_markdown_report(summary: List[Dict[str, Any]], metadata: Dict[str, Any]) -> str:
    lines = [
        f"## Bảng Kết quả Thực nghiệm & Ablation Study ({metadata.get('name', 'Benchmark')})",
        "",
        "| Phương pháp | Nhóm | QWK ↑ | Pearson r ↑ | MAE ↓ | Đúng điểm (%) ↑ | Lệch ≤0.25 (%) ↑ | Error F1 (%) ↑ |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for item in summary:
        m = item["metrics"]
        bold = "**" if item["id"] == "verified_cot" else ""
        lines.append(
            f"| {bold}{item['name']}{bold} | {item['group']} | "
            f"{bold}{m['qwk']:.4f}{bold} | {bold}{m['pearson_r']:.4f}{bold} | "
            f"{bold}{m['mae']:.4f}{bold} | {bold}{m['exact_acc']:.1f}%{bold} | "
            f"{bold}{m['within_025_acc']:.1f}%{bold} | {bold}{m['error_macro_f1']:.1f}%{bold} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    report = run_benchmark(use_external=False)
    print(report["markdown_report"])
    print("\n--- Các mẫu lệch điểm của Verified-CoT (nếu có) ---")
    misses = [
        c for c in report["cases"]
        if abs(c["predictions"]["verified_cot"]["diff"]) > 1e-6
        or c["predictions"]["verified_cot"]["error_type"] != c["ground_truth_error"]
    ]
    if not misses:
        print("Không có mẫu lệch nào!")
    for c in misses:
        vp = c["predictions"]["verified_cot"]
        print(
            f"  {c['id']} ({c['problem_id']}): GT={c['ground_truth_score']} ({c['ground_truth_error']}) "
            f"vs Pred={vp['score']} ({vp['error_type']})"
        )
