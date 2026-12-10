# Verified-CoT AI Suite (Auto-Grader · Socratic Tutor · OCR Guard · AI Lab)

Hệ thống AI chấm bài tự luận Toán tiếng Việt theo từng bước, gia sư Socratic gợi mở từng bước, bảo vệ chống đọc nhầm chữ viết tay (OCR Guard), hệ thống nhập/xuất dữ liệu lớp học, và phòng thí nghiệm đánh giá 4 thực nghiệm định lượng — xây dựng dựa trên bài báo chuẩn **Jason Wei et al. (NeurIPS 2022)** (*Chain-of-Thought Prompting Elicits Reasoning in Large Language Models*).

## Các phân hệ chính (6 Tab Web App)

1. **✏️ Chấm bài từng bước & OCR Guard (`backend/grader.py`, `backend/math_verifier.py`, `backend/ocr_guard.py`):**
   - Kiểm chứng số học & tương đương đại số (phương trình bậc 1–2) bằng **Python AST** an toàn + phát hiện **lỗi dây chuyền đa bước (ECF)**.
   - **OCR Guard:** Phát hiện nghi ngờ đọc nhầm chữ viết tay (`1↔7`, `3↔8`, `5↔6`, `0↔8`, `+↔×`), tự gợi ý sửa 1 chạm, đối chiếu ảnh gốc song song và chặn chấm tự động khi chữ quá mờ.
   - Chấm điểm thành phần theo Rubric, chấp nhận cách giải khác hợp lệ, phân loại 6 nhóm lỗi Phụ lục D.1/D.2, so sánh 3 chiến lược (`Direct` vs `Vanilla CoT` vs `Verified-CoT`), và quy trình Giáo viên duyệt điểm (**Human-in-the-Loop**).
2. **🎓 Gia sư Toán Socratic (`backend/tutor.py`):**
   - Dẫn dắt học sinh giải từng bước trên 12 đề toán lớp 4–9 bằng kiểm chứng Python AST + gợi ý bậc thang (Mức 1/2) mà **không làm lộ đáp án**.
3. **📋 Sổ điểm & Hệ thống Nhập/Xuất Dữ liệu (`backend/database.py`, `backend/app.py`):**
   - Quản lý 120+ bài làm học sinh trong SQLite, hỗ trợ **Nhập hàng loạt từ CSV/JSON + tự động chấm**, lọc theo đề/lớp/lỗi, và **Xuất CSV (UTF-8 BOM cho Excel) / JSON**.
4. **📊 Phân tích Dữ liệu (EDA Map-Reduce Pipeline) & Lỗi lớp học (`eval/bigdata_pipeline.py`):**
   - Pipeline phân vùng song song (4 phân vùng) trích xuất **12 đặc trưng**, tính tương quan Pearson *r* với điểm số, phân bố 6 nhóm lỗi & thống kê theo 6 lớp học.
5. **🧪 Phòng Thí nghiệm AI — 4 Thí nghiệm Định lượng (`eval/experiments_suite.py`):**
   - **Thí nghiệm 1:** So sánh 5 chiến lược (Baseline + 2 Ablations + Verified-CoT) trên `ViMath-CoT-120` (120 mẫu) + **Ma trận nhầm lẫn 6×6 dạng Heatmap**.
   - **Thí nghiệm 2:** Độ vững trước **nhiễu chữ viết tay OCR (0% → 20%)** & tỉ lệ phát hiện của OCR Guard.
   - **Thí nghiệm 3:** Phân tầng theo độ khó (Dễ 2 bước / Trung bình 3–4 bước / Khó Đại số).
   - **Thí nghiệm 4:** Đo độ trễ (`avg`, `p50`, `p95`, `p99`) và thông lượng (`bài/giây`).
6. **⚙️ Cấu hình LLM linh hoạt (`backend/llm_client.py`):**
   - Chạy ngay **Offline 0 đồng** (mặc định), hoặc kết nối **Ollama Local**, **Google Gemini API** (kèm Vision OCR), **OpenAI / Groq / OpenRouter**.

## Cách chạy nhanh (Python 3.9+, 0 thư viện ngoài)

```bash
# Di chuyển vào thư mục dự án
cd verified-cot-grader

# 1. Khởi chạy Web App & REST API (Windows dùng python thay cho python3)
python3 -m backend.app --host 127.0.0.1 --port 8090
# Mở trình duyệt: http://127.0.0.1:8090

# 2. Chạy Pipeline EDA (xuất outputs/features_vimath_120.csv & outputs/eda_summary.json)
python3 -m eval.bigdata_pipeline

# 3. Chạy trọn bộ 4 Thí nghiệm AI (xuất outputs/experiments_report.json)
python3 -m eval.experiments_suite

# 4. Chạy bộ kiểm thử tự động
python3 -m unittest discover -s tests -v
```
