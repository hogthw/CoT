"""
Verified-CoT Math Auto-Grader Engine.

Implements and compares grading methodologies anchored on:
  Wei et al. (2022), "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models" (NeurIPS 2022)

Supported strategies (for Product + Scientific Research Ablation Study):
  1. direct                    - Standard Prompting baseline (answer-centric, no CoT)
  2. vanilla_cot               - Few-shot Chain-of-Thought baseline (Wei et al., 2022)
  3. verified_cot              - Proposed: Rubric-Aligned CoT + Safe Symbolic Math Verifier + Error Taxonomy
  4. ablation_no_verifier      - Ablation: Rubric CoT without Symbolic Math Verifier
  5. ablation_cot_after_score  - Ablation: Reasoning generated after scoring (Wei et al., Section 3.3)
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from .llm_client import LLMClient
from .math_verifier import (
    extract_final_answer,
    extract_numbers,
    format_number,
    normalize_math_expr,
    split_student_steps,
    verify_solution_steps,
)
from .ocr_guard import analyze_ocr_risk


ERROR_TAXONOMY = {
    "CORRECT": {
        "code": "CORRECT",
        "label_vi": "Đúng hoàn toàn",
        "paper_ref": "Appendix D.1 (Correct CoT)",
        "color": "green",
    },
    "CORRECT_BY_CHANCE": {
        "code": "CORRECT_BY_CHANCE",
        "label_vi": "Đáp số đúng nhưng suy luận sai / thiếu lập luận",
        "paper_ref": "Appendix D.1 (Correct by chance / Inverted semantics)",
        "color": "amber",
    },
    "CALCULATOR_ERROR": {
        "code": "CALCULATOR_ERROR",
        "label_vi": "Lỗi tính toán / biến đổi đại số",
        "paper_ref": "Appendix D.2 (Calculator error)",
        "color": "amber",
    },
    "SYMBOL_MAPPING_ERROR": {
        "code": "SYMBOL_MAPPING_ERROR",
        "label_vi": "Gán nhầm số liệu / đại lượng từ đề bài",
        "paper_ref": "Appendix D.2 (Symbol mapping error)",
        "color": "orange",
    },
    "ONE_STEP_MISSING": {
        "code": "ONE_STEP_MISSING",
        "label_vi": "Thiếu bước suy luận",
        "paper_ref": "Appendix D.2 (One step missing error)",
        "color": "orange",
    },
    "SEMANTIC_ERROR": {
        "code": "SEMANTIC_ERROR",
        "label_vi": "Hiểu sai đề / Lập luận mâu thuẫn",
        "paper_ref": "Appendix D.2 (Semantic understanding / Incoherent CoT)",
        "color": "red",
    },
}


def _round_quarter(score: float, max_score: float) -> float:
    """Round score to nearest 0.25 step, clamped to [0, max_score]."""
    clamped = max(0.0, min(max_score, score))
    return round(clamped * 4.0) / 4.0


def _nums_close(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= 1e-4 * max(1.0, abs(a), abs(b))


def _keyword_overlap(text: str, keywords: List[str]) -> float:
    if not keywords:
        return 0.0
    low = text.lower()
    hits = sum(1 for kw in keywords if kw.lower() in low)
    return hits / len(keywords)


def suggest_rubric(problem_text: str, reference_solution: str, max_score: float = 2.0) -> List[Dict[str, Any]]:
    """
    Automatically decompose a reference solution into structured rubric checkpoints
    with verified intermediate values and suggested partial-credit weights.
    """
    ver = verify_solution_steps(reference_solution)
    steps = ver["steps"]
    if not steps:
        return [
            {
                "id": "R1",
                "title": "Lập luận và tính toán chính xác",
                "points": round(max_score, 2),
                "expected_values": [],
                "keywords": [],
                "is_final": True,
            }
        ]

    # Filter out pure "Đáp số:" repetition if there are >= 2 steps with math
    meaningful = []
    for st in steps:
        low = st["raw_text"].lower()
        if len(steps) > 1 and (low.startswith("đáp số") or low.startswith("đáp án")) and not st["equations"]:
            continue
        meaningful.append(st)
    if not meaningful:
        meaningful = steps

    n = len(meaningful)
    # Allocate points cleanly in 0.25 increments
    base = round((max_score / n) * 4) / 4
    if base <= 0:
        base = 0.25
    alloc = [base] * n
    diff = round((max_score - sum(alloc)) * 4) / 4
    alloc[-1] = max(0.25, round((alloc[-1] + diff) * 4) / 4)

    rubric: List[Dict[str, Any]] = []
    for idx, st in enumerate(meaningful):
        expected_vals: List[float] = []
        for eq in st["equations"]:
            if eq.get("expected_value") is not None:
                expected_vals.append(eq["expected_value"])
            elif eq.get("roots"):
                expected_vals.extend(eq["roots"])
            elif eq.get("claimed_value") is not None:
                expected_vals.append(eq["claimed_value"])
        if not expected_vals and st["numbers_found"]:
            expected_vals.append(st["numbers_found"][-1])

        # Extract meaningful Vietnamese keywords (>2 chars, non-numeric)
        words = re.findall(r"[a-zA-ZÀ-ỹ]{3,}", st["raw_text"].lower())
        stop = {"vậy", "nên", "suy", "cho", "của", "các", "một", "được", "như", "sau", "tính", "bằng", "còn", "lại"}
        kws = []
        for w in words:
            if w not in stop and w not in kws:
                kws.append(w)
            if len(kws) >= 4:
                break

        rubric.append(
            {
                "id": f"R{idx + 1}",
                "title": st["raw_text"][:90] + ("..." if len(st["raw_text"]) > 90 else ""),
                "points": alloc[idx],
                "expected_values": list(dict.fromkeys(expected_vals)),
                "keywords": kws,
                "is_final": idx == n - 1,
            }
        )
    return rubric


def _match_rubric_steps(
    rubric: List[Dict[str, Any]],
    verification: Dict[str, Any],
    problem_text: str,
    use_verifier: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Align student steps with rubric checkpoints and detect error types.
    Returns (rubric_results, diagnostics).
    """
    student_steps = verification["steps"]
    problem_nums = set(extract_numbers(problem_text))

    rubric_results: List[Dict[str, Any]] = []
    matched_student_indices = set()
    used_valid_equations = 0
    matched_checkpoints = 0
    partial_checkpoints = 0

    # Collect equations already given in the problem statement so merely copying them doesn't earn step credit
    problem_eq_norms = {
        normalize_math_expr(eq).replace(" ", "")
        for eq in verify_solution_steps(problem_text)["steps"]
        for eq in [e["raw"] for e in eq["equations"]]
    }

    for r_idx_pos, item in enumerate(rubric):
        r_points = float(item.get("points", 0.5))
        expected_vals = [float(v) for v in item.get("expected_values", [])]
        keywords = item.get("keywords", [])
        is_final_item = bool(item.get("is_final", r_idx_pos == len(rubric) - 1))

        best_idx = -1
        best_score = -1.0
        best_reason = ""
        best_status = "missing"  # "full" | "partial_calc" | "partial_ecf" | "missing"

        for s_idx, st in enumerate(student_steps):
            if s_idx in matched_student_indices:
                continue
            eqs = st["equations"]
            # Skip steps that ONLY restate the exact equation given in the problem statement
            if eqs and all(
                normalize_math_expr(eq["raw"]).replace(" ", "") in problem_eq_norms
                for eq in eqs
            ):
                continue

            kw_sim = _keyword_overlap(st["raw_text"], keywords)

            # Collect values produced by this step
            claimed_vals = []
            true_vals = []
            roots_vals = []
            has_assignment = False
            has_non_assignment_alg = False
            for eq in eqs:
                if eq.get("claimed_value") is not None:
                    claimed_vals.append(eq["claimed_value"])
                if eq.get("expected_value") is not None:
                    true_vals.append(eq["expected_value"])
                if eq.get("roots"):
                    roots_vals.extend(eq["roots"])
                if eq.get("kind") == "assignment":
                    has_assignment = True
                elif eq.get("kind") == "algebraic":
                    has_non_assignment_alg = True

            all_step_nums = st["numbers_found"]

            # 1) Exact mathematical match (either valid calculation producing expected value or algebraic root match)
            exact_hit = False
            calc_err_hit = False
            ecf_hit = False

            if expected_vals:
                for ev in expected_vals:
                    # Check algebraic root match:
                    # - Non-final rubric item needs an intermediate algebraic step (not just final "x = 7")
                    # - Final rubric item for algebraic equation solving requires isolated variable ("x = 7"), NOT unsolved "2x = 14"
                    if any(_nums_close(ev, rv) for rv in roots_vals) and not st["has_math_error"]:
                        if has_assignment and not has_non_assignment_alg and not is_final_item and len(rubric) > 1:
                            pass
                        elif has_non_assignment_alg and not has_assignment and is_final_item and len(rubric) > 1:
                            pass
                        else:
                            exact_hit = True
                    elif any(_nums_close(ev, cv) for cv in claimed_vals):
                        if use_verifier and st["has_math_error"]:
                            # Claimed value matches by coincidence despite math error!
                            calc_err_hit = True
                        else:
                            exact_hit = True
                    elif use_verifier and any(_nums_close(ev, tv) for tv in true_vals) and st["has_math_error"]:
                        # Student set up the EXACT right expression, only calculated the RHS wrong!
                        calc_err_hit = True
                    elif not eqs and any(_nums_close(ev, n) for n in all_step_nums) and kw_sim >= 0.25:
                        exact_hit = True
            else:
                if kw_sim >= 0.45 and (not use_verifier or not st["has_math_error"]):
                    exact_hit = True

            # Check ECF: student's step matches keywords & has a valid equation using wrong prev number
            if not exact_hit and not calc_err_hit and use_verifier and st["is_error_carried_forward"]:
                ecf_hit = True

            candidate_score = 0.0
            candidate_status = "missing"
            candidate_reason = ""

            if exact_hit:
                candidate_score = 1.0 + kw_sim * 0.5
                candidate_status = "full"
                candidate_reason = f"Khớp bước {st['step_index']}: lập luận và giá trị trung gian chính xác."
            elif calc_err_hit:
                candidate_score = 0.75 + kw_sim * 0.4
                candidate_status = "partial_calc"
                candidate_reason = (
                    f"Khớp bước {st['step_index']}: thiết lập đúng phép tính nhưng sai kết quả số học "
                    f"({st['error_detail']}). Cho điểm thành phần hướng làm."
                )
            elif ecf_hit:
                candidate_score = 0.7 + kw_sim * 0.4
                candidate_status = "partial_ecf"
                candidate_reason = (
                    f"Khớp bước {st['step_index']}: áp dụng đúng phương pháp trên số liệu sai từ bước trước "
                    f"(Lỗi dây chuyền - Error Carried Forward)."
                )

            if candidate_score > best_score and candidate_status != "missing":
                best_score = candidate_score
                best_idx = s_idx
                best_status = candidate_status
                best_reason = candidate_reason

        if best_status == "full":
            awarded = r_points
            matched_checkpoints += 1
            matched_student_indices.add(best_idx)
            if student_steps[best_idx]["equations"]:
                used_valid_equations += 1
        elif best_status == "partial_calc":
            awarded = _round_quarter(r_points * 0.5, r_points)
            partial_checkpoints += 1
            matched_student_indices.add(best_idx)
        elif best_status == "partial_ecf":
            awarded = _round_quarter(r_points * 0.75, r_points)
            partial_checkpoints += 1
            matched_student_indices.add(best_idx)
        else:
            awarded = 0.0
            best_reason = "Chưa tìm thấy bước lập luận hoặc phép tính tương ứng đạt yêu cầu."

        rubric_results.append(
            {
                "id": item.get("id", ""),
                "title": item.get("title", ""),
                "max_points": r_points,
                "awarded_points": awarded,
                "status": best_status,
                "matched_step_index": (best_idx + 1) if best_idx >= 0 else None,
                "reason": best_reason,
            }
        )

    # Detect symbol mapping error: ONLY when student has already solved >=1 step correctly
    # (showing they understand the setup) and then an unmatched valid equation multiplies/divides
    # with a wrong number from the problem statement (and has fewer remaining steps than missing rubric items,
    # or misses an intermediate step while attempting it with wrong substituted data).
    symbol_mapping_suspected = False
    if matched_checkpoints >= 1 and (len(rubric) - matched_checkpoints) >= 2:
        for r_res, r_item in zip(rubric_results, rubric):
            if r_res["status"] == "missing":
                kws = r_item.get("keywords", [])
                for s_idx, st in enumerate(student_steps):
                    if s_idx in matched_student_indices:
                        continue
                    if st["status"] == "valid" and st["equations"]:
                        kw_sim = _keyword_overlap(st["raw_text"], kws)
                        eq_lhs_nums = set(extract_numbers(st["equations"][0]["lhs"]))
                        if kw_sim >= 0.25 and (eq_lhs_nums & problem_nums):
                            symbol_mapping_suspected = True
                            r_res["reason"] = (
                                f"Bước {st['step_index']} đúng hướng diễn đạt nhưng ghép nhầm số liệu/đại lượng từ đề bài "
                                f"(Symbol mapping error)."
                            )
                            break

    diagnostics = {
        "matched_checkpoints": matched_checkpoints,
        "partial_checkpoints": partial_checkpoints,
        "total_checkpoints": len(rubric),
        "matched_student_indices": sorted(list(matched_student_indices)),
        "symbol_mapping_suspected": symbol_mapping_suspected,
        "used_valid_equations": used_valid_equations,
    }
    return rubric_results, diagnostics


def _classify_and_score_verified_cot(
    problem: Dict[str, Any],
    student_solution: str,
    use_verifier: bool = True,
) -> Dict[str, Any]:
    """
    Core Verified-CoT (and Ablation without Verifier) deterministic grading engine.
    """
    max_score = float(problem.get("max_score", 2.0))
    expected_answer = problem.get("expected_answer")
    expected_answer_f = float(expected_answer) if expected_answer is not None else None
    rubric = problem.get("rubric") or suggest_rubric(
        problem.get("problem_text", ""),
        problem.get("reference_solution", ""),
        max_score=max_score,
    )

    verification = verify_solution_steps(student_solution)
    steps = verification["steps"]
    student_final = verification["final_answer"]
    summary = verification["summary"]

    answer_correct = _nums_close(student_final, expected_answer_f)
    rubric_results, diag = _match_rubric_steps(
        rubric, verification, problem.get("problem_text", ""), use_verifier=use_verifier
    )

    raw_score = sum(r["awarded_points"] for r in rubric_results)
    has_math_err = summary["has_any_math_error"] if use_verifier else False
    total_eqs = summary["total_equations"]
    valid_eqs = summary["valid_equations"]

    # Check for Alternative Valid Path!
    # Student must have at least len(rubric) valid mathematical equations (cannot skip steps with 1 jump + "Đáp số"),
    # zero math errors, and reach the exact expected final answer.
    math_steps_count = sum(1 for st in steps if st["equations"])
    alternative_valid = (
        answer_correct
        and not has_math_err
        and total_eqs >= len(rubric)
        and math_steps_count >= len(rubric)
        and valid_eqs == total_eqs
        and diag["matched_checkpoints"] >= 1
    )

    if alternative_valid and raw_score < max_score:
        # Credit alternative valid method fairly!
        for r in rubric_results:
            if r["status"] == "missing":
                r["status"] = "full"
                r["awarded_points"] = r["max_points"]
                r["reason"] = "Chấp nhận cách giải khác hợp lệ (tất cả bước trung gian đã kiểm chứng đúng và ra đúng đáp số)."
        raw_score = max_score

    # Detect "Correct by Chance" (Wei et al., Appendix D.1):
    # Final answer matches, BUT either no valid reasoning steps, or has math error, or matched 0 intermediate steps.
    correct_by_chance = False
    if answer_correct and not alternative_valid:
        if total_eqs == 0 or has_math_err or (len(rubric) >= 2 and diag["matched_checkpoints"] < len(rubric)):
            correct_by_chance = True
            # Standard rubric policy: final answer without a valid complete reasoning chain
            # receives only minimal answer-only credit (25% of max_score)
            raw_score = _round_quarter(max_score * 0.25, max_score)
            for idx_r, r in enumerate(rubric_results):
                if idx_r == len(rubric_results) - 1:
                    r["awarded_points"] = raw_score
                    r["status"] = "partial_calc"
                    r["reason"] = "Đáp số cuối khớp nhưng thiếu/sai lập luận trung gian (Correct by chance) — chỉ tính điểm đáp số."
                else:
                    r["awarded_points"] = 0.0
                    r["status"] = "missing"

    # Classify primary error according to Wei et al. (2022) Appendix D.1 & D.2
    error_type = "SEMANTIC_ERROR"
    if answer_correct and not correct_by_chance and not has_math_err and raw_score >= max_score - 1e-6:
        error_type = "CORRECT"
    elif correct_by_chance:
        error_type = "CORRECT_BY_CHANCE"
    elif has_math_err and (diag["partial_checkpoints"] > 0 or diag["matched_checkpoints"] > 0):
        error_type = "CALCULATOR_ERROR"
    elif diag["symbol_mapping_suspected"]:
        error_type = "SYMBOL_MAPPING_ERROR"
    elif (
        not has_math_err
        and diag["matched_checkpoints"] >= 1
        and diag["matched_checkpoints"] == len(rubric) - 1
    ):
        error_type = "ONE_STEP_MISSING"
    elif has_math_err:
        error_type = "CALCULATOR_ERROR"
    elif diag["matched_checkpoints"] >= 1 and diag["matched_checkpoints"] < len(rubric):
        error_type = "ONE_STEP_MISSING"
    else:
        error_type = "SEMANTIC_ERROR"

    # If ablating verifier: simulate blind spot on subtle calculator errors when formula looks right
    if not use_verifier and summary["calculator_errors"] > 0:
        # Without verifier, LLM often misses arithmetic slip if wording matches rubric
        for r in rubric_results:
            if r["status"] == "missing":
                r_idx = rubric_results.index(r)
                kws = rubric[r_idx].get("keywords", [])
                for st in steps:
                    if st["status"] == "calculator_error" and _keyword_overlap(st["raw_text"], kws) >= 0.2:
                        r["status"] = "full"
                        r["awarded_points"] = r["max_points"]
                        r["reason"] = "[Không có Verifier] Nhận diện khớp lời giải nhưng không phát hiện phép tính sai."
                        break
        raw_score = sum(r["awarded_points"] for r in rubric_results)
        if answer_correct:
            error_type = "CORRECT"

    final_score = _round_quarter(raw_score, max_score)

    # Build CoT grading rationale (step-by-step explanation for teacher)
    cot_lines: List[str] = []
    cot_lines.append(
        f"Bước 1 (Phân tích đề & Đáp số chuẩn): Đáp số chuẩn là {format_number(expected_answer_f)}. "
        f"Học sinh tìm ra đáp số: {format_number(student_final) if student_final is not None else 'không rõ'}."
    )
    if use_verifier:
        cot_lines.append(
            f"Bước 2 (Kiểm chứng biểu thức Symbolic/AST): Kiểm tra {total_eqs} phép tính/phương trình — "
            f"Hợp lệ: {valid_eqs}/{total_eqs}, Lỗi tính toán: {summary['calculator_errors']}, Lỗi biến đổi đại số: {summary['algebra_errors']}."
        )
    else:
        cot_lines.append("Bước 2 (Ablation — Tắt Verifier): Bỏ qua bước kiểm chứng phép tính tự động.")

    for r in rubric_results:
        cot_lines.append(
            f"• [{r['id']}] {r['title']}: {r['awarded_points']}/{r['max_points']}đ — {r['reason']}"
        )

    err_meta = ERROR_TAXONOMY[error_type]
    cot_lines.append(
        f"Kết luận phân loại lỗi (theo Wei et al., 2022): {err_meta['label_vi']} ({err_meta['paper_ref']}). "
        f"Tổng điểm đề xuất: {final_score}/{max_score}."
    )

    feedback = _build_teacher_feedback(error_type, final_score, max_score, steps, rubric_results, expected_answer_f)

    return {
        "score": final_score,
        "max_score": max_score,
        "error_type": error_type,
        "error_meta": err_meta,
        "answer_correct": answer_correct,
        "student_final_answer": student_final,
        "expected_answer": expected_answer_f,
        "rubric_breakdown": rubric_results,
        "step_verifications": steps,
        "verifier_summary": summary,
        "cot_reasoning": "\n".join(cot_lines),
        "teacher_feedback": feedback,
        "alternative_method_accepted": alternative_valid,
    }


def _build_teacher_feedback(
    error_type: str,
    score: float,
    max_score: float,
    steps: List[Dict[str, Any]],
    rubric_results: List[Dict[str, Any]],
    expected_answer: Optional[float],
) -> str:
    if error_type == "CORRECT":
        return f"Bài làm xuất sắc ({score}/{max_score}đ). Các bước lập luận rõ ràng, phép tính chính xác và ra đúng đáp số {format_number(expected_answer)}."
    if error_type == "CORRECT_BY_CHANCE":
        return (
            f"Đáp số cuối ({format_number(expected_answer)}) trùng khớp nhưng quá trình lập luận chưa chặt chẽ hoặc có bước suy luận sai/thiếu. "
            f"Cần trình bày đầy đủ các phép tính trung gian để chứng minh cách giải ({score}/{max_score}đ)."
        )
    if error_type == "CALCULATOR_ERROR":
        bad_steps = [f"Bước {s['step_index']} ({s['error_detail']})" for s in steps if s["has_math_error"]]
        detail = "; ".join(bad_steps) if bad_steps else "có sai sót tính toán"
        return (
            f"Học sinh hiểu đúng phương pháp giải nhưng mắc lỗi tính toán/biến đổi tại: {detail}. "
            f"Đã chấm điểm thành phần cho hướng làm đúng ({score}/{max_score}đ)."
        )
    if error_type == "SYMBOL_MAPPING_ERROR":
        return (
            f"Học sinh nắm được dạng toán nhưng lấy nhầm số liệu/đại lượng từ đề bài khi lập phép tính. "
            f"Cần đọc kỹ lại dữ kiện đề bài trước khi thay số ({score}/{max_score}đ)."
        )
    if error_type == "ONE_STEP_MISSING":
        missing = [r["title"] for r in rubric_results if r["status"] == "missing"]
        miss_str = "; ".join(missing[:2]) if missing else "bước kết luận cuối cùng"
        return (
            f"Các bước đầu làm đúng nhưng bài giải bị dừng sớm, còn thiếu: {miss_str}. "
            f"Đã tính điểm thành phần cho các bước đã hoàn thành ({score}/{max_score}đ)."
        )
    return (
        f"Học sinh hiểu sai yêu cầu hoặc thiết lập sai quan hệ toán học giữa các đại lượng trong đề bài. "
        f"Đề xuất ôn lại bước phân tích đề và lập kế hoạch giải ({score}/{max_score}đ)."
    )


def _grade_direct_baseline(problem: Dict[str, Any], student_solution: str) -> Dict[str, Any]:
    """
    Baseline 1: Direct Prompting (Standard Prompting without CoT or Symbolic Verifier).
    Simulates typical answer-centric LLM grading:
      - Heavily anchored on final answer match (easily fooled by 'correct by chance').
      - Poor partial credit granularity when final answer is wrong.
    """
    max_score = float(problem.get("max_score", 2.0))
    expected_answer = problem.get("expected_answer")
    expected_answer_f = float(expected_answer) if expected_answer is not None else None
    steps = split_student_steps(student_solution)
    student_final = extract_final_answer(student_solution)
    answer_correct = _nums_close(student_final, expected_answer_f)

    if answer_correct:
        # Direct prompting almost always gives full score if final answer matches!
        score = max_score
        error_type = "CORRECT"
        rationale = f"[Direct Prompting] Đáp số cuối của học sinh ({format_number(student_final)}) khớp đáp số chuẩn ({format_number(expected_answer_f)}) → Chấm tối đa {score}/{max_score}."
    else:
        # Without step decomposition, direct grading tends to under-score partial credit harshly
        # or assign coarse score solely by text length
        if len(steps) >= 3:
            score = _round_quarter(max_score * 0.25, max_score)
        else:
            score = 0.0
        error_type = "SEMANTIC_ERROR"
        rationale = (
            f"[Direct Prompting] Đáp số cuối ({format_number(student_final)}) khác đáp số chuẩn ({format_number(expected_answer_f)}). "
            f"Không phân tích từng bước → Chấm nhanh {score}/{max_score}."
        )

    return {
        "score": score,
        "max_score": max_score,
        "error_type": error_type,
        "error_meta": ERROR_TAXONOMY[error_type],
        "answer_correct": answer_correct,
        "student_final_answer": student_final,
        "expected_answer": expected_answer_f,
        "rubric_breakdown": [],
        "step_verifications": [],
        "verifier_summary": {"total_steps": len(steps), "total_equations": 0, "valid_equations": 0, "calculator_errors": 0, "algebra_errors": 0, "has_any_math_error": False},
        "cot_reasoning": rationale,
        "teacher_feedback": rationale,
        "alternative_method_accepted": False,
    }


def _grade_vanilla_cot_baseline(problem: Dict[str, Any], student_solution: str) -> Dict[str, Any]:
    """
    Baseline 2: Vanilla CoT Prompting (Wei et al., 2022 — reasoning steps in natural language,
    NO external symbolic verifier and NO strict rubric checkpoint enforcement).
    Better than Direct on partial credit, but:
      - Can miss subtle calculator errors or algebraic sign errors
      - Can be partially fooled by fluent-but-wrong 'correct by chance' explanations
    """
    max_score = float(problem.get("max_score", 2.0))
    expected_answer = problem.get("expected_answer")
    expected_answer_f = float(expected_answer) if expected_answer is not None else None
    rubric = problem.get("rubric") or suggest_rubric(
        problem.get("problem_text", ""),
        problem.get("reference_solution", ""),
        max_score=max_score,
    )

    ver = verify_solution_steps(student_solution)
    steps = ver["steps"]
    student_final = ver["final_answer"]
    answer_correct = _nums_close(student_final, expected_answer_f)

    # Vanilla CoT checks textual step coverage without symbolic arithmetic verification
    matched_kw_steps = 0
    for r in rubric:
        kws = r.get("keywords", [])
        if any(_keyword_overlap(st["raw_text"], kws) >= 0.25 for st in steps):
            matched_kw_steps += 1
    coverage = matched_kw_steps / max(1, len(rubric))

    if answer_correct:
        if len(steps) <= 1 and ver["summary"]["total_equations"] == 0:
            # Even Vanilla CoT notices when student wrote ONLY the answer with 0 steps
            score = _round_quarter(max_score * 0.5, max_score)
            error_type = "CORRECT_BY_CHANCE"
            note = "Học sinh chỉ ghi đáp số, thiếu trình bày bước giải."
        else:
            # Vanilla CoT without symbolic verifier often overlooks wrong intermediate logic if answer matches!
            score = max_score
            error_type = "CORRECT"
            note = "Chuỗi bước có vẻ mạch lạc và ra đúng đáp số (chưa kiểm chứng biểu thức bằng bộ giải toán)."
    else:
        # Partial credit estimated from textual step coverage (no calculator verification)
        if coverage >= 0.75:
            score = _round_quarter(max_score * 0.5, max_score)
            error_type = "ONE_STEP_MISSING" if len(steps) < len(rubric) else "CALCULATOR_ERROR"
            note = "Học sinh trình bày khá đầy đủ các ý theo đề bài nhưng kết quả cuối chưa đúng."
        elif coverage >= 0.4:
            score = _round_quarter(max_score * 0.5, max_score)
            error_type = "ONE_STEP_MISSING"
            note = "Bài làm đúng một phần các bước đầu nhưng thiếu bước hoặc sai ở phần sau."
        else:
            score = _round_quarter(max_score * 0.25, max_score) if len(steps) >= 2 else 0.0
            error_type = "SEMANTIC_ERROR"
            note = "Lời giải lệch hướng so với yêu cầu đề bài và đáp số sai."

    cot_text = (
        f"[Vanilla CoT - Wei et al. (2022)]\n"
        f"- Số dòng lập luận học sinh viết: {len(steps)} dòng (độ phủ từ khóa so với lời giải chuẩn: {int(coverage * 100)}%).\n"
        f"- Đáp số học sinh: {format_number(student_final)} vs Đáp số chuẩn: {format_number(expected_answer_f)}.\n"
        f"- Đánh giá: {note} → Chấm {score}/{max_score}."
    )

    return {
        "score": score,
        "max_score": max_score,
        "error_type": error_type,
        "error_meta": ERROR_TAXONOMY[error_type],
        "answer_correct": answer_correct,
        "student_final_answer": student_final,
        "expected_answer": expected_answer_f,
        "rubric_breakdown": [],
        "step_verifications": [],
        "verifier_summary": ver["summary"],
        "cot_reasoning": cot_text,
        "teacher_feedback": note,
        "alternative_method_accepted": False,
    }


def _grade_cot_after_score_ablation(problem: Dict[str, Any], student_solution: str) -> Dict[str, Any]:
    """
    Ablation Study (Wei et al., 2022 Section 3.3, Figure 5):
    'Chain of thought after answer' — produces score first (behaving like Direct),
    then rationalizes post-hoc.
    """
    direct = _grade_direct_baseline(problem, student_solution)
    direct["cot_reasoning"] = (
        f"[Ablation: Reasoning After Score — Wei et al., Mục 3.3]\n"
        f"Điểm dự đoán trước: {direct['score']}/{direct['max_score']}.\n"
        f"Giải thích hậu kiểm (post-hoc): {direct['teacher_feedback']}"
    )
    return direct


def _parse_json_from_llm(raw_text: str) -> Optional[Dict[str, Any]]:
    """Robustly extract a JSON object from LLM text output."""
    if not raw_text:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    candidate = m.group(1) if m else raw_text
    # Find outermost braces
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(candidate[start : end + 1])
    except json.JSONDecodeError:
        return None


def _grade_with_external_llm(
    client: LLMClient,
    problem: Dict[str, Any],
    student_solution: str,
    strategy: str,
) -> Dict[str, Any]:
    """
    Execute grading via external LLM (Ollama / Gemini / OpenAI-compatible)
    for Direct, Vanilla CoT, or Verified-CoT (injecting Symbolic Verifier facts).
    Falls back cleanly if JSON parse fails.
    """
    max_score = float(problem.get("max_score", 2.0))
    rubric = problem.get("rubric") or suggest_rubric(
        problem.get("problem_text", ""),
        problem.get("reference_solution", ""),
        max_score=max_score,
    )
    verification = verify_solution_steps(student_solution)
    sym_result = _classify_and_score_verified_cot(problem, student_solution, use_verifier=(strategy == "verified_cot"))

    system_prompt = (
        "Bạn là giáo viên Toán THCS/Tiểu học chuyên nghiệp và nhà nghiên cứu AI chấm bài tự luận. "
        "Luôn trả về đúng định dạng JSON hợp lệ, không thêm text thừa ngoài JSON."
    )

    rubric_text = "\n".join(
        f"- [{r['id']}] ({r['points']}đ): {r['title']}" for r in rubric
    )
    valid_codes = list(ERROR_TAXONOMY.keys())

    if strategy == "direct":
        user_prompt = (
            f"Đề bài: {problem['problem_text']}\n"
            f"Đáp số chuẩn: {problem.get('expected_answer')}\n"
            f"Thang điểm tối đa: {max_score}\n"
            f"Bài làm học sinh:\n{student_solution}\n\n"
            f"Hãy cho điểm ngay (không cần giải thích dài). Trả về JSON:\n"
            f'{{"score": <số từ 0 đến {max_score}>, "error_type": <1 trong {valid_codes}>, "teacher_feedback": "<1 câu ngắn>"}}'
        )
    elif strategy == "vanilla_cot":
        user_prompt = (
            f"Đề bài: {problem['problem_text']}\n"
            f"Lời giải tham khảo:\n{problem.get('reference_solution', '')}\n"
            f"Thang điểm tối đa: {max_score}\n"
            f"Bài làm học sinh:\n{student_solution}\n\n"
            f"Hãy suy luận từng bước (Chain-of-Thought) để kiểm tra bài làm của học sinh rồi mới kết luận điểm.\n"
            f"Trả về JSON:\n"
            f'{{"cot_reasoning": "<suy luận từng bước>", "score": <số từ 0 đến {max_score}>, '
            f'"error_type": <1 trong {valid_codes}>, "teacher_feedback": "<nhận xét cho học sinh>"}}'
        )
    else:
        # Verified-CoT: inject Python AST/Symbolic verification report directly into prompt!
        verifier_lines = []
        for st in verification["steps"]:
            eq_summary = "; ".join(eq["message"] for eq in st["equations"]) if st["equations"] else "Không có biểu thức"
            verifier_lines.append(
                f"  Bước {st['step_index']} [{st['status']}]: \"{st['raw_text']}\" -> Kiểm chứng Python: {eq_summary}"
            )
        verifier_block = "\n".join(verifier_lines)
        user_prompt = (
            f"Đề bài: {problem['problem_text']}\n"
            f"Đáp số chuẩn: {problem.get('expected_answer')}\n"
            f"Biểu điểm thành phần (tổng {max_score}đ):\n{rubric_text}\n\n"
            f"Bài làm học sinh:\n{student_solution}\n\n"
            f"BÁO CÁO KIỂM CHỨNG TOÁN HỌC TỰ ĐỘNG (Python AST/Symbolic Verifier - tin cậy 100%):\n"
            f"{verifier_block}\n"
            f"Đáp số trích xuất từ học sinh: {verification['final_answer']}\n\n"
            f"Yêu cầu:\n"
            f"1. Dựa vào báo cáo kiểm chứng Python ở trên, KHÔNG bỏ sót lỗi tính toán hay lỗi biến đổi đại số.\n"
            f"2. Chấp nhận cách giải khác hợp lệ nếu các bước đúng logic và ra đúng đáp số.\n"
            f"3. Nếu đáp số đúng nhưng thiếu lập luận/suy luận sai -> phân loại CORRECT_BY_CHANCE và trừ điểm.\n"
            f"4. Chấm điểm thành phần theo từng mục biểu điểm (làm tròn 0.25).\n"
            f"Trả về JSON:\n"
            f'{{"cot_reasoning": "<phân tích từng bước có dẫn chứng kiểm chứng>", "score": <số từ 0 đến {max_score}>, '
            f'"error_type": <1 trong {valid_codes}>, "teacher_feedback": "<nhận xét chi tiết, khích lệ cho giáo viên duyệt>"}}'
        )

    raw = client.chat(system_prompt=system_prompt, user_prompt=user_prompt)
    parsed = _parse_json_from_llm(raw)
    if not parsed:
        # Safe fallback to symbolic result while attaching raw output for inspection
        sym_result["llm_raw_fallback"] = raw[:500]
        return sym_result

    score = _round_quarter(float(parsed.get("score", sym_result["score"])), max_score)
    err_type = str(parsed.get("error_type", sym_result["error_type"])).upper()
    if err_type not in ERROR_TAXONOMY:
        err_type = sym_result["error_type"]

    result = dict(sym_result)
    result["score"] = score
    result["error_type"] = err_type
    result["error_meta"] = ERROR_TAXONOMY[err_type]
    if parsed.get("cot_reasoning"):
        result["cot_reasoning"] = str(parsed["cot_reasoning"])
    if parsed.get("teacher_feedback"):
        result["teacher_feedback"] = str(parsed["teacher_feedback"])
    return result


class MathGrader:
    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm_client = llm_client or LLMClient()

    def grade(
        self,
        problem: Dict[str, Any],
        student_solution: str,
        strategy: str = "verified_cot",
        use_external_if_configured: bool = True,
    ) -> Dict[str, Any]:
        """Grade a student submission using the chosen strategy."""
        t0 = time.perf_counter()
        strategy = strategy.lower().strip()

        engine_used = "builtin-symbolic"
        external_error = None

        if use_external_if_configured and self.llm_client.is_external() and strategy in ("direct", "vanilla_cot", "verified_cot"):
            try:
                res = _grade_with_external_llm(self.llm_client, problem, student_solution, strategy)
                engine_used = f"{self.llm_client.config.provider}:{self.llm_client.config.model}"
            except Exception as exc:
                external_error = str(exc)
                res = self._grade_builtin(problem, student_solution, strategy)
                engine_used = "builtin-symbolic (fallback)"
        else:
            res = self._grade_builtin(problem, student_solution, strategy)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        res["strategy"] = strategy
        res["engine"] = engine_used
        res["latency_ms"] = latency_ms
        res["ocr_guard"] = analyze_ocr_risk(student_solution, problem.get("problem_text", ""))
        if external_error:
            res["external_warning"] = f"Lỗi gọi LLM ngoài ({external_error}) → đã tự động chuyển về Built-in Verified Symbolic Engine."
        return res

    def _grade_builtin(self, problem: Dict[str, Any], student_solution: str, strategy: str) -> Dict[str, Any]:
        if strategy == "direct":
            return _grade_direct_baseline(problem, student_solution)
        if strategy == "vanilla_cot":
            return _grade_vanilla_cot_baseline(problem, student_solution)
        if strategy == "ablation_no_verifier":
            return _classify_and_score_verified_cot(problem, student_solution, use_verifier=False)
        if strategy == "ablation_cot_after_score":
            return _grade_cot_after_score_ablation(problem, student_solution)
        return _classify_and_score_verified_cot(problem, student_solution, use_verifier=True)

    def compare_strategies(self, problem: Dict[str, Any], student_solution: str) -> Dict[str, Any]:
        """Run Direct vs Vanilla CoT vs Verified-CoT side-by-side on the same submission."""
        return {
            "direct": self.grade(problem, student_solution, strategy="direct"),
            "vanilla_cot": self.grade(problem, student_solution, strategy="vanilla_cot"),
            "verified_cot": self.grade(problem, student_solution, strategy="verified_cot"),
        }
