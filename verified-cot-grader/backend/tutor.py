"""
Interactive Socratic Math Tutor Engine powered by Verified-CoT & Safe AST Verifier.

Unlike answer-leaking chatbots, this tutor keeps the verified rubric checkpoints hidden
at the backend and guides the student step-by-step:
  - Verifies every equation the student writes using Python AST
  - Praises valid progress and unlocks the next reasoning milestone
  - Gives targeted Socratic hints (without spoiling the final answer) when stuck or wrong
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .grader import _nums_close, suggest_rubric
from .math_verifier import format_number, verify_solution_steps


def evaluate_tutor_turn(
    problem: Dict[str, Any],
    student_message: str,
    completed_step_ids: Optional[List[str]] = None,
    hint_level: int = 0,
) -> Dict[str, Any]:
    """
    Evaluate a student's step submission in Socratic tutoring mode.
    Returns:
      - status: "step_passed" | "completed" | "calc_error_hint" | "guidance_hint"
      - reply: Vietnamese pedagogical message (never leaks final answer early)
      - completed_step_ids: updated list of unlocked rubric IDs
      - progress_pct: 0..100
      - verification: AST math verification of the student's message
    """
    completed = list(completed_step_ids or [])
    rubric = problem.get("rubric") or suggest_rubric(
        problem.get("problem_text", ""),
        problem.get("reference_solution", ""),
        float(problem.get("max_score", 2.0)),
    )
    total_steps = max(1, len(rubric))

    # Find the next uncompleted rubric step
    remaining = [r for r in rubric if r["id"] not in completed]
    if not remaining:
        return {
            "status": "completed",
            "reply": "Em đã hoàn thành xuất sắc tất cả các bước của bài toán này rồi! Em có thể chọn bài toán mới để tiếp tục luyện tập nhé.",
            "completed_step_ids": completed,
            "next_step": None,
            "progress_pct": 100,
            "verification": verify_solution_steps(student_message),
        }

    target = remaining[0]
    ver = verify_solution_steps(student_message)
    steps = ver["steps"]

    # Check if student requested a hint explicitly
    low_msg = student_message.strip().lower()
    asked_hint = any(k in low_msg for k in ("gợi ý", "khó quá", "không biết", "chỉ em", "help", "hint"))

    # Check if student made a calculator/algebra error on the current step!
    has_math_err = ver["summary"]["has_any_math_error"]
    if has_math_err:
        bad_eqs = [
            eq for st in steps for eq in st["equations"] if eq.get("is_valid") is False
        ]
        if bad_eqs:
            eq0 = bad_eqs[0]
            if eq0["kind"] == "arithmetic":
                reply = (
                    f"👏 Hướng lập phép tính của em rất đáng khen, nhưng khoan đã! "
                    f"Em hãy kiểm tra lại thật kỹ phép tính **{eq0['lhs']}** nhé — "
                    f"kết quả có thực sự bằng **{eq0['rhs']}** không? Thử tính lại nào!"
                )
            else:
                reply = (
                    f"🔍 Bước biến đổi **{eq0['raw']}** có dấu hiệu nhầm dấu hoặc sai phép biến đổi tương đương. "
                    f"Nhớ quy tắc: khi chuyển hạng tử từ vế này sang vế kia ta phải **đổi dấu** nhé! Em thử làm lại bước này xem."
                )
            return {
                "status": "calc_error_hint",
                "reply": reply,
                "completed_step_ids": completed,
                "next_step": {"id": target["id"], "index": len(completed) + 1, "total": total_steps},
                "progress_pct": round(100 * len(completed) / total_steps),
                "verification": ver,
            }

    # Check if student's message satisfies one or more remaining rubric checkpoints!
    newly_passed: List[str] = []
    for item in remaining:
        expected_vals = [float(v) for v in item.get("expected_values", [])]
        matched = False
        for st in steps:
            if st["has_math_error"]:
                continue
            vals = []
            for eq in st["equations"]:
                if eq.get("expected_value") is not None:
                    vals.append(eq["expected_value"])
                if eq.get("roots"):
                    vals.extend(eq["roots"])
                if eq.get("claimed_value") is not None:
                    vals.append(eq["claimed_value"])
            if not vals:
                vals = st["numbers_found"]
            if expected_vals and any(_nums_close(ev, v) for ev in expected_vals for v in vals):
                # For final step of multi-step algebra, require an equation or explicit answer
                if item == remaining[-1] and len(remaining) > 1 and not st["equations"]:
                    continue
                matched = True
                break
        if matched:
            newly_passed.append(item["id"])
            completed.append(item["id"])
        else:
            break  # Enforce sequential mastery

    if newly_passed:
        still_left = [r for r in rubric if r["id"] not in completed]
        progress = round(100 * len(completed) / total_steps)
        if not still_left:
            ans = problem.get("expected_answer")
            reply = (
                f"🎉 Tuyệt vời! Em đã giải hoàn chỉnh và kiểm chứng đúng toàn bộ {total_steps}/{total_steps} bước "
                f"để tìm ra đáp số chính xác **{format_number(ans)}**! Rất xuất sắc!"
            )
            return {
                "status": "completed",
                "reply": reply,
                "completed_step_ids": completed,
                "next_step": None,
                "progress_pct": 100,
                "verification": ver,
            }
        nxt = still_left[0]
        # Strip explicit equation/number from rubric title so we don't spoil the next step's answer!
        clean_goal = nxt["title"].split("(")[0].strip()
        reply = (
            f"✅ Chính xác rồi! Hệ thống kiểm chứng toán học xác nhận bước vừa rồi của em hoàn toàn đúng "
            f"(đã hoàn thành {len(completed)}/{total_steps} bước).\n"
            f"👉 **Bước tiếp theo ({nxt['id']}):** Em hãy thử **{clean_goal.lower()}** nhé. Em sẽ dùng phép tính nào?"
        )
        return {
            "status": "step_passed",
            "reply": reply,
            "completed_step_ids": completed,
            "next_step": {"id": nxt["id"], "index": len(completed) + 1, "total": total_steps},
            "progress_pct": progress,
            "verification": ver,
        }

    # Not yet matched -> Progressive Socratic Hints (never spoil exact answer)
    clean_goal = target["title"].split("(")[0].strip()
    kws = ", ".join(target.get("keywords", [])[:3])
    if asked_hint or hint_level >= 1:
        if hint_level <= 1:
            reply = (
                f"💡 **Gợi ý (Mức 1) cho Bước {len(completed) + 1}/{total_steps}:** "
                f"Để giải quyết bước này, em cần tập trung vào việc **{clean_goal.lower()}**. "
                f"Hãy đọc lại các số liệu liên quan đến ({kws or 'đề bài'}) và viết phép tính cụ thể nhé!"
            )
        else:
            # Extract just the LHS structure from rubric title if inside parentheses, without RHS answer!
            paren_hint = ""
            if "(" in target["title"] and "=" in target["title"]:
                inside = target["title"].split("(", 1)[1].split("=", 1)[0].strip()
                paren_hint = f" Em thử tính biểu thức dạng: **{inside} = ?**"
            reply = (
                f"🧭 **Gợi ý chi tiết (Mức 2) cho Bước {len(completed) + 1}/{total_steps}:** "
                f"Mục tiêu bước này là **{clean_goal.lower()}**.{paren_hint}"
            )
    else:
        reply = (
            f"🤔 Mình chưa thấy phép tính khớp với Bước {len(completed) + 1}/{total_steps}. "
            f"Em hãy thử viết rõ cả phép tính có dấu `=` (ví dụ: `... = ...`) để **{clean_goal.lower()}** nhé! "
            f"Nếu bí, em có thể bấm nút **💡 Xin gợi ý**."
        )

    return {
        "status": "guidance_hint",
        "reply": reply,
        "completed_step_ids": completed,
        "next_step": {"id": target["id"], "index": len(completed) + 1, "total": total_steps},
        "progress_pct": round(100 * len(completed) / total_steps),
        "verification": ver,
    }
