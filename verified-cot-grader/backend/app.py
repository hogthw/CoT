"""
Verified-CoT Math Auto-Grader HTTP Server & REST API.
Zero external dependencies — runs on Python 3.9+ standard library.

Start server:
  python3 -m backend.app --host 127.0.0.1 --port 8080
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.database import GraderDatabase
from backend.grader import ERROR_TAXONOMY, MathGrader, suggest_rubric
from backend.llm_client import LLMClient
from backend.ocr_guard import analyze_ocr_risk
from backend.tutor import evaluate_tutor_turn
from eval.bigdata_pipeline import run_eda_pipeline
from eval.experiments_suite import _inject_morphological_ocr_noise, run_all_experiments
from eval.run_benchmark import run_benchmark
import random

STATIC_DIR = ROOT_DIR / "static"


class AppContext:
    def __init__(self, db_path: Optional[Path] = None):
        self.db = GraderDatabase(db_path=db_path)
        self.llm = LLMClient()
        self.grader = MathGrader(llm_client=self.llm)
        # Ensure all seeded submissions have initial Verified-CoT grading ready for instant demo!
        self._pregrade_ungraded_seeds()

    def _pregrade_ungraded_seeds(self) -> None:
        subs = self.db.list_submissions()
        probs = {p["id"]: p for p in self.db.list_problems()}
        for s in subs:
            if s["ai_score"] is None and s["problem_id"] in probs:
                res = self.grader.grade(
                    probs[s["problem_id"]],
                    s["student_solution"],
                    strategy="verified_cot",
                    use_external_if_configured=False,
                )
                self.db.save_submission_with_grade(
                    problem_id=s["problem_id"],
                    student_name=s["student_name"],
                    class_name=s["class_name"],
                    student_solution=s["student_solution"],
                    ai_result=res,
                    submission_id=s["id"],
                )

    def build_analytics(self, problem_id: Optional[str] = None, class_name: Optional[str] = None) -> Dict[str, Any]:
        subs = self.db.list_submissions(problem_id=problem_id, class_name=class_name)
        total = len(subs)
        graded = [s for s in subs if s["ai_score"] is not None]
        approved = [s for s in subs if s["approved"]]

        scores = [
            float(s["teacher_score"] if s["approved"] and s["teacher_score"] is not None else s["ai_score"])
            for s in graded
        ]
        avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0

        # Error taxonomy counts
        err_counts: Dict[str, int] = {k: 0 for k in ERROR_TAXONOMY}
        for s in graded:
            et = s.get("ai_error_type") or "SEMANTIC_ERROR"
            err_counts[et] = err_counts.get(et, 0) + 1

        error_distribution = []
        for code, meta in ERROR_TAXONOMY.items():
            cnt = err_counts.get(code, 0)
            pct = round(100.0 * cnt / len(graded), 1) if graded else 0.0
            error_distribution.append(
                {
                    "code": code,
                    "label_vi": meta["label_vi"],
                    "paper_ref": meta["paper_ref"],
                    "color": meta["color"],
                    "count": cnt,
                    "percent": pct,
                }
            )

        # Score buckets (normalized to 2.0 scale)
        buckets = {"0.0 - 0.5": 0, "0.75 - 1.0": 0, "1.25 - 1.5": 0, "1.75 - 2.0": 0}
        for sc in scores:
            if sc <= 0.5:
                buckets["0.0 - 0.5"] += 1
            elif sc <= 1.0:
                buckets["0.75 - 1.0"] += 1
            elif sc <= 1.5:
                buckets["1.25 - 1.5"] += 1
            else:
                buckets["1.75 - 2.0"] += 1

        # Breakdown by class
        class_map: Dict[str, List[float]] = {}
        for s in graded:
            cn = s.get("class_name", "Khác")
            sc = float(s["teacher_score"] if s["approved"] and s["teacher_score"] is not None else s["ai_score"])
            class_map.setdefault(cn, []).append(sc)
        by_class = [
            {
                "class_name": cn,
                "count": len(vals),
                "avg_score": round(sum(vals) / len(vals), 2),
                "perfect_count": sum(1 for v in vals if v >= 2.0),
            }
            for cn, vals in sorted(class_map.items())
        ]

        # Breakdown by problem
        prob_map: Dict[str, Dict[str, Any]] = {}
        for s in graded:
            pid = s["problem_id"]
            sc = float(s["teacher_score"] if s["approved"] and s["teacher_score"] is not None else s["ai_score"])
            entry = prob_map.setdefault(
                pid,
                {"problem_id": pid, "problem_title": s.get("problem_title", pid), "scores": [], "errors": 0},
            )
            entry["scores"].append(sc)
            if s.get("ai_error_type") != "CORRECT":
                entry["errors"] += 1
        by_problem = [
            {
                "problem_id": v["problem_id"],
                "problem_title": v["problem_title"],
                "count": len(v["scores"]),
                "avg_score": round(sum(v["scores"]) / len(v["scores"]), 2),
                "error_rate": round(100.0 * v["errors"] / len(v["scores"]), 1),
            }
            for v in prob_map.values()
        ]

        # Flagged for teacher attention (not approved + has error)
        needs_review = [
            {
                "id": s["id"],
                "student_name": s["student_name"],
                "class_name": s["class_name"],
                "problem_id": s["problem_id"],
                "problem_title": s.get("problem_title", s["problem_id"]),
                "ai_score": s["ai_score"],
                "ai_error_type": s["ai_error_type"],
                "error_label": ERROR_TAXONOMY.get(s["ai_error_type"] or "SEMANTIC_ERROR", {}).get("label_vi", ""),
            }
            for s in graded
            if not s["approved"] and s.get("ai_error_type") != "CORRECT"
        ]

        return {
            "totals": {
                "total_submissions": total,
                "graded_count": len(graded),
                "approved_count": len(approved),
                "avg_score": avg_score,
                "perfect_rate": round(100.0 * sum(1 for sc in scores if sc >= 2.0) / len(scores), 1) if scores else 0.0,
            },
            "error_distribution": error_distribution,
            "score_buckets": [{"range": k, "count": v} for k, v in buckets.items()],
            "by_class": by_class,
            "by_problem": by_problem,
            "needs_review": needs_review[:12],
        }


def make_handler(ctx: AppContext):
    class GraderRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # Concise server logging
            sys.stdout.write(f"[HTTP] {self.address_string()} - {format % args}\n")
            sys.stdout.flush()

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, data: bytes, content_type: str, status: int = 200, filename: Optional[str] = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            # Static files & SPA entry
            if path == "/" or path == "/index.html":
                index_file = STATIC_DIR / "index.html"
                if index_file.exists():
                    self._send_bytes(index_file.read_bytes(), "text/html; charset=utf-8")
                else:
                    self._send_json({"error": "index.html not found"}, status=404)
                return

            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                target = (STATIC_DIR / rel).resolve()
                if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                    self._send_json({"error": "File not found"}, status=404)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                ctype = ctype or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                self._send_bytes(target.read_bytes(), ctype)
                return

            # API endpoints
            if path == "/api/health":
                self._send_json(
                    {
                        "status": "ok",
                        "project": "Verified-CoT Math Auto-Grader",
                        "llm": ctx.llm.config.to_public_dict(),
                        "error_taxonomy": ERROR_TAXONOMY,
                    }
                )
                return

            if path == "/api/problems":
                self._send_json({"problems": ctx.db.list_problems()})
                return

            if path == "/api/submissions":
                pid = qs.get("problem_id", [None])[0]
                cname = qs.get("class_name", [None])[0]
                self._send_json({"submissions": ctx.db.list_submissions(problem_id=pid, class_name=cname)})
                return

            if path == "/api/submissions/export-csv":
                pid = qs.get("problem_id", [None])[0]
                cname = qs.get("class_name", [None])[0]
                subs = ctx.db.list_submissions(problem_id=pid, class_name=cname)
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(
                    [
                        "Mã bài",
                        "Học sinh",
                        "Lớp",
                        "Mã đề",
                        "Tên đề",
                        "Điểm AI (Verified-CoT)",
                        "Phân loại lỗi",
                        "Điểm GV duyệt",
                        "Trạng thái duyệt",
                        "Nhận xét",
                    ]
                )
                for s in subs:
                    writer.writerow(
                        [
                            s["id"],
                            s["student_name"],
                            s["class_name"],
                            s["problem_id"],
                            s.get("problem_title", ""),
                            s["ai_score"] if s["ai_score"] is not None else "",
                            ERROR_TAXONOMY.get(s.get("ai_error_type") or "", {}).get("label_vi", s.get("ai_error_type") or ""),
                            s["teacher_score"] if s["teacher_score"] is not None else "",
                            "Đã duyệt" if s["approved"] else "Chờ duyệt",
                            (s.get("teacher_feedback") or "").replace("\n", " "),
                        ]
                    )
                # UTF-8 BOM for Microsoft Excel compatibility with Vietnamese
                csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
                self._send_bytes(csv_bytes, "text/csv; charset=utf-8", filename="bang_diem_verified_cot.csv")
                return

            if path == "/api/submissions/export-json":
                pid = qs.get("problem_id", [None])[0]
                cname = qs.get("class_name", [None])[0]
                subs = ctx.db.list_submissions(problem_id=pid, class_name=cname)
                payload = json.dumps({"submissions": subs}, ensure_ascii=False, indent=2).encode("utf-8")
                self._send_bytes(payload, "application/json; charset=utf-8", filename="du_lieu_bai_nop_verified_cot.json")
                return

            if path == "/api/eda":
                self._send_json(run_eda_pipeline(export_files=True))
                return

            if path == "/api/experiments/export-json":
                rep = run_all_experiments(llm_client=ctx.llm, use_external=False, export_json=True)
                payload = json.dumps(rep, ensure_ascii=False, indent=2).encode("utf-8")
                self._send_bytes(payload, "application/json; charset=utf-8", filename="ket_qua_thuc_nghiem_verified_cot.json")
                return

            if path == "/api/analytics":
                pid = qs.get("problem_id", [None])[0]
                cname = qs.get("class_name", [None])[0]
                self._send_json(ctx.build_analytics(problem_id=pid, class_name=cname))
                return

            if path == "/api/config":
                self._send_json({"config": ctx.llm.config.to_public_dict()})
                return

            if path == "/api/proposal":
                prop_path = ROOT_DIR / "RESEARCH_PROPOSAL.md"
                text = prop_path.read_text(encoding="utf-8") if prop_path.exists() else ""
                self._send_json({"markdown": text})
                return

            self._send_json({"error": f"Endpoint not found: {path}"}, status=404)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": f"JSON không hợp lệ: {exc}"}, status=400)
                return

            try:
                if path == "/api/problems":
                    if not body.get("title") or not body.get("problem_text"):
                        self._send_json({"error": "Thiếu tiêu đề hoặc nội dung đề bài."}, status=400)
                        return
                    if not body.get("rubric"):
                        body["rubric"] = suggest_rubric(
                            body["problem_text"],
                            body.get("reference_solution", ""),
                            float(body.get("max_score", 2.0)),
                        )
                    created = ctx.db.create_problem(body)
                    self._send_json({"problem": created}, status=201)
                    return

                if path == "/api/rubric/suggest":
                    rubric = suggest_rubric(
                        body.get("problem_text", ""),
                        body.get("reference_solution", ""),
                        float(body.get("max_score", 2.0)),
                    )
                    self._send_json({"rubric": rubric})
                    return

                if path == "/api/grade":
                    problem = body.get("problem")
                    if not problem and body.get("problem_id"):
                        problem = ctx.db.get_problem(body["problem_id"])
                    if not problem:
                        self._send_json({"error": "Không tìm thấy đề bài."}, status=404)
                        return
                    student_sol = body.get("student_solution", "").strip()
                    if not student_sol:
                        self._send_json({"error": "Vui lòng nhập bài làm của học sinh."}, status=400)
                        return

                    strategy = body.get("strategy", "verified_cot")
                    compare_all = bool(body.get("compare_all", False))

                    if compare_all:
                        comp = ctx.grader.compare_strategies(problem, student_sol)
                        primary = comp["verified_cot"]
                    else:
                        primary = ctx.grader.grade(problem, student_sol, strategy=strategy)
                        comp = None

                    saved = None
                    if body.get("save"):
                        saved = ctx.db.save_submission_with_grade(
                            problem_id=problem["id"],
                            student_name=body.get("student_name", "Học sinh mới"),
                            class_name=body.get("class_name", "5A1"),
                            student_solution=student_sol,
                            ai_result=primary,
                            submission_id=body.get("submission_id"),
                        )

                    self._send_json({"result": primary, "comparison": comp, "submission": saved})
                    return

                if path == "/api/submissions/batch-grade":
                    pid = body.get("problem_id")
                    cname = body.get("class_name")
                    strategy = body.get("strategy", "verified_cot")
                    subs = ctx.db.list_submissions(problem_id=pid, class_name=cname)
                    probs = {p["id"]: p for p in ctx.db.list_problems()}
                    graded_list = []
                    for s in subs:
                        prob = probs.get(s["problem_id"])
                        if not prob:
                            continue
                        res = ctx.grader.grade(prob, s["student_solution"], strategy=strategy)
                        updated = ctx.db.save_submission_with_grade(
                            problem_id=s["problem_id"],
                            student_name=s["student_name"],
                            class_name=s["class_name"],
                            student_solution=s["student_solution"],
                            ai_result=res,
                            submission_id=s["id"],
                        )
                        graded_list.append(updated)
                    self._send_json({"graded_count": len(graded_list), "submissions": graded_list})
                    return

                if path.startswith("/api/submissions/") and path.endswith("/approve"):
                    sid = path[len("/api/submissions/") : -len("/approve")]
                    updated = ctx.db.approve_submission(
                        sid,
                        float(body.get("teacher_score", 0.0)),
                        str(body.get("teacher_feedback", "")),
                    )
                    if not updated:
                        self._send_json({"error": "Không tìm thấy bài nộp."}, status=404)
                        return
                    self._send_json({"submission": updated})
                    return

                if path == "/api/benchmark/run":
                    use_ext = bool(body.get("use_external", False)) and ctx.llm.is_external()
                    report = run_benchmark(llm_client=ctx.llm, use_external=use_ext)
                    self._send_json(report)
                    return

                if path == "/api/experiments/run":
                    use_ext = bool(body.get("use_external", False)) and ctx.llm.is_external()
                    report = run_all_experiments(llm_client=ctx.llm, use_external=use_ext, export_json=True)
                    self._send_json(report)
                    return

                if path == "/api/submissions/import":
                    fmt = str(body.get("format", "csv")).lower()
                    raw_text = str(body.get("content", "")).strip()
                    auto_grade = bool(body.get("auto_grade", True))
                    if not raw_text:
                        self._send_json({"error": "Nội dung import trống."}, status=400)
                        return
                    records: List[Dict[str, Any]] = []
                    if fmt == "json":
                        parsed_in = json.loads(raw_text)
                        records = parsed_in.get("submissions", parsed_in) if isinstance(parsed_in, dict) else parsed_in
                    else:
                        reader = csv.DictReader(io.StringIO(raw_text.lstrip("\ufeff")))
                        for row in reader:
                            records.append(dict(row))

                    probs = {p["id"]: p for p in ctx.db.list_problems()}
                    imported = []
                    skipped = 0
                    for rec in records:
                        pid = str(rec.get("problem_id", "")).strip()
                        sol = str(rec.get("student_solution", "")).strip()
                        if not pid or pid not in probs or not sol:
                            skipped += 1
                            continue
                        sname = str(rec.get("student_name", "Học sinh Import")).strip() or "Học sinh Import"
                        cname = str(rec.get("class_name", "5A1")).strip() or "5A1"
                        if auto_grade:
                            res = ctx.grader.grade(probs[pid], sol, strategy="verified_cot")
                        else:
                            res = {
                                "score": 0.0,
                                "error_type": "SEMANTIC_ERROR",
                                "strategy": "pending",
                                "teacher_feedback": "",
                            }
                        saved = ctx.db.save_submission_with_grade(
                            problem_id=pid,
                            student_name=sname,
                            class_name=cname,
                            student_solution=sol,
                            ai_result=res,
                        )
                        imported.append(saved)
                    self._send_json({"imported_count": len(imported), "skipped_count": skipped, "submissions": imported})
                    return

                if path == "/api/tutor/step":
                    pid = body.get("problem_id")
                    prob = ctx.db.get_problem(pid) if pid else None
                    if not prob:
                        self._send_json({"error": "Không tìm thấy đề bài cho Gia sư."}, status=404)
                        return
                    msg = str(body.get("student_message", "")).strip()
                    if not msg:
                        self._send_json({"error": "Vui lòng nhập bước giải hoặc câu hỏi."}, status=400)
                        return
                    completed = body.get("completed_step_ids", [])
                    hint_level = int(body.get("hint_level", 0))
                    out = evaluate_tutor_turn(prob, msg, completed_step_ids=completed, hint_level=hint_level)
                    self._send_json(out)
                    return

                if path == "/api/ocr/check":
                    sol = str(body.get("student_solution", ""))
                    prob = ctx.db.get_problem(body["problem_id"]) if body.get("problem_id") else None
                    ptext = prob["problem_text"] if prob else str(body.get("problem_text", ""))
                    self._send_json({"ocr_guard": analyze_ocr_risk(sol, ptext)})
                    return

                if path == "/api/ocr/simulate-noise":
                    sol = str(body.get("student_solution", ""))
                    noise_rate = float(body.get("noise_rate", 0.25))
                    prob = ctx.db.get_problem(body["problem_id"]) if body.get("problem_id") else None
                    ptext = prob["problem_text"] if prob else ""
                    rng = random.Random()
                    noisy, changed = _inject_morphological_ocr_noise(sol, max(0.2, noise_rate), rng)
                    if not changed and "=" in sol:
                        # Force 1 deterministic morphological swap on the first digit in an equation for clear demo
                        noisy, _ = _inject_morphological_ocr_noise(sol, 1.0, random.Random(7))
                    guard = analyze_ocr_risk(noisy, ptext)
                    self._send_json({"noisy_solution": noisy, "ocr_guard": guard})
                    return

                if path == "/api/config":
                    cfg = ctx.llm.update_config(body)
                    self._send_json({"config": cfg.to_public_dict()})
                    return

                if path == "/api/config/test":
                    self._send_json(ctx.llm.test_connection())
                    return

                if path == "/api/ocr":
                    b64 = body.get("image_base64", "")
                    mime = body.get("mime_type", "image/png")
                    if not b64:
                        self._send_json({"ok": False, "message": "Thiếu dữ liệu ảnh."}, status=400)
                        return
                    self._send_json(ctx.llm.ocr_image_base64(b64, mime_type=mime))
                    return

                self._send_json({"error": f"Endpoint not found: {path}"}, status=404)
            except Exception as exc:
                self._send_json({"error": f"Lỗi xử lý máy chủ: {exc}"}, status=500)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/problems/"):
                pid = path[len("/api/problems/"):]
                ok = ctx.db.delete_problem(pid)
                self._send_json({"deleted": ok}, status=200 if ok else 404)
                return
            if path.startswith("/api/submissions/"):
                sid = path[len("/api/submissions/"):]
                ok = ctx.db.delete_submission(sid)
                self._send_json({"deleted": ok}, status=200 if ok else 404)
                return
            self._send_json({"error": "Endpoint not found"}, status=404)

    return GraderRequestHandler


def create_server(host: str = "127.0.0.1", port: int = 8080, db_path: Optional[Path] = None) -> ThreadingHTTPServer:
    ctx = AppContext(db_path=db_path)
    handler_cls = make_handler(ctx)
    return ThreadingHTTPServer((host, port), handler_cls)


def main() -> None:
    parser = argparse.ArgumentParser(description="Verified-CoT Math Auto-Grader Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    print(f"================================================================")
    print(f"  Verified-CoT Math Auto-Grader đang chạy tại:")
    print(f"  http://{args.host}:{args.port}")
    print(f"================================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng server.")
        server.server_close()


if __name__ == "__main__":
    main()
