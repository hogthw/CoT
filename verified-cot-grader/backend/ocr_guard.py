"""
OCR Handwriting Anomaly & Morphological Confusion Guard.

Solves the real-world challenge of messy student handwriting in automated math grading:
  1. Detects explicit VLM low-confidence markers ([KHÔNG RÕ], ???, [?]).
  2. Performs morphological single-character confusion search on failed equations
     (e.g., 1<->7, 3<->8, 5<->6, 0<->8, 0<->6, 2<->7, 4<->9, +<->x).
     If changing a single visually-confusable digit/operator makes an invalid equation
     EXACTLY valid (especially matching a number from the problem or previous step),
     flags a high-probability OCR Misread so the teacher checks the original photo
     instead of unfairly penalizing the student!
  3. Computes an OCR reliability score and triggers Human-in-the-Loop Triage
     (blocking fully-automated grading when text is too illegible).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set

from .math_verifier import (
    extract_numbers,
    format_number,
    normalize_math_expr,
    safe_eval,
    verify_solution_steps,
)

# Visually confusable handwritten digit / operator pairs
MORPHOLOGICAL_CONFUSIONS: Dict[str, List[str]] = {
    "1": ["7", "4"],
    "7": ["1", "2"],
    "3": ["8", "5"],
    "8": ["3", "0", "6"],
    "5": ["6", "3"],
    "6": ["5", "0", "8"],
    "0": ["6", "8", "9"],
    "2": ["7", "3"],
    "4": ["9", "1"],
    "9": ["4", "0"],
    "+": ["*", "x"],
    "x": ["+"],
    "*": ["+"],
    "-": [":"],
}

ILLEGIBLE_PATTERN = re.compile(r"(\[KHÔNG RÕ[^\]]*\]|\[\?\]|\?{2,}|\[mờ\])", flags=re.IGNORECASE)


def _try_single_char_ocr_repairs(lhs: str, rhs: str, context_nums: Set[float]) -> List[Dict[str, Any]]:
    """
    Search single-character morphological edits on LHS or RHS that turn an invalid
    arithmetic equation into an EXACTLY valid equation.
    """
    repairs: List[Dict[str, Any]] = []
    seen = set()

    for side_name, expr_a, expr_b in (("LHS", lhs, rhs), ("RHS", rhs, lhs)):
        target_val = safe_eval(expr_b)
        if target_val is None:
            continue
        for idx, ch in enumerate(expr_a):
            alts = MORPHOLOGICAL_CONFUSIONS.get(ch)
            if not alts:
                continue
            for alt in alts:
                cand = expr_a[:idx] + alt + expr_a[idx + 1 :]
                cand_val = safe_eval(cand)
                if cand_val is None:
                    continue
                if abs(cand_val - target_val) <= 1e-4 * max(1.0, abs(target_val)):
                    new_lhs = cand if side_name == "LHS" else lhs
                    new_rhs = rhs if side_name == "LHS" else cand
                    sig = f"{new_lhs}={new_rhs}"
                    if sig in seen:
                        continue
                    seen.add(sig)
                    cand_nums = set(extract_numbers(cand))
                    context_boost = bool(cand_nums & context_nums)
                    repairs.append(
                        {
                            "side": side_name,
                            "original_char": ch,
                            "suggested_char": alt,
                            "original_eq": f"{lhs} = {rhs}",
                            "repaired_eq": f"{new_lhs} = {new_rhs}",
                            "context_supported": context_boost,
                            "confidence": 0.92 if context_boost else 0.72,
                        }
                    )
    repairs.sort(key=lambda r: r["confidence"], reverse=True)
    return repairs[:2]


def analyze_ocr_risk(solution_text: str, problem_text: str = "") -> Dict[str, Any]:
    """
    Analyze a student solution text (especially OCR output) for signs of handwriting misreads.
    Returns structured OCR Guard report with flags, suspected repairs, and triage recommendation.
    """
    illegible_hits = ILLEGIBLE_PATTERN.findall(solution_text)
    tokens = re.findall(r"\S+", solution_text)
    illegible_ratio = round(len(illegible_hits) / max(1, len(tokens)), 3)

    ver = verify_solution_steps(solution_text)
    problem_nums = set(extract_numbers(problem_text))
    seen_prev_nums: Set[float] = set(problem_nums)

    suspected_misreads: List[Dict[str, Any]] = []
    for st in ver["steps"]:
        for eq in st["equations"]:
            if eq["kind"] == "arithmetic" and eq["is_valid"] is False:
                repairs = _try_single_char_ocr_repairs(eq["lhs"], eq["rhs"], seen_prev_nums)
                if repairs:
                    top = repairs[0]
                    suspected_misreads.append(
                        {
                            "step_index": st["step_index"],
                            "raw_text": st["raw_text"],
                            "original_eq": top["original_eq"],
                            "repaired_eq": top["repaired_eq"],
                            "original_char": top["original_char"],
                            "suggested_char": top["suggested_char"],
                            "context_supported": top["context_supported"],
                            "confidence": top["confidence"],
                            "message": (
                                f"Bước {st['step_index']}: '{top['original_eq']}' sai số học nhưng nếu đổi 1 ký tự dễ nhầm "
                                f"('{top['original_char']}' → '{top['suggested_char']}') thành '{top['repaired_eq']}' thì ĐÚNG 100%"
                                + (" (khớp số liệu từ đề/bước trước)." if top["context_supported"] else ".")
                            ),
                        }
                    )
            if eq.get("expected_value") is not None:
                seen_prev_nums.add(eq["expected_value"])
            if eq.get("claimed_value") is not None:
                seen_prev_nums.add(eq["claimed_value"])

    # Determine triage status
    block_auto_grade = illegible_ratio >= 0.20 or len(illegible_hits) >= 3
    high_conf_misreads = [m for m in suspected_misreads if m["context_supported"]]

    if block_auto_grade:
        risk_level = "high"
        triage = "REJECT_TO_TEACHER"
        summary = (
            f"Phát hiện {len(illegible_hits)} vùng chữ quá mờ/không đọc được (tỉ lệ {int(illegible_ratio * 100)}%). "
            f"Khuyến nghị KHÔNG chấm tự động — chuyển giáo viên chấm trực tiếp trên ảnh gốc."
        )
    elif high_conf_misreads or illegible_hits:
        risk_level = "medium"
        triage = "REVIEW_OCR_BEFORE_APPROVE"
        summary = (
            f"Phát hiện {len(high_conf_misreads)} phép tính nghi ngờ đọc nhầm chữ viết tay"
            + (f" và {len(illegible_hits)} vùng mờ." if illegible_hits else ".")
            + " Giáo viên nên đối chiếu ảnh gốc trước khi duyệt điểm."
        )
    elif suspected_misreads:
        risk_level = "low"
        triage = "OPTIONAL_CHECK"
        summary = (
            f"Có {len(suspected_misreads)} lỗi tính toán 1 chữ số (có thể học sinh tính nhầm hoặc OCR đọc lệch nhẹ)."
        )
    else:
        risk_level = "none"
        triage = "SAFE_AUTO_GRADE"
        summary = "Văn bản rõ ràng, không phát hiện dấu hiệu đọc nhầm chữ viết tay."

    return {
        "risk_level": risk_level,
        "triage": triage,
        "block_auto_grade": block_auto_grade,
        "illegible_count": len(illegible_hits),
        "illegible_ratio": illegible_ratio,
        "suspected_misreads": suspected_misreads,
        "summary": summary,
    }
