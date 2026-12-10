"""
Comprehensive Unit & Integration Tests for Verified-CoT AI Suite (ViMath-CoT-120).
Run via: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app import AppContext, make_handler
from backend.database import GraderDatabase
from backend.grader import suggest_rubric
from backend.math_verifier import safe_eval, verify_equation, verify_solution_steps
from backend.ocr_guard import analyze_ocr_risk
from backend.tutor import evaluate_tutor_turn
from eval.bigdata_pipeline import run_eda_pipeline
from eval.experiments_suite import run_all_experiments
from eval.metrics import compute_mae, compute_qwk
from eval.run_benchmark import run_benchmark


def invoke_handler(handler_cls, method: str, path: str, body: dict = None):
    payload = json.dumps(body).encode("utf-8") if body is not None else b""
    req_lines = [
        f"{method} {path} HTTP/1.1",
        "Host: 127.0.0.1:8080",
        "Content-Type: application/json",
        f"Content-Length: {len(payload)}",
        "",
        "",
    ]
    raw_req = "\r\n".join(req_lines).encode("utf-8") + payload
    rfile = io.BytesIO(raw_req)
    wfile = io.BytesIO()

    class DummySocket:
        def makefile(self, mode, *args, **kwargs):
            return rfile if "r" in mode else wfile

        def sendall(self, data):
            wfile.write(data)

    handler_cls(DummySocket(), ("127.0.0.1", 12345), None)
    raw_resp = wfile.getvalue()
    head, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    status_code = int(head.splitlines()[0].decode("utf-8").split()[1])
    return status_code, resp_body


class TestCoreEngines(unittest.TestCase):
    def test_safe_eval_and_security(self):
        self.assertAlmostEqual(safe_eval("5 x 12000 + 5000"), 65000.0)
        self.assertAlmostEqual(safe_eval("40 * 25%"), 10.0)
        self.assertAlmostEqual(safe_eval("140 : 2"), 70.0)
        self.assertAlmostEqual(safe_eval("1,5 * 2"), 3.0)
        self.assertIsNone(safe_eval("__import__('os').system('echo hacked')"))

    def test_calculator_and_algebra_and_ecf(self):
        chk = verify_equation("3 x 25 x 8 = 300")
        self.assertFalse(chk.is_valid)
        self.assertAlmostEqual(chk.expected_value, 600.0)

        alg = verify_solution_steps("Ta có: 2x + 6 = 20\nChuyển vế: 2x = 26\nChia 2: x = 13")
        self.assertGreaterEqual(alg["summary"]["algebra_errors"], 1)

        ecf = verify_solution_steps(
            "Tiền bánh: 5 x 12000 = 50000 (đồng)\n"
            "Tổng chi: 50000 + 5000 = 55000 (đồng)\n"
            "Còn lại: 100000 - 55000 = 45000 (đồng)"
        )
        self.assertEqual(ecf["steps"][0]["status"], "calculator_error")
        self.assertEqual(ecf["steps"][1]["status"], "ecf")
        self.assertEqual(ecf["steps"][2]["status"], "ecf")

    def test_ocr_guard_morphological_misread_and_rejection(self):
        # 75 misread as 15 in Step 2 (1 <-> 7)
        sol = "Số bông hoa là: 3 x 25 = 75 (bông)\nTổng số gai là: 15 x 8 = 600 (cái gai)"
        guard = analyze_ocr_risk(sol, "3 bụi, 25 bông, 8 gai")
        self.assertEqual(guard["risk_level"], "medium")
        self.assertTrue(len(guard["suspected_misreads"]) >= 1)
        self.assertEqual(guard["suspected_misreads"][0]["repaired_eq"], "75 x 8 = 600")

        # Excessively blurry handwriting blocked from auto-grade
        blurry = "Bước 1: [KHÔNG RÕ] + [KHÔNG RÕ] = [KHÔNG RÕ]"
        guard2 = analyze_ocr_risk(blurry)
        self.assertTrue(guard2["block_auto_grade"])
        self.assertEqual(guard2["triage"], "REJECT_TO_TEACHER")

    def test_socratic_tutor_flow(self):
        prob = {
            "id": "P3",
            "title": "Vườn hoa hồng",
            "problem_text": "3 bụi, 25 bông, 8 gai",
            "expected_answer": 600,
            "max_score": 2.0,
            "rubric": [
                {"id": "R1", "title": "Tính tổng số bông hoa hồng (3 x 25 = 75)", "points": 1.0, "expected_values": [75], "keywords": ["bông"]},
                {"id": "R2", "title": "Tính tổng số cái gai (75 x 8 = 600)", "points": 1.0, "expected_values": [600], "keywords": ["gai"]},
            ],
        }
        # Wrong calculation -> Socratic calc hint without spoiling
        r0 = evaluate_tutor_turn(prob, "Số bông hoa là: 3 x 25 = 65", [])
        self.assertEqual(r0["status"], "calc_error_hint")
        self.assertEqual(r0["completed_step_ids"], [])

        # Step 1 correct -> unlocks R1
        r1 = evaluate_tutor_turn(prob, "Số bông hoa là: 3 x 25 = 75", [])
        self.assertEqual(r1["status"], "step_passed")
        self.assertEqual(r1["completed_step_ids"], ["R1"])
        self.assertEqual(r1["progress_pct"], 50)

        # Step 2 correct -> completes problem
        r2 = evaluate_tutor_turn(prob, "Tổng số gai là: 75 x 8 = 600", r1["completed_step_ids"])
        self.assertEqual(r2["status"], "completed")
        self.assertEqual(r2["progress_pct"], 100)


class TestExperimentsAndPipeline(unittest.TestCase):
    def test_eda_and_4_experiments_suite(self):
        eda = run_eda_pipeline(export_files=False)
        self.assertEqual(eda["pipeline"]["total_records"], 120)
        self.assertGreaterEqual(len(eda["feature_stats"]), 10)

        rep = run_all_experiments(use_external=False, export_json=False)
        by_id = {s["id"]: s["metrics"] for s in rep["exp1_main_and_ablation"]["summary"]}
        self.assertGreater(by_id["verified_cot"]["qwk"], by_id["direct"]["qwk"])
        self.assertGreater(by_id["verified_cot"]["qwk"], by_id["vanilla_cot"]["qwk"])
        self.assertGreater(by_id["verified_cot"]["error_macro_f1"], by_id["ablation_no_verifier"]["error_macro_f1"])
        self.assertGreaterEqual(by_id["verified_cot"]["qwk"], 0.95)
        self.assertEqual(len(rep["exp2_ocr_robustness"]["curves"]), 5)
        self.assertEqual(len(rep["exp3_difficulty_stratification"]["tiers"]), 3)
        self.assertEqual(len(rep["exp4_system_performance"]["benchmarks"]), 3)


class TestDatabaseAndFullAPI(unittest.TestCase):
    def test_all_http_endpoints_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = AppContext(db_path=Path(tmp) / "api_test.db")
            handler_cls = make_handler(ctx)

            # Static files
            for p in ("/", "/static/styles.css", "/static/app.js"):
                st, body = invoke_handler(handler_cls, "GET", p)
                self.assertEqual(st, 200)
                self.assertGreater(len(body), 500)

            # Problems (12 seeded)
            st, body = invoke_handler(handler_cls, "GET", "/api/problems")
            self.assertEqual(st, 200)
            self.assertEqual(len(json.loads(body)["problems"]), 12)

            # Grade + OCR Guard
            st, body = invoke_handler(
                handler_cls,
                "POST",
                "/api/grade",
                {
                    "problem_id": "P3",
                    "student_solution": "Số bông hoa là: 3 x 25 = 75 (bông)\nTổng số gai là: 15 x 8 = 600 (cái gai)",
                    "compare_all": True,
                },
            )
            self.assertEqual(st, 200)
            g = json.loads(body)
            self.assertEqual(g["result"]["ocr_guard"]["risk_level"], "medium")

            # Batch CSV Import + Auto-grade
            csv_in = 'problem_id,student_name,class_name,student_solution\nP3,Import Student,5A9,"Số bông: 3 x 25 = 75\nSố gai: 75 x 8 = 600"'
            st, body = invoke_handler(
                handler_cls,
                "POST",
                "/api/submissions/import",
                {"format": "csv", "content": csv_in, "auto_grade": True},
            )
            self.assertEqual(st, 200)
            imp = json.loads(body)
            self.assertEqual(imp["imported_count"], 1)
            new_sid = imp["submissions"][0]["id"]

            # Approve + Export CSV & JSON
            st, body = invoke_handler(
                handler_cls,
                "POST",
                f"/api/submissions/{new_sid}/approve",
                {"teacher_score": 2.0, "teacher_feedback": "Tốt"},
            )
            self.assertEqual(st, 200)

            st, body = invoke_handler(handler_cls, "GET", "/api/submissions/export-json")
            self.assertEqual(st, 200)
            self.assertEqual(len(json.loads(body)["submissions"]), 121)

            # Socratic Tutor + OCR Simulate + EDA + 4-Experiments API
            st, body = invoke_handler(
                handler_cls,
                "POST",
                "/api/tutor/step",
                {"problem_id": "P3", "student_message": "3 x 25 = 75", "completed_step_ids": []},
            )
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(body)["status"], "step_passed")

            st, body = invoke_handler(
                handler_cls,
                "POST",
                "/api/ocr/simulate-noise",
                {"problem_id": "P3", "student_solution": "3 x 25 = 75\n75 x 8 = 600"},
            )
            self.assertEqual(st, 200)

            st, body = invoke_handler(handler_cls, "GET", "/api/eda")
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(body)["pipeline"]["total_records"], 120)

            st, body = invoke_handler(handler_cls, "POST", "/api/experiments/run", {"use_external": False})
            self.assertEqual(st, 200)
            self.assertEqual(len(json.loads(body)["exp1_main_and_ablation"]["summary"]), 5)


if __name__ == "__main__":
    unittest.main()
