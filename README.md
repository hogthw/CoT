# CoT — Verified-CoT AI Suite (Nhóm 5)

Hệ thống **Chấm bài Tự luận Toán tiếng Việt theo từng bước (Verified-CoT)**, **OCR Guard**, **Gia sư Socratic**, **Pipeline EDA (Map-Reduce)** và **Phòng Thí nghiệm 4 Thực nghiệm AI** — xây dựng dựa trên bài báo chuẩn **Jason Wei et al. (NeurIPS 2022)** (*Chain-of-Thought Prompting Elicits Reasoning in Large Language Models*).

---

## Cấu trúc thư mục

```text
CoT/
├── bàibao.pdf                  # Bài báo gốc Wei et al. (NeurIPS 2022)
├── Slide báo cáo lần 1.pptx    # Slide báo cáo của Nhóm 5
├── README.md                   # Hướng dẫn cài đặt & chạy nhanh
└── verified-cot-grader/        # Mã nguồn sản phẩm hoàn chỉnh
    ├── backend/                # REST API, SQLite, Lõi chấm bài, OCR Guard, Gia sư Socratic
    ├── data/                   # Bộ dữ liệu chuẩn ViMath-CoT-120 (JSON, CSV, JSONL)
    ├── eval/                   # Pipeline EDA Map-Reduce & 4 Thí nghiệm AI
    ├── static/                 # Giao diện Web App (6 tab)
    ├── tests/                  # Bộ kiểm thử tự động (Unit & Integration tests)
    └── outputs/                # Kết quả EDA & Báo cáo thí nghiệm JSON/CSV
```

---

## Hướng dẫn chạy cho thành viên nhóm (sau khi `git clone`)

**Yêu cầu:** Chỉ cần cài **Python 3.9+** (không cần cài thêm thư viện ngoài nào, chạy trực tiếp bằng thư viện chuẩn của Python).

### 1. Tải project về máy
```bash
git clone https://github.com/hogthw/CoT.git
cd CoT/verified-cot-grader
```

### 2. Khởi chạy Web App (6 phân hệ)
* **Trên macOS / Linux:**
```bash
python3 -m backend.app --host 127.0.0.1 --port 8090
```
* **Trên Windows (PowerShell / CMD):**
```bat
python -m backend.app --host 127.0.0.1 --port 8090
```

Sau khi thấy dòng thông báo server đang chạy, mở trình duyệt truy cập:
👉 **http://127.0.0.1:8090**

*(Nếu cổng `8090` đang bận, có thể đổi sang cổng khác như `--port 8080` hoặc `--port 9000`.)*

---

### 3. Các lệnh chạy thực nghiệm & kiểm thử từ Terminal

Đứng tại thư mục `verified-cot-grader`:

```bash
# Chạy Pipeline EDA (trích xuất 12 đặc trưng song song trên 120 bài làm)
python3 -m eval.bigdata_pipeline

# Chạy trọn bộ 4 Thí nghiệm AI (Baseline, Ablation, Nhiễu OCR, Độ khó, Throughput)
python3 -m eval.experiments_suite

# Chạy bộ kiểm thử tự động (Unit & API End-to-End tests)
python3 -m unittest discover -s tests -v
```

*(Trên Windows dùng `python` thay cho `python3` nếu cần.)*

---

## Chế độ AI hỗ trợ
* **Mặc định (Offline 0 đồng):** Chạy ngay bằng *Built-in Verified Symbolic Engine* (Python AST + Rubric Aligner + OCR Guard), không cần API key.
* **Tùy chọn nâng cao (trong tab *Cấu hình LLM* trên Web):** Có thể kết nối **Ollama Local** (`qwen2.5:7b`, `llama3.1:8b`), **Google Gemini API** (hỗ trợ OCR ảnh bài làm), hoặc **OpenAI / Groq / OpenRouter**.
