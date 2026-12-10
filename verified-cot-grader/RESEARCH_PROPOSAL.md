# ĐỀ CƯƠNG NGHIÊN CỨU KHOA HỌC (MÔN PHƯƠNG PHÁP NGHIÊN CỨU KHOA HỌC)

## 1. Tên đề tài
**Tiếng Việt:** Nghiên cứu ứng dụng kỹ thuật Chain-of-Thought kết hợp kiểm chứng biểu thức toán học trong bài toán chấm điểm tự luận toán học tiếng Việt theo từng bước và phân loại lỗi sai của học sinh.

**Tiếng Anh:** *Execution-Verified Chain-of-Thought for Step-by-Step Automated Vietnamese Math Grading and Student Error Taxonomy.*

---

## 2. Bài báo chuẩn đối chứng (Baseline Paper)
- **Tác giả:** Jason Wei, Xuezhi Wang, Dale Schuurmans, Maarten Bosma, Brian Ichter, Fei Xia, Ed H. Chi, Quoc V. Le, Denny Zhou (Google Research, Brain Team).
- **Tên bài báo:** *Chain-of-Thought Prompting Elicits Reasoning in Large Language Models*, NeurIPS 2022 (`arXiv:2201.11903v6`).

---

## 3. Tính cấp thiết & Khoảng trống nghiên cứu (Research Gaps)
Dựa trực tiếp trên phần **Hạn chế (Limitations — Mục 6, trang 9)** và **Phân tích lỗi (Phụ lục B & D, trang 20, 25–28)** của bài báo chuẩn:

1. **Không đảm bảo tính đúng đắn của chuỗi suy luận:** Bài báo gốc chỉ ra 46% lỗi của mô hình là lỗi tính toán (34% chứa lỗi máy tính), gán nhầm số liệu (16%) hoặc thiếu 1 bước (22%); 54% là lỗi hiểu sai ngữ nghĩa/mâu thuẫn logic (*Phụ lục D.2*).
2. **Hiện tượng "Đáp án đúng nhưng suy luận sai" (*Correct by chance* — Phụ lục D.1, trang 26):** Trong chấm bài tự luận thực tế, nếu chỉ đối chiếu đáp số cuối cùng (như Direct Prompting) sẽ cho điểm nhầm học sinh đoán mò hoặc lập luận sai.
3. **Chi phí triển khai cao với mô hình lớn (~100B tham số — Mục 6, trang 9):** Do đó cần kết hợp tầng kiểm chứng toán học xác định (*Symbolic/AST Verifier*) để đạt độ chính xác cao ngay cả khi chạy cục bộ hoặc trên mô hình cỡ nhỏ/trung bình.
4. **Khoảng trống về tiếng Việt & bài toán giáo dục thực tế (Mục A.3, trang 19):** Bài báo gốc mới khảo sát trên bài toán giải đề tiếng Anh (GSM8K, SVAMP, MAWPS, AQuA), chưa mở rộng sang **chấm điểm tự luận từng bước (partial credit)** cho giáo viên Việt Nam.

---

## 4. Câu hỏi nghiên cứu (Research Questions) & Giả thuyết (Hypotheses)

- **RQ1:** Kết hợp phân rã biểu điểm (Rubric Alignment) và kiểm chứng biểu thức toán học bằng Python AST (`Verified-CoT`) cải thiện mức độ đồng thuận chấm điểm với giáo viên (QWK, MAE) như thế nào so với `Direct Prompting` và `Vanilla CoT` (Wei et al., 2022)?
- **RQ2:** Tầng kiểm chứng biểu thức (`Symbolic Verifier`) đóng góp bao nhiêu vào khả năng phát hiện lỗi tính toán, biến đổi đại số sai, lỗi dây chuyền (*Error Carried Forward*) và phân loại 6 nhóm lỗi theo Phụ lục D.1–D.2?
- **RQ3:** Thứ tự suy luận trước khi chấm điểm (`CoT-before-Score`) so với giải thích sau khi chấm (`Reasoning-after-Score`, tương tự Mục 3.3 Hình 5 của bài báo gốc) ảnh hưởng ra sao đến chất lượng chấm điểm?

**Giả thuyết khoa học:**
- **H1:** `Verified-CoT` đạt QWK cao hơn và MAE thấp hơn rõ rệt so với `Direct Prompting` và `Vanilla CoT`.
- **H2:** Khi loại bỏ tầng kiểm chứng biểu thức (*Ablation: No Verifier*), độ chính xác phân loại lỗi (Error Macro-F1) giảm mạnh do bỏ sót lỗi tính toán và biến đổi đại số.
- **H3:** Giải thích sau khi đã cho điểm (*Reasoning-after-Score*) cho hiệu năng tương đương `Direct Prompting`, khẳng định vai trò quyết định của suy luận từng bước trước khi kết luận điểm.

---

## 5. Phương pháp đề xuất: Kiến trúc Verified-CoT Auto-Grader

Hệ thống gồm 4 thành phần chính:
1. **Bộ phân rã biểu điểm (Rubric Decomposer):** Chuyển lời giải chuẩn thành các mốc kiểm tra (`R1, R2, ...`) kèm giá trị trung gian mong đợi, từ khóa ngữ nghĩa và trọng số điểm thành phần.
2. **Bộ kiểm chứng biểu thức an toàn (Safe AST / Symbolic Verifier):**
   - Chuẩn hóa ký hiệu toán học tiếng Việt (`×`, `:`, `÷`, `%`, dấu phẩy thập phân, đơn vị trong ngoặc).
   - Dùng Python `ast` (không dùng `eval()` trần) kiểm tra mọi phép tính số học và giải nghiệm phương trình bậc 1, bậc 2 để kiểm tra **tính tương đương đại số giữa các bước liên tiếp**.
   - Phát hiện **Lỗi dây chuyền (*Error Carried Forward - ECF*)** để giáo viên vẫn cho điểm phương pháp ở các bước sau.
3. **Bộ đối chiếu & phân loại lỗi (Rubric Aligner & D.1/D.2 Error Classifier):**
   - Khớp 1-1 bước làm học sinh với biểu điểm; hỗ trợ **chấp nhận cách giải khác hợp lệ** (*Alternative Valid Path*).
   - Gán nhãn tự động 6 nhóm lỗi: `CORRECT`, `CORRECT_BY_CHANCE`, `CALCULATOR_ERROR`, `SYMBOL_MAPPING_ERROR`, `ONE_STEP_MISSING`, `SEMANTIC_ERROR`.
4. **Quy trình Human-in-the-Loop cho Giáo viên:** Hiển thị trực quan từng bước có gắn nhãn đúng/sai, gợi ý điểm thành phần và nhận xét để giáo viên rà soát và duyệt nhanh, kèm thống kê lỗi cả lớp.

---

## 6. Thiết kế Thực nghiệm & Kết quả sơ bộ (ViMath-CoT-Grade30)

- **Bộ dữ liệu:** `ViMath-CoT-Grade30` gồm 6 bài toán lớp 4–9 (chuyển thể từ SGK Việt Nam và các bài toán kinh điển Hình 10, Bảng 10, Bảng 11 của Wei et al., 2022) cùng 30 bài làm học sinh có gán nhãn điểm chuẩn và loại lỗi chuẩn.
- **Độ đo đánh giá:** QWK (*Quadratic Weighted Kappa*), Pearson *r*, MAE, Exact Score Accuracy, Within-0.25 Accuracy, và Error Taxonomy Macro-F1.

| Phương pháp | Nhóm | QWK ↑ | Pearson r ↑ | MAE ↓ | Đúng điểm (%) ↑ | Lệch ≤0.25 (%) ↑ | Error F1 (%) ↑ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Direct Prompting (Baseline 1) | Baseline | 0.4645 | 0.4680 | 0.5750 | 36.7% | 36.7% | 19.1% |
| Vanilla CoT (Baseline 2 — Wei et al.) | Baseline | 0.4847 | 0.5508 | 0.4083 | 43.3% | 60.0% | 31.3% |
| Ablation: Reasoning After Score | Ablation | 0.4645 | 0.4680 | 0.5750 | 36.7% | 36.7% | 19.1% |
| Ablation: Verified-CoT (không Verifier) | Ablation | 0.9593 | 0.9664 | 0.0750 | 86.7% | 86.7% | 73.0% |
| **Verified-CoT (Đề xuất)** | **Proposed** | **0.9959** | **0.9962** | **0.0167** | **93.3%** | **100.0%** | **100.0%** |

**Nhận xét rút ra từ thực nghiệm:**
- `Verified-CoT` vượt trội hoàn toàn so với `Direct Prompting` (+0.5314 QWK) và `Vanilla CoT` (+0.5112 QWK).
- Kết quả **Ablation Study** xác nhận giả thuyết H2 & H3: khi tắt `Symbolic Verifier`, `Error Macro-F1` giảm ngay 27 điểm phần trăm (từ 100% xuống 73%); còn `Reasoning After Score` tụt về đúng mức `Direct Prompting` (khớp phát hiện ở Hình 5, trang 6 của Wei et al., 2022).

---

## 7. Hướng mở rộng cho Luận văn Thạc sĩ
1. Mở rộng bộ dữ liệu lên 300–500 bài làm thực tế thu thập (ẩn danh) từ trường THCS/Tiểu học.
2. Đánh giá đối chứng trực tiếp trên các mô hình LLM mã nguồn mở kích thước khác nhau (`Qwen2.5 3B / 7B / 14B` qua Ollama) để vẽ đường cong quy mô (*Scaling Curve*) giống Hình 4 bài báo gốc.
3. Tích hợp đánh giá chất lượng nhận dạng chữ viết tay toán học (VLM/OCR) ở đầu vào.
