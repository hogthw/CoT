"""
SQLite Persistence Layer for Verified-CoT Math Auto-Grader.
Stores problems, rubrics, student submissions, AI grading results, and teacher approvals.
Automatically seeds with the ViMath-CoT-Grade30 dataset on first run.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "grader.db"
SEED_DATA_PATH = ROOT_DIR / "data" / "benchmark_vn_math.json"


class GraderDatabase:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS problems (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    grade TEXT DEFAULT 'Lớp 5–8',
                    difficulty TEXT DEFAULT 'medium',
                    topic TEXT DEFAULT 'Toán tự luận',
                    problem_text TEXT NOT NULL,
                    reference_solution TEXT DEFAULT '',
                    expected_answer REAL,
                    max_score REAL DEFAULT 2.0,
                    rubric_json TEXT NOT NULL,
                    is_seed INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS submissions (
                    id TEXT PRIMARY KEY,
                    problem_id TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    class_name TEXT DEFAULT '5A1',
                    student_solution TEXT NOT NULL,
                    ground_truth_score REAL,
                    ground_truth_error TEXT,
                    ai_score REAL,
                    ai_error_type TEXT,
                    ai_strategy TEXT,
                    ai_result_json TEXT,
                    teacher_score REAL,
                    teacher_feedback TEXT,
                    approved INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
                );
                """
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            cur = conn.execute("SELECT COUNT(*) AS cnt FROM problems")
            if cur.fetchone()["cnt"] > 0:
                return
            if not SEED_DATA_PATH.exists():
                return
            with open(SEED_DATA_PATH, "r", encoding="utf-8") as f:
                seed = json.load(f)
            now = datetime.now().isoformat(timespec="seconds")
            for p in seed.get("problems", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO problems
                    (id, title, grade, difficulty, topic, problem_text, reference_solution, expected_answer, max_score, rubric_json, is_seed, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        p["id"],
                        p["title"],
                        p.get("grade", "Lớp 5–8"),
                        p.get("difficulty", "medium"),
                        p.get("topic", "Toán tự luận"),
                        p["problem_text"],
                        p.get("reference_solution", ""),
                        p.get("expected_answer"),
                        float(p.get("max_score", 2.0)),
                        json.dumps(p.get("rubric", []), ensure_ascii=False),
                        now,
                    ),
                )
            for s in seed.get("submissions", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO submissions
                    (id, problem_id, student_name, class_name, student_solution, ground_truth_score, ground_truth_error, approved, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        s["id"],
                        s["problem_id"],
                        s["student_name"],
                        s.get("class_name", "5A1"),
                        s["student_solution"],
                        s.get("ground_truth_score"),
                        s.get("ground_truth_error"),
                        now,
                        now,
                    ),
                )

    def _row_to_problem(self, row: sqlite3.Row) -> Dict[str, Any]:
        keys = row.keys()
        return {
            "id": row["id"],
            "title": row["title"],
            "grade": row["grade"],
            "difficulty": row["difficulty"] if "difficulty" in keys else "medium",
            "topic": row["topic"],
            "problem_text": row["problem_text"],
            "reference_solution": row["reference_solution"],
            "expected_answer": row["expected_answer"],
            "max_score": row["max_score"],
            "rubric": json.loads(row["rubric_json"] or "[]"),
            "is_seed": bool(row["is_seed"]),
            "created_at": row["created_at"],
        }

    def _row_to_submission(self, row: sqlite3.Row) -> Dict[str, Any]:
        ai_res = json.loads(row["ai_result_json"]) if row["ai_result_json"] else None
        return {
            "id": row["id"],
            "problem_id": row["problem_id"],
            "student_name": row["student_name"],
            "class_name": row["class_name"],
            "student_solution": row["student_solution"],
            "ground_truth_score": row["ground_truth_score"],
            "ground_truth_error": row["ground_truth_error"],
            "ai_score": row["ai_score"],
            "ai_error_type": row["ai_error_type"],
            "ai_strategy": row["ai_strategy"],
            "ai_result": ai_res,
            "teacher_score": row["teacher_score"],
            "teacher_feedback": row["teacher_feedback"],
            "approved": bool(row["approved"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # --- Problems CRUD ---

    def list_problems(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM problems ORDER BY is_seed DESC, created_at DESC, id ASC").fetchall()
            counts = {
                r["problem_id"]: r["cnt"]
                for r in conn.execute("SELECT problem_id, COUNT(*) AS cnt FROM submissions GROUP BY problem_id").fetchall()
            }
            out = []
            for r in rows:
                p = self._row_to_problem(r)
                p["submission_count"] = counts.get(p["id"], 0)
                out.append(p)
            return out

    def get_problem(self, problem_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()
            return self._row_to_problem(row) if row else None

    def create_problem(self, data: Dict[str, Any]) -> Dict[str, Any]:
        pid = data.get("id") or f"P_{uuid.uuid4().hex[:6].upper()}"
        now = datetime.now().isoformat(timespec="seconds")
        expected = data.get("expected_answer")
        expected_f = float(expected) if expected not in (None, "") else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO problems
                (id, title, grade, difficulty, topic, problem_text, reference_solution, expected_answer, max_score, rubric_json, is_seed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    pid,
                    data["title"].strip(),
                    data.get("grade", "Lớp 5–8").strip(),
                    data.get("difficulty", "medium").strip(),
                    data.get("topic", "Toán tự luận").strip(),
                    data["problem_text"].strip(),
                    data.get("reference_solution", "").strip(),
                    expected_f,
                    float(data.get("max_score", 2.0)),
                    json.dumps(data.get("rubric", []), ensure_ascii=False),
                    now,
                ),
            )
        return self.get_problem(pid)  # type: ignore

    def delete_problem(self, problem_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM problems WHERE id = ?", (problem_id,))
            conn.execute("DELETE FROM submissions WHERE problem_id = ?", (problem_id,))
            return cur.rowcount > 0

    # --- Submissions CRUD ---

    def list_submissions(
        self,
        problem_id: Optional[str] = None,
        class_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if problem_id:
            clauses.append("s.problem_id = ?")
            params.append(problem_id)
        if class_name:
            clauses.append("s.class_name = ?")
            params.append(class_name)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT s.*, p.title AS problem_title, p.max_score AS problem_max_score
            FROM submissions s
            LEFT JOIN problems p ON s.problem_id = p.id
            {where}
            ORDER BY s.updated_at DESC, s.id ASC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = self._row_to_submission(r)
                d["problem_title"] = r["problem_title"] or d["problem_id"]
                d["max_score"] = r["problem_max_score"] if r["problem_max_score"] is not None else 2.0
                out.append(d)
            return out

    def get_submission(self, submission_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
            return self._row_to_submission(row) if row else None

    def save_submission_with_grade(
        self,
        problem_id: str,
        student_name: str,
        class_name: str,
        student_solution: str,
        ai_result: Dict[str, Any],
        submission_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        sid = submission_id or f"SUB_{uuid.uuid4().hex[:6].upper()}"
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM submissions WHERE id = ?", (sid,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE submissions
                    SET ai_score = ?, ai_error_type = ?, ai_strategy = ?, ai_result_json = ?,
                        teacher_feedback = COALESCE(teacher_feedback, ?), updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        ai_result["score"],
                        ai_result["error_type"],
                        ai_result.get("strategy", "verified_cot"),
                        json.dumps(ai_result, ensure_ascii=False),
                        ai_result.get("teacher_feedback", ""),
                        now,
                        sid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO submissions
                    (id, problem_id, student_name, class_name, student_solution,
                     ai_score, ai_error_type, ai_strategy, ai_result_json,
                     teacher_score, teacher_feedback, approved, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, 0, ?, ?)
                    """,
                    (
                        sid,
                        problem_id,
                        student_name or "Học sinh ẩn danh",
                        class_name or "5A1",
                        student_solution,
                        ai_result["score"],
                        ai_result["error_type"],
                        ai_result.get("strategy", "verified_cot"),
                        json.dumps(ai_result, ensure_ascii=False),
                        ai_result.get("teacher_feedback", ""),
                        now,
                        now,
                    ),
                )
        return self.get_submission(sid)  # type: ignore

    def approve_submission(
        self, submission_id: str, teacher_score: float, teacher_feedback: str
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE submissions
                SET teacher_score = ?, teacher_feedback = ?, approved = 1, updated_at = ?
                WHERE id = ?
                """,
                (float(teacher_score), teacher_feedback, now, submission_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_submission(submission_id)

    def delete_submission(self, submission_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM submissions WHERE id = ?", (submission_id,))
            return cur.rowcount > 0
