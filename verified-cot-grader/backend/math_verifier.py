"""
Safe Symbolic & Arithmetic Math Verifier for Vietnamese Grade 4-9 Math Solutions.

Directly addresses limitations in Wei et al. (2022) Appendix B & D.2:
- Detects Calculator Errors (e.g., 3 * 25 * 8 = 300 instead of 600)
- Detects Algebraic Transformation Errors (e.g., 2x + 6 = 20 => 2x = 26)
- Supports Error Carried Forward (ECF) detection across consecutive steps
- Evaluates expressions safely via Python AST (never uses raw eval())
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set, Tuple


ALLOWED_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}

ALLOWED_UNARYOPS = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
}

ALLOWED_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
}


@dataclass
class EquationCheck:
    raw: str
    lhs: str
    rhs: str
    kind: str  # "arithmetic" | "algebraic" | "assignment" | "unparseable"
    is_valid: Optional[bool]
    expected_value: Optional[float] = None
    claimed_value: Optional[float] = None
    roots: Optional[List[float]] = None
    variable: Optional[str] = None
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StepVerification:
    step_index: int
    raw_text: str
    equations: List[EquationCheck] = field(default_factory=list)
    numbers_found: List[float] = field(default_factory=list)
    has_math_error: bool = False
    is_error_carried_forward: bool = False
    error_detail: str = ""
    status: str = "no_math"  # "valid" | "calculator_error" | "algebra_error" | "ecf" | "no_math"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_index": self.step_index,
            "raw_text": self.raw_text,
            "equations": [eq.to_dict() for eq in self.equations],
            "numbers_found": self.numbers_found,
            "has_math_error": self.has_math_error,
            "is_error_carried_forward": self.is_error_carried_forward,
            "error_detail": self.error_detail,
            "status": self.status,
        }


def format_number(val: Optional[float]) -> str:
    if val is None:
        return "?"
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.4f}".rstrip("0").rstrip(".")


def normalize_math_expr(expr: str) -> str:
    """Normalize Vietnamese/Unicode math expression into standard Python syntax."""
    s = expr.strip()
    # Strip trailing units in parentheses or Vietnamese words after a number
    s = re.sub(r"\([^)]*[a-zA-ZÀ-ỹ][^)]*\)", "", s)
    # Remove common currency/unit suffixes attached to numbers
    s = re.sub(
        r"\b(đồng|vnd|đ|km/h|m/s|km|cm|mm|dm|m|kg|g|lít|l|giờ|phút|giây|tuổi|quả|viên|cái|chiếc|học sinh|hs|người|cây|quyển|bạn|ngày|tuần|tháng|năm|tấn|tạ|yến|m2|cm2|dm2|usd|\$)\b",
        "",
        s,
        flags=re.IGNORECASE,
    )
    # Replace unicode operators
    s = s.replace("×", "*").replace("·", "*").replace("⋅", "*")
    s = s.replace("÷", "/")
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace("²", "**2").replace("³", "**3").replace("^", "**")
    # Replace 'x' used as multiplication between digits/closing-paren and digits/opening-paren
    # Be careful NOT to replace algebraic variable x (e.g., 2x + 3)
    s = re.sub(r"(?<=\d|\))\s*[xX]\s*(?=\d|\()", "*", s)
    # Replace ':' used as division between numbers/parens/variables
    s = re.sub(r"(?<=[\d\)\w])\s*:\s*(?=[\d\(\w])", "/", s)
    # Handle Vietnamese thousand separators like 50.000 or 1.200.000
    s = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", lambda m: m.group(1).replace(".", ""), s)
    # Handle comma decimal separator like 1,5 or 0,25 (not thousand sep like 1,000)
    s = re.sub(r"(?<=\d),(?=\d{1,2}(?!\d))", ".", s)
    # Handle comma thousand separator like 50,000
    s = re.sub(r"\b(\d{1,3}(?:,\d{3})+)\b", lambda m: m.group(1).replace(",", ""), s)
    # Handle percentage: 25% -> (25/100)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", s)
    # Remove spaces around decimal point if accidental
    s = re.sub(r"\s+", " ", s).strip()
    # Implicit multiplication: 2x -> 2*x, 2(x+1) -> 2*(x+1), (x+1)(x-1) -> (x+1)*(x-1), x(x+1) -> x*(x+1)
    s = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", s)
    s = re.sub(r"(\))\s*(\d|[a-zA-Z\(])", r"\1*\2", s)
    # Remove stray trailing punctuation
    s = s.strip(" .,;!?")
    return s


def _eval_ast_node(node: ast.AST, variables: Optional[Dict[str, float]] = None) -> float:
    variables = variables or {}
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"Unsupported constant: {node.value}")
    if isinstance(node, ast.Num):  # Python <= 3.9 compatibility
        return float(node.n)
    if isinstance(node, ast.Name):
        if node.id in variables:
            return float(variables[node.id])
        raise ValueError(f"Unknown variable: {node.id}")
    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in ALLOWED_BINOPS:
            raise ValueError(f"Unsupported operator: {op_type}")
        left = _eval_ast_node(node.left, variables)
        right = _eval_ast_node(node.right, variables)
        if op_type is ast.Pow and abs(right) > 20:
            raise ValueError("Exponent too large")
        return float(ALLOWED_BINOPS[op_type](left, right))
    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in ALLOWED_UNARYOPS:
            raise ValueError(f"Unsupported unary op: {op_type}")
        return float(ALLOWED_UNARYOPS[op_type](_eval_ast_node(node.operand, variables)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fname = node.func.id
        if fname in ALLOWED_FUNCS:
            args = [_eval_ast_node(arg, variables) for arg in node.args]
            return float(ALLOWED_FUNCS[fname](*args))
        raise ValueError(f"Unsupported function: {fname}")
    raise ValueError(f"Unsupported AST node: {type(node)}")


def get_expression_variables(expr: str) -> Set[str]:
    """Return single-letter variable names present in an expression."""
    norm = normalize_math_expr(expr)
    if not norm:
        return set()
    try:
        tree = ast.parse(norm, mode="eval")
    except SyntaxError:
        return set()
    names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in ALLOWED_FUNCS:
            names.add(node.id)
    return names


def safe_eval(expr: str, variables: Optional[Dict[str, float]] = None) -> Optional[float]:
    """Safely evaluate a math expression using Python AST."""
    norm = normalize_math_expr(expr)
    if not norm:
        return None
    try:
        tree = ast.parse(norm, mode="eval")
        val = _eval_ast_node(tree, variables)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    except Exception:
        return None


def solve_single_var_equation(lhs: str, rhs: str, var: str) -> Optional[List[float]]:
    """
    Solve a linear or quadratic polynomial equation lhs(var) = rhs(var)
    via exact evaluation at probe points x = 0, 1, -1, 2.
    """
    def f(v: float) -> Optional[float]:
        lv = safe_eval(lhs, {var: v})
        rv = safe_eval(rhs, {var: v})
        if lv is None or rv is None:
            return None
        return lv - rv

    f0 = f(0.0)
    f1 = f(1.0)
    fm1 = f(-1.0)
    f2 = f(2.0)
    if any(v is None for v in (f0, f1, fm1, f2)):
        return None

    # Fit quadratic a*x^2 + b*x + c = 0
    c = f0
    a = (f1 + fm1 - 2.0 * c) / 2.0
    b = (f1 - fm1) / 2.0

    # Verify the polynomial matches at x = 2 (ensures degree <= 2)
    pred2 = a * 4.0 + b * 2.0 + c
    if abs(pred2 - f2) > 1e-5:
        # Try rational equation check (e.g. 1/x = 2) by avoiding x=0? Already failed at f0 if /0.
        return None

    if abs(a) < 1e-9:
        if abs(b) < 1e-9:
            return []  # Identity or contradiction
        return [-c / b]

    disc = b * b - 4.0 * a * c
    if disc < -1e-9:
        return []
    if abs(disc) <= 1e-9:
        return [-b / (2.0 * a)]
    sqrt_d = math.sqrt(disc)
    r1 = (-b - sqrt_d) / (2.0 * a)
    r2 = (-b + sqrt_d) / (2.0 * a)
    return sorted([r1, r2])


def extract_equations_from_line(line: str) -> List[str]:
    """
    Extract candidate mathematical equalities from a Vietnamese text line.
    Example:
      "Số bi của An là: 12 + 8 = 20 (viên)" -> ["12 + 8 = 20"]
      "2x + 6 = 20 => 2x = 14 => x = 7" -> ["2x + 6 = 20", "2x = 14", "x = 7"]
      "Ta có 3 x 25 x 8 = 300." -> ["3 x 25 x 8 = 300"]
    """
    # Strip parenthesized Vietnamese units first (e.g., "(đồng)", "(cái gai)", "(km/giờ)")
    # while keeping math parentheses like "(20 + 40)"
    cleaned = re.sub(r"\([^)]*[a-zA-ZÀ-ỹ]{2,}[^)]*\)", "", line.strip())
    if "=" not in cleaned:
        return []

    # Split chained implications like =>, <=>, ->, nên, suy ra, ;
    chunks = re.split(r"<=>|=>|->|⇔|⇒|;|,\s*(?=suy ra|nên|ta có|do đó)", cleaned, flags=re.IGNORECASE)
    results: List[str] = []

    # Pattern for a math token sequence around '='
    math_chars = r"[0-9a-zA-Z\+\-\*\/\:\(\)\[\]\.\,\%\^×÷·⋅−–²³\s]"
    for chunk in chunks:
        if "=" not in chunk:
            continue
        # Remove leading Vietnamese prose ending with ':' (e.g., "Tổng tiền là: 5 x 3 = 15" or "Chia hai vế cho 2: x = 7")
        # Note: math division is written "140 : 2" (space before ':'), whereas prose colon has NO space before ':'
        # and has Vietnamese letters earlier in the prefix!
        colon_match = re.search(r"^(?=.*[a-zA-ZÀ-ỹ]{2,})[^=]+(?<!\s):\s+", chunk)
        candidate_area = chunk[colon_match.end():] if colon_match else chunk

        # Also strip leading Vietnamese words before the first digit, '(' or single variable like 'x'
        m = re.search(
            r"((?:\d|\(|\b[xyabtn]\b)" + math_chars + r"*?=" + math_chars + r"+)",
            candidate_area,
        )
        if not m:
            continue
        raw_eq = m.group(1).strip()
        # Trim trailing non-math Vietnamese words (e.g., "20 viên bi", "15 nghìn đồng")
        parts = [p.strip() for p in raw_eq.split("=")]
        cleaned_parts = []
        for p in parts:
            # Cut off at first multi-letter Vietnamese word (except sqrt/abs)
            tokens = re.split(r"\s+", p)
            kept = []
            for tok in tokens:
                # Allow single-letter variable x, y, a, b, t or multiplication 'x' or math symbols/numbers
                if re.fullmatch(r"[0-9\+\-\*\/\:\(\)\.\,\%\^×÷·⋅−–²³]+", tok):
                    kept.append(tok)
                elif re.fullmatch(r"[0-9]*[xXyYaAbBtTnN][0-9\+\-\*\/\:\(\)\.\^²³]*", tok):
                    kept.append(tok)
                elif tok.lower() in ("sqrt", "abs"):
                    kept.append(tok)
                else:
                    # If token starts with digits followed by unit e.g. "20km" or "50%", keep numeric prefix
                    m_pref = re.match(r"^([0-9\.\,]+%?)", tok)
                    if m_pref and len(kept) == 0:
                        kept.append(m_pref.group(1))
                    break
            part_str = " ".join(kept).strip(" .,;:")
            if part_str:
                cleaned_parts.append(part_str)

        if len(cleaned_parts) >= 2:
            # Handle chained equalities like A = B = C -> verify (A=B) and (B=C)
            for i in range(len(cleaned_parts) - 1):
                results.append(f"{cleaned_parts[i]} = {cleaned_parts[i + 1]}")
    return results


def verify_equation(eq_str: str) -> EquationCheck:
    """Verify a single equality string LHS = RHS."""
    if "=" not in eq_str:
        return EquationCheck(raw=eq_str, lhs=eq_str, rhs="", kind="unparseable", is_valid=None)
    lhs, rhs = [p.strip() for p in eq_str.split("=", 1)]
    lhs_vars = get_expression_variables(lhs)
    rhs_vars = get_expression_variables(rhs)
    all_vars = lhs_vars | rhs_vars

    # Case 1: Pure arithmetic (no variables)
    if not all_vars:
        lv = safe_eval(lhs)
        rv = safe_eval(rhs)
        if lv is None or rv is None:
            return EquationCheck(
                raw=eq_str,
                lhs=lhs,
                rhs=rhs,
                kind="unparseable",
                is_valid=None,
                message="Không phân tích được biểu thức số học.",
            )
        is_ok = abs(lv - rv) <= 1e-4 * max(1.0, abs(lv), abs(rv))
        if is_ok:
            msg = f"Chính xác: {normalize_math_expr(lhs)} = {format_number(lv)}"
        else:
            msg = f"Sai tính toán: {normalize_math_expr(lhs)} = {format_number(lv)}, nhưng học sinh viết {format_number(rv)}"
        return EquationCheck(
            raw=eq_str,
            lhs=lhs,
            rhs=rhs,
            kind="arithmetic",
            is_valid=is_ok,
            expected_value=lv,
            claimed_value=rv,
            message=msg,
        )

    # Case 2: Single-variable algebraic equation (e.g., 2x + 6 = 20 or x = 7)
    if len(all_vars) == 1:
        var = next(iter(all_vars))
        roots = solve_single_var_equation(lhs, rhs, var)
        is_assignment = normalize_math_expr(lhs) == var and safe_eval(rhs) is not None
        kind = "assignment" if is_assignment else "algebraic"
        claimed = safe_eval(rhs) if is_assignment else None
        if roots is not None:
            root_str = ", ".join(f"{var} = {format_number(r)}" for r in roots) if roots else "vô nghiệm / đồng nhất thức"
            return EquationCheck(
                raw=eq_str,
                lhs=lhs,
                rhs=rhs,
                kind=kind,
                is_valid=True,  # Valid equation by itself; step-to-step equivalence checked across steps
                claimed_value=claimed,
                roots=roots,
                variable=var,
                message=f"Phương trình hợp lệ ({root_str})",
            )

    return EquationCheck(
        raw=eq_str,
        lhs=lhs,
        rhs=rhs,
        kind="unparseable",
        is_valid=None,
        message="Biểu thức nhiều ẩn hoặc chưa hỗ trợ kiểm chứng tự động.",
    )


def split_student_steps(solution_text: str) -> List[str]:
    """Split a student's Vietnamese math solution into logical lines/steps."""
    lines = [ln.strip() for ln in solution_text.strip().splitlines() if ln.strip()]
    if len(lines) > 1:
        return lines
    # If student wrote everything in a single paragraph, split on sentences or '=>'
    text = solution_text.strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỹ0-9])|(?:\s*=>\s*)", text)
    return [p.strip() for p in parts if p.strip()]


def extract_numbers(text: str) -> List[float]:
    """Extract numeric values from a Vietnamese sentence."""
    norm = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", lambda m: m.group(1).replace(".", ""), text)
    norm = re.sub(r"(?<=\d),(?=\d{1,2}(?!\d))", ".", norm)
    norm = re.sub(r"\b(\d{1,3}(?:,\d{3})+)\b", lambda m: m.group(1).replace(",", ""), norm)
    nums = []
    for m in re.finditer(r"-?\d+(?:\.\d+)?", norm):
        try:
            nums.append(float(m.group(0)))
        except ValueError:
            pass
    return nums


def extract_final_answer(solution_text: str, step_verifications: Optional[List[StepVerification]] = None) -> Optional[float]:
    """Extract the student's claimed final numeric answer from the solution."""
    text = solution_text.strip()
    if not text:
        return None

    # Look for explicit Vietnamese final-answer markers from bottom up
    markers = [
        r"(?:đáp số|đáp án|kết quả|vậy[^.\n]*?(?:là|=|:))\s*[:=]?\s*(-?\d[\d\.,]*)",
        r"\b[xyab]\s*=\s*(-?\d[\d\.,]*)",
    ]
    lines = split_student_steps(text)
    for ln in reversed(lines):
        for pat in markers:
            matches = list(re.finditer(pat, ln, flags=re.IGNORECASE))
            if matches:
                raw_num = matches[-1].group(1)
                val = safe_eval(raw_num)
                if val is not None:
                    return val

    # Fallback to last equation's RHS claimed value
    if step_verifications:
        for sv in reversed(step_verifications):
            for eq in reversed(sv.equations):
                if eq.claimed_value is not None:
                    return eq.claimed_value

    # Fallback to last number in the last line
    if lines:
        nums = extract_numbers(lines[-1])
        if nums:
            return nums[-1]
    return None


def verify_solution_steps(solution_text: str) -> Dict[str, Any]:
    """
    Verify all mathematical steps in a student's solution.
    Checks:
      1. Pure arithmetic correctness in each equation.
      2. Algebraic equivalence across consecutive equations with the same variable.
      3. Error Carried Forward (ECF) if a later step accurately computes using a wrong intermediate value.
    """
    steps = split_student_steps(solution_text)
    verifications: List[StepVerification] = []
    wrong_values_seen: Dict[float, float] = {}  # wrong_claimed -> true_expected
    prev_roots_by_var: Dict[str, List[float]] = {}
    total_equations = 0
    valid_equations = 0
    calc_errors = 0
    algebra_errors = 0

    for idx, line in enumerate(steps, start=1):
        eq_strs = extract_equations_from_line(line)
        nums = extract_numbers(line)
        sv = StepVerification(step_index=idx, raw_text=line, numbers_found=nums)

        step_has_calc_err = False
        step_has_alg_err = False
        step_uses_wrong_prev = False
        err_msgs: List[str] = []

        for eq_str in eq_strs:
            chk = verify_equation(eq_str)
            sv.equations.append(chk)

            if chk.kind == "arithmetic" and chk.is_valid is not None:
                total_equations += 1
                if chk.is_valid:
                    valid_equations += 1
                    # Check if this valid arithmetic step actually used an earlier WRONG number (ECF)
                    lhs_nums = extract_numbers(chk.lhs)
                    for wv in list(wrong_values_seen.keys()):
                        if any(abs(n - wv) < 1e-6 for n in lhs_nums):
                            step_uses_wrong_prev = True
                            err_msgs.append(
                                f"Tính đúng trên số liệu sai từ bước trước ({format_number(wv)} thay vì {format_number(wrong_values_seen[wv])}) [Lỗi dây chuyền]."
                            )
                            # Propagate ECF value so subsequent steps using this result are also recognized as ECF
                            if chk.claimed_value is not None:
                                wrong_values_seen[chk.claimed_value] = chk.claimed_value
                            break
                else:
                    step_has_calc_err = True
                    calc_errors += 1
                    err_msgs.append(chk.message)
                    if chk.claimed_value is not None and chk.expected_value is not None:
                        wrong_values_seen[chk.claimed_value] = chk.expected_value

            elif chk.kind in ("algebraic", "assignment") and chk.variable and chk.roots is not None:
                total_equations += 1
                var = chk.variable
                if var in prev_roots_by_var and prev_roots_by_var[var] and chk.roots:
                    prev_r = prev_roots_by_var[var]
                    # Check if roots match
                    same_roots = len(prev_r) == len(chk.roots) and all(
                        abs(a - b) <= 1e-4 * max(1.0, abs(a), abs(b)) for a, b in zip(prev_r, chk.roots)
                    )
                    if not same_roots:
                        chk.is_valid = False
                        step_has_alg_err = True
                        algebra_errors += 1
                        prev_str = ", ".join(format_number(r) for r in prev_r)
                        cur_str = ", ".join(format_number(r) for r in chk.roots)
                        chk.message = (
                            f"Biến đổi đại số sai: nghiệm bước trước là {var}={prev_str}, "
                            f"nhưng bước này cho {var}={cur_str}."
                        )
                        err_msgs.append(chk.message)
                    else:
                        valid_equations += 1
                else:
                    valid_equations += 1
                # Update tracked roots only if valid so we don't lose the original equation's root
                if var not in prev_roots_by_var and chk.roots:
                    prev_roots_by_var[var] = chk.roots

        if step_has_alg_err:
            sv.has_math_error = True
            sv.status = "algebra_error"
        elif step_has_calc_err:
            sv.has_math_error = True
            sv.status = "calculator_error"
        elif step_uses_wrong_prev:
            sv.is_error_carried_forward = True
            sv.status = "ecf"
        elif sv.equations:
            sv.status = "valid"
        else:
            sv.status = "no_math"

        sv.error_detail = " ".join(err_msgs)
        verifications.append(sv)

    final_answer = extract_final_answer(solution_text, verifications)

    return {
        "steps": [sv.to_dict() for sv in verifications],
        "final_answer": final_answer,
        "summary": {
            "total_steps": len(steps),
            "total_equations": total_equations,
            "valid_equations": valid_equations,
            "calculator_errors": calc_errors,
            "algebra_errors": algebra_errors,
            "has_any_math_error": (calc_errors + algebra_errors) > 0,
        },
    }
