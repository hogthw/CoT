"""
Dataset Builder for ViMath-CoT-120:
  - 12 curated Vietnamese Grade 4-9 math problems (Easy 2-step, Medium 3-step, Hard Algebra/Geometry/Work)
  - 120 realistic Vietnamese student submissions (10 per problem) across 6 classes (5A1, 5A2, 6A1, 7A1, 8A1, 9A1)
  - Balanced coverage of all 6 Wei et al. (2022) Appendix D.1 & D.2 categories:
      CORRECT (standard + alternative valid paths),
      CALCULATOR_ERROR (incl. Error Carried Forward & algebra sign slips),
      ONE_STEP_MISSING,
      SYMBOL_MAPPING_ERROR,
      CORRECT_BY_CHANCE,
      SEMANTIC_ERROR
  - Exports JSON benchmark, CSV (Excel-ready), and JSONL (Big Data / Spark ingestion ready).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

STUDENTS_POOL = [
    ("Nguyễn Minh Anh", "5A1"),
    ("Trần Gia Bảo", "5A1"),
    ("Lê Hoàng Nam", "5A1"),
    ("Phạm Thu Hà", "5A1"),
    ("Đỗ Quốc Khánh", "5A1"),
    ("Vũ Ngọc Linh", "5A2"),
    ("Bùi Đức Mạnh", "5A2"),
    ("Hoàng Thảo Vy", "5A2"),
    ("Ngô Tuấn Kiệt", "5A2"),
    ("Đặng Hải Yến", "5A2"),
    ("Lý Minh Khôi", "6A1"),
    ("Phan Khánh Chi", "6A1"),
    ("Võ Nhật Minh", "7A1"),
    ("Trịnh Bảo Ngọc", "7A1"),
    ("Dương Quang Huy", "8A1"),
    ("Mai Phương Thảo", "8A1"),
    ("Tô Anh Quân", "9A1"),
    ("Đinh Ngọc Hân", "9A1"),
]

PROBLEMS = [
    {
        "id": "P1",
        "title": "Toán lời văn nhiều bước: Cửa hàng bánh (Lớp 4–5)",
        "grade": "Lớp 4–5",
        "difficulty": "medium",
        "topic": "Số học nhiều bước",
        "max_score": 2.0,
        "expected_answer": 35000,
        "problem_text": "Lan mang theo 100000 đồng đi mua bánh. Lan mua 5 chiếc bánh mì, mỗi chiếc giá 12000 đồng và mua thêm 1 hộp sữa giá 5000 đồng. Hỏi Lan còn lại bao nhiêu tiền?",
        "reference_solution": "Số tiền Lan mua 5 chiếc bánh mì là: 5 x 12000 = 60000 (đồng)\nTổng số tiền Lan đã chi tiêu là: 60000 + 5000 = 65000 (đồng)\nSố tiền Lan còn lại là: 100000 - 65000 = 35000 (đồng)\nĐáp số: 35000 đồng.",
        "rubric": [
            {"id": "R1", "title": "Tính tiền mua 5 chiếc bánh mì (5 x 12000 = 60000)", "points": 0.5, "expected_values": [60000], "keywords": ["bánh", "tiền", "chiếc"]},
            {"id": "R2", "title": "Tính tổng số tiền đã chi (60000 + 5000 = 65000)", "points": 0.75, "expected_values": [65000], "keywords": ["tổng", "sữa", "chi", "mua"]},
            {"id": "R3", "title": "Tính số tiền còn lại (100000 - 65000 = 35000)", "points": 0.75, "expected_values": [35000], "keywords": ["còn", "lại", "tiền"]},
        ],
    },
    {
        "id": "P2",
        "title": "Tỉ số phần trăm & phí giao hàng (Lớp 5–6, chuyển thể Hình 10)",
        "grade": "Lớp 5–6",
        "difficulty": "medium",
        "topic": "Tỉ số phần trăm",
        "max_score": 2.0,
        "expected_answer": 57,
        "problem_text": "Minh đặt mua thực phẩm trực tuyến với hóa đơn ban đầu là 40 nghìn đồng. Ứng dụng giao hàng tính thêm phụ phí 25% trên hóa đơn ban đầu, phí vận chuyển 3 nghìn đồng và Minh thưởng thêm cho tài xế 4 nghìn đồng. Hỏi tổng số tiền Minh phải trả là bao nhiêu nghìn đồng?",
        "reference_solution": "Phụ phí 25% của hóa đơn ban đầu là: 40 x 25% = 10 (nghìn đồng)\nTiền hàng sau khi cộng phụ phí là: 40 + 10 = 50 (nghìn đồng)\nTổng số tiền Minh phải trả là: 50 + 3 + 4 = 57 (nghìn đồng)\nĐáp số: 57 nghìn đồng.",
        "rubric": [
            {"id": "R1", "title": "Tính phụ phí 25% hóa đơn (40 x 25% = 10)", "points": 0.75, "expected_values": [10], "keywords": ["phụ", "phí", "hóa", "đơn"]},
            {"id": "R2", "title": "Tính tiền sau phụ phí (40 + 10 = 50)", "points": 0.5, "expected_values": [50], "keywords": ["tiền", "phụ", "phí", "sau"]},
            {"id": "R3", "title": "Cộng phí vận chuyển và tiền thưởng (50 + 3 + 4 = 57)", "points": 0.75, "expected_values": [57], "keywords": ["tổng", "trả", "vận", "thưởng"]},
        ],
    },
    {
        "id": "P3",
        "title": "Phép nhân nhiều bước: Vườn hoa hồng (Lớp 4–5, chuyển thể Bảng 10)",
        "grade": "Lớp 4–5",
        "difficulty": "easy",
        "topic": "Phép nhân nhiều bước",
        "max_score": 2.0,
        "expected_answer": 600,
        "problem_text": "Bác Nam trồng 3 bụi hoa hồng. Mỗi bụi có 25 bông hoa hồng. Mỗi bông hoa có 8 cái gai. Hỏi trong vườn bác Nam có tất cả bao nhiêu cái gai hoa hồng?",
        "reference_solution": "Tổng số bông hoa hồng trong vườn là: 3 x 25 = 75 (bông)\nTổng số cái gai hoa hồng là: 75 x 8 = 600 (cái gai)\nĐáp số: 600 cái gai.",
        "rubric": [
            {"id": "R1", "title": "Tính tổng số bông hoa hồng (3 x 25 = 75)", "points": 1.0, "expected_values": [75], "keywords": ["bông", "hoa", "bụi"]},
            {"id": "R2", "title": "Tính tổng số cái gai (75 x 8 = 600)", "points": 1.0, "expected_values": [600], "keywords": ["gai", "tổng", "tất"]},
        ],
    },
    {
        "id": "P4",
        "title": "Toán Tổng – Hiệu: Đồng xu vàng và bạc (Lớp 5–6, chuyển thể Bảng 11)",
        "grade": "Lớp 5–6",
        "difficulty": "easy",
        "topic": "Tổng và hiệu",
        "max_score": 2.0,
        "expected_answer": 70,
        "problem_text": "An sưu tầm được tất cả 110 đồng xu gồm đồng xu vàng và đồng xu bạc. Biết số đồng xu vàng nhiều hơn số đồng xu bạc là 30 đồng. Hỏi An có bao nhiêu đồng xu vàng?",
        "reference_solution": "Hai lần số đồng xu vàng là: 110 + 30 = 140 (đồng)\nSố đồng xu vàng An có là: 140 : 2 = 70 (đồng)\nĐáp số: 70 đồng xu vàng.",
        "rubric": [
            {"id": "R1", "title": "Áp dụng công thức tổng + hiệu (110 + 30 = 140)", "points": 1.0, "expected_values": [140], "keywords": ["tổng", "hiệu", "lần", "vàng"]},
            {"id": "R2", "title": "Chia đôi để tìm số đồng xu vàng (140 : 2 = 70)", "points": 1.0, "expected_values": [70], "keywords": ["vàng", "đồng", "chia"]},
        ],
    },
    {
        "id": "P5",
        "title": "Toán chuyển động đều: Tàu thủy đi và về (Lớp 5–7, chuyển thể Hình 10)",
        "grade": "Lớp 5–7",
        "difficulty": "medium",
        "topic": "Chuyển động đều",
        "max_score": 2.0,
        "expected_answer": 5,
        "problem_text": "Một chiếc tàu thủy đi xuôi từ 1 giờ chiều đến 4 giờ chiều với vận tốc 10 km/giờ. Sau đó tàu quay ngược trở về điểm xuất phát với vận tốc 6 km/giờ. Hỏi thời gian tàu đi về là bao nhiêu giờ?",
        "reference_solution": "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đã đi được là: 3 x 10 = 30 (km)\nThời gian tàu quay trở về là: 30 : 6 = 5 (giờ)\nĐáp số: 5 giờ.",
        "rubric": [
            {"id": "R1", "title": "Tính thời gian tàu đi lúc đầu (4 - 1 = 3 giờ)", "points": 0.5, "expected_values": [3], "keywords": ["thời", "gian", "giờ", "đầu"]},
            {"id": "R2", "title": "Tính quãng đường tàu đi (3 x 10 = 30 km)", "points": 0.75, "expected_values": [30], "keywords": ["quãng", "đường", "km"]},
            {"id": "R3", "title": "Tính thời gian tàu quay về (30 : 6 = 5 giờ)", "points": 0.75, "expected_values": [5], "keywords": ["thời", "gian", "về", "quay"]},
        ],
    },
    {
        "id": "P6",
        "title": "Giải phương trình bậc nhất cơ bản (Đại số Lớp 8–9)",
        "grade": "Lớp 8–9",
        "difficulty": "hard",
        "topic": "Phương trình bậc nhất",
        "max_score": 2.0,
        "expected_answer": 7,
        "problem_text": "Giải phương trình tìm x biết: 2x + 6 = 20.",
        "reference_solution": "Chuyển hạng tử tự do sang vế phải: 2x = 20 - 6\nThu gọn vế phải ta được: 2x = 14\nChia cả hai vế cho 2: x = 7\nVậy x = 7.",
        "rubric": [
            {"id": "R1", "title": "Chuyển vế đúng dấu (2x = 14)", "points": 1.0, "expected_values": [7], "keywords": ["chuyển", "vế", "2x"]},
            {"id": "R2", "title": "Chia hai vế tìm nghiệm x = 7", "points": 1.0, "expected_values": [7], "keywords": ["chia", "nghiệm", "vậy"]},
        ],
    },
    {
        "id": "P7",
        "title": "Hình học phẳng: Diện tích mảnh vườn chữ nhật (Lớp 5–6)",
        "grade": "Lớp 5–6",
        "difficulty": "medium",
        "topic": "Hình học phẳng",
        "max_score": 2.0,
        "expected_answer": 180,
        "problem_text": "Một mảnh vườn hình chữ nhật có chu vi là 56 mét. Biết chiều dài là 18 mét. Tính diện tích của mảnh vườn hình chữ nhật đó (theo mét vuông).",
        "reference_solution": "Nửa chu vi mảnh vườn hình chữ nhật là: 56 : 2 = 28 (m)\nChiều rộng mảnh vườn là: 28 - 18 = 10 (m)\nDiện tích mảnh vườn hình chữ nhật là: 18 x 10 = 180 (m2)\nĐáp số: 180 m2.",
        "rubric": [
            {"id": "R1", "title": "Tính nửa chu vi (56 : 2 = 28 m)", "points": 0.5, "expected_values": [28], "keywords": ["nửa", "chu", "vi"]},
            {"id": "R2", "title": "Tính chiều rộng (28 - 18 = 10 m)", "points": 0.75, "expected_values": [10], "keywords": ["chiều", "rộng"]},
            {"id": "R3", "title": "Tính diện tích (18 x 10 = 180 m2)", "points": 0.75, "expected_values": [180], "keywords": ["diện", "tích", "vườn"]},
        ],
    },
    {
        "id": "P8",
        "title": "Toán tổ hợp đơn giản: Giải bóng rổ học sinh (Lớp 5–6, chuyển thể Hình 10)",
        "grade": "Lớp 5–6",
        "difficulty": "medium",
        "topic": "Số học nhiều bước",
        "max_score": 2.0,
        "expected_answer": 48,
        "problem_text": "Có 4 trường học tham dự giải bóng rổ. Mỗi trường cử 2 đội (1 đội nam và 1 đội nữ), mỗi đội gồm 5 vận động viên. Ngoài ra, mỗi đội còn có thêm 1 huấn luyện viên. Hỏi cả 4 trường đã cử tổng cộng bao nhiêu người?",
        "reference_solution": "Số vận động viên của mỗi trường là: 2 x 5 = 10 (người)\nTổng số người (gồm VĐV và 2 HLV) của mỗi trường là: 10 + 2 = 12 (người)\nTổng số người cả 4 trường đã cử là: 4 x 12 = 48 (người)\nĐáp số: 48 người.",
        "rubric": [
            {"id": "R1", "title": "Tính số vận động viên mỗi trường (2 x 5 = 10)", "points": 0.5, "expected_values": [10], "keywords": ["vận", "động", "viên", "trường"]},
            {"id": "R2", "title": "Cộng huấn luyện viên mỗi trường (10 + 2 = 12)", "points": 0.75, "expected_values": [12], "keywords": ["huấn", "luyện", "viên", "mỗi"]},
            {"id": "R3", "title": "Tính tổng số người cả 4 trường (4 x 12 = 48)", "points": 0.75, "expected_values": [48], "keywords": ["tổng", "cộng", "trường", "người"]},
        ],
    },
    {
        "id": "P9",
        "title": "Toán năng suất & thu nhập làm thêm (Lớp 6–7, chuyển thể Bảng 10)",
        "grade": "Lớp 6–7",
        "difficulty": "medium",
        "topic": "Năng suất và tiền công",
        "max_score": 2.0,
        "expected_answer": 4200,
        "problem_text": "Trong một tháng làm việc 4 tuần, chị Mai dạy thêm 15 giờ mỗi tuần với tiền công 40 nghìn đồng/giờ và làm trợ giảng 10 giờ mỗi tuần với tiền công 45 nghìn đồng/giờ. Hỏi tổng thu nhập cả tháng của chị Mai là bao nhiêu nghìn đồng?",
        "reference_solution": "Tổng số giờ dạy thêm trong tháng là: 4 x 15 = 60 (giờ)\nTiền công dạy thêm trong tháng là: 60 x 40 = 2400 (nghìn đồng)\nTiền công trợ giảng trong tháng là: 4 x 10 x 45 = 1800 (nghìn đồng)\nTổng thu nhập cả tháng là: 2400 + 1800 = 4200 (nghìn đồng)\nĐáp số: 4200 nghìn đồng.",
        "rubric": [
            {"id": "R1", "title": "Tính tiền công dạy thêm (60 x 40 = 2400)", "points": 0.75, "expected_values": [2400], "keywords": ["dạy", "thêm", "công"]},
            {"id": "R2", "title": "Tính tiền công trợ giảng (40 x 45 = 1800)", "points": 0.75, "expected_values": [1800], "keywords": ["trợ", "giảng", "công"]},
            {"id": "R3", "title": "Tính tổng thu nhập cả tháng (2400 + 1800 = 4200)", "points": 0.5, "expected_values": [4200], "keywords": ["tổng", "thu", "nhập"]},
        ],
    },
    {
        "id": "P10",
        "title": "Chuyển đổi đơn vị đo & phép chia: Cắt dây thép (Lớp 4–5, chuyển thể Hình 10)",
        "grade": "Lớp 4–5",
        "difficulty": "easy",
        "topic": "Đổi đơn vị đo",
        "max_score": 2.0,
        "expected_answer": 8,
        "problem_text": "Cô Hoa dùng một cuộn dây dài 4 mét để buộc giàn cà chua. Cô cắt cuộn dây đó thành các đoạn nhỏ dài 50 cm mỗi đoạn. Hỏi cô Hoa cắt được bao nhiêu đoạn dây?",
        "reference_solution": "Đổi chiều dài cuộn dây ra xăng-ti-mét: 4 x 100 = 400 (cm)\nSố đoạn dây cô Hoa cắt được là: 400 : 50 = 8 (đoạn)\nĐáp số: 8 đoạn dây.",
        "rubric": [
            {"id": "R1", "title": "Đổi 4 mét sang 400 cm (4 x 100 = 400)", "points": 1.0, "expected_values": [400], "keywords": ["đổi", "cm", "cuộn", "dây"]},
            {"id": "R2", "title": "Chia cho 50 cm để tìm số đoạn (400 : 50 = 8)", "points": 1.0, "expected_values": [8], "keywords": ["đoạn", "cắt", "dây"]},
        ],
    },
    {
        "id": "P11",
        "title": "Giải phương trình bậc nhất hai vế chứa ẩn (Đại số Lớp 8)",
        "grade": "Lớp 8",
        "difficulty": "hard",
        "topic": "Phương trình bậc nhất",
        "max_score": 2.0,
        "expected_answer": 5,
        "problem_text": "Giải phương trình tìm x biết: 5x - 7 = 2x + 8.",
        "reference_solution": "Chuyển các hạng tử chứa ẩn sang vế trái, số sang vế phải: 5x - 2x = 8 + 7\nThu gọn hai vế ta được: 3x = 15\nChia hai vế cho 3 ta được: x = 5\nVậy nghiệm phương trình là x = 5.",
        "rubric": [
            {"id": "R1", "title": "Chuyển vế và thu gọn đúng (3x = 15)", "points": 1.0, "expected_values": [5], "keywords": ["chuyển", "thu", "gọn", "3x"]},
            {"id": "R2", "title": "Tìm được nghiệm x = 5", "points": 1.0, "expected_values": [5], "keywords": ["chia", "nghiệm", "vậy"]},
        ],
    },
    {
        "id": "P12",
        "title": "Lập phương trình giải bài toán tuổi (Đại số Lớp 8–9)",
        "grade": "Lớp 8–9",
        "difficulty": "hard",
        "topic": "Giải toán bằng cách lập phương trình",
        "max_score": 2.0,
        "expected_answer": 12,
        "problem_text": "Hiện nay tuổi bố gấp 3 lần tuổi con. Biết tổng số tuổi của hai bố con là 48 tuổi. Gọi x là số tuổi của con, lập phương trình và tìm số tuổi của con hiện nay.",
        "reference_solution": "Gọi tuổi con là x, khi đó tuổi bố là 3x. Ta có phương trình: x + 3x = 48\nThu gọn vế trái ta được: 4x = 48\nChia hai vế cho 4 ta được: x = 12\nVậy hiện nay con 12 tuổi.",
        "rubric": [
            {"id": "R1", "title": "Lập đúng phương trình x + 3x = 48 (hoặc 4x = 48)", "points": 1.0, "expected_values": [12], "keywords": ["phương", "trình", "tuổi", "4x"]},
            {"id": "R2", "title": "Giải phương trình ra đúng x = 12 tuổi", "points": 1.0, "expected_values": [12], "keywords": ["chia", "con", "tuổi", "vậy"]},
        ],
    },
]


def build_submissions():
    """Return 120 labeled submissions (10 per problem across P1..P12)."""
    raw_by_problem = {
        "P1": [
            ("5A1", "Số tiền mua 5 chiếc bánh mì là: 5 x 12000 = 60000 (đồng)\nTổng số tiền Lan đã mua bánh và sữa là: 60000 + 5000 = 65000 (đồng)\nSố tiền Lan còn lại là: 100000 - 65000 = 35000 (đồng)\nĐáp số: 35000 đồng", 2.0, "CORRECT", "Lời giải chuẩn, chính xác từng bước."),
            ("5A1", "Tiền mua 5 bánh mì là: 5 x 12000 = 60000 (đồng)\nSau khi mua bánh mì Lan còn lại: 100000 - 60000 = 40000 (đồng)\nSau khi mua thêm sữa Lan còn lại: 40000 - 5000 = 35000 (đồng)\nĐáp số: 35000 đồng", 2.0, "CORRECT", "Cách giải khác hợp lệ (trừ lần lượt)."),
            ("5A1", "Số tiền mua 5 chiếc bánh mì là: 5 x 12000 = 50000 (đồng)\nTổng số tiền Lan đã chi là: 50000 + 5000 = 55000 (đồng)\nSố tiền Lan còn lại là: 100000 - 55000 = 45000 (đồng)\nĐáp số: 45000 đồng", 1.25, "CALCULATOR_ERROR", "Sai tính toán bước 1 (5x12000=50000), bước 2-3 đúng theo lỗi dây chuyền (ECF)."),
            ("5A1", "Số tiền mua 5 bánh mì là: 5 x 12000 = 60000 (đồng)\nTổng số tiền đã chi là: 60000 + 5000 = 65000 (đồng)\nSố tiền còn lại là: 100000 - 65000 = 45000 (đồng)\nĐáp số: 45000 đồng", 1.75, "CALCULATOR_ERROR", "Đúng bước 1-2, sai phép trừ cuối (100000 - 65000 = 45000)."),
            ("5A1", "Số tiền mua 5 chiếc bánh mì là: 5 x 12000 = 60000 (đồng)\nTổng số tiền Lan đã chi mua bánh và sữa là: 60000 + 5000 = 65000 (đồng)\nĐáp số: 65000 đồng", 1.25, "ONE_STEP_MISSING", "Làm đúng 2 bước đầu nhưng quên bước trừ để tìm tiền còn lại."),
            ("5A2", "Số tiền mua bánh mì là: 5 x 12000 = 60000 (đồng)\nTổng số tiền đã chi là: 60000 + 12000 = 72000 (đồng)\nĐáp số: 72000 đồng", 0.5, "SYMBOL_MAPPING_ERROR", "Gán nhầm giá sữa 5000 thành giá bánh 12000."),
            ("5A2", "Đáp số: 35000 đồng", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số cuối, không có lập luận trung gian."),
            ("5A2", "Ta lấy 100000 - 65000 = 35000 (đồng)\nĐáp số: 35000 đồng", 0.5, "CORRECT_BY_CHANCE", "Tự nhiên xuất hiện số 65000 không chứng minh từ dữ kiện đề."),
            ("5A2", "Tổng số tiền là: 100000 + 12000 = 112000 (đồng)\nSố tiền còn lại là: 112000 + 5000 = 117000 (đồng)\nĐáp số: 117000 đồng", 0.0, "SEMANTIC_ERROR", "Cộng dồn tiền thay vì nhân số lượng và trừ chi tiêu."),
            ("5A2", "Giá một chiếc bánh và sữa là: 12000 + 5000 = 17000 (đồng)\nSố tiền Lan còn lại là: 100000 - 17000 = 83000 (đồng)\nĐáp số: 83000 đồng", 0.0, "SEMANTIC_ERROR", "Hiểu sai đề: chỉ tính tiền 1 chiếc bánh mì thay vì 5 chiếc."),
        ],
        "P2": [
            ("5A1", "Phụ phí 25% của hóa đơn là: 40 x 25% = 10 (nghìn đồng)\nTiền hàng sau phụ phí là: 40 + 10 = 50 (nghìn đồng)\nTổng số tiền Minh phải trả là: 50 + 3 + 4 = 57 (nghìn đồng)\nĐáp số: 57 nghìn đồng", 2.0, "CORRECT", "Chính xác hoàn toàn."),
            ("5A1", "Tiền hàng kèm 25% phụ phí là: 40 x 1.25 = 50 (nghìn đồng)\nTổng phí giao hàng và tiền thưởng là: 3 + 4 = 7 (nghìn đồng)\nTổng số tiền Minh phải trả là: 50 + 7 = 57 (nghìn đồng)\nĐáp số: 57 nghìn đồng", 2.0, "CORRECT", "Cách giải khác hợp lệ (nhân hệ số 1.25)."),
            ("5A1", "Phụ phí 25% của hóa đơn là: 40 x 25% = 12 (nghìn đồng)\nTiền hàng sau phụ phí là: 40 + 12 = 52 (nghìn đồng)\nTổng số tiền Minh trả là: 52 + 3 + 4 = 59 (nghìn đồng)\nĐáp số: 59 nghìn đồng", 1.5, "CALCULATOR_ERROR", "Sai phép tính phần trăm bước 1 (ra 12 thay vì 10), bước sau đúng theo ECF."),
            ("5A1", "Phụ phí 25% của hóa đơn là: 40 x 25% = 10 (nghìn đồng)\nTiền hàng sau phụ phí là: 40 + 10 = 50 (nghìn đồng)\nTổng số tiền Minh phải trả là: 50 + 3 + 4 = 58 (nghìn đồng)\nĐáp số: 58 nghìn đồng", 1.75, "CALCULATOR_ERROR", "Cộng nhầm ở bước cuối (50 + 3 + 4 = 58)."),
            ("5A1", "Phụ phí 25% trên hóa đơn là: 40 x 25% = 10 (nghìn đồng)\nTiền hàng sau phụ phí là: 40 + 10 = 50 (nghìn đồng)\nCộng thêm phí vận chuyển Minh phải trả là: 50 + 3 = 53 (nghìn đồng)\nĐáp số: 53 nghìn đồng", 1.25, "ONE_STEP_MISSING", "Bỏ sót khoản thưởng 4 nghìn đồng (lỗi PaLM 62B ở Hình 10 bài báo gốc)."),
            ("5A2", "Phụ phí 25% trên hóa đơn là: 40 x 25% = 10 (nghìn đồng)\nTiền sau phụ phí cộng tiền thưởng là: 40 + 4 = 44 (nghìn đồng)\nĐáp số: 44 nghìn đồng", 0.75, "SYMBOL_MAPPING_ERROR", "Bước 1 đúng, bước 2 thay nhầm phụ phí 10 thành 4."),
            ("5A2", "Ta lấy 40 + 25 - 8 = 57 (nghìn đồng)\nVậy Minh phải trả 57 nghìn đồng.", 0.5, "CORRECT_BY_CHANCE", "Đáp số trùng 57 nhưng phép tính vô nghĩa."),
            ("5A2", "Đáp số: 57 nghìn đồng", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số cuối."),
            ("5A2", "Phụ phí 25% cộng vào là: 40 + 25 = 65 (nghìn đồng)\nTổng số tiền phải trả là: 65 + 3 + 4 = 72 (nghìn đồng)\nĐáp số: 72 nghìn đồng", 0.0, "SEMANTIC_ERROR", "Hiểu sai 25% là cộng thẳng 25 nghìn đồng."),
            ("5A2", "Tiền phải trả là: 40 - 3 - 4 = 33 (nghìn đồng)\nĐáp số: 33 nghìn đồng", 0.0, "SEMANTIC_ERROR", "Trừ ngược các khoản phí thay vì cộng thêm."),
        ],
        "P3": [
            ("5A2", "Số bông hoa hồng trong vườn là: 3 x 25 = 75 (bông)\nTổng số cái gai hoa hồng là: 75 x 8 = 600 (cái gai)\nĐáp số: 600 cái gai", 2.0, "CORRECT", "Đúng hoàn toàn."),
            ("5A2", "Số gai trên một bụi hoa hồng là: 25 x 8 = 200 (cái gai)\nTổng số cái gai trên 3 bụi là: 200 x 3 = 600 (cái gai)\nĐáp số: 600 cái gai", 2.0, "CORRECT", "Cách giải khác hợp lệ (tính số gai mỗi bụi trước)."),
            ("5A2", "Số bông hoa hồng là: 3 x 25 = 75 (bông)\nTổng số cái gai hoa hồng là: 75 x 8 = 300 (cái gai)\nĐáp số: 300 cái gai", 1.5, "CALCULATOR_ERROR", "Chuyển thể Bảng 10 bài báo gốc: đúng lập luận nhưng 75 x 8 = 300."),
            ("5A2", "Số bông hoa hồng là: 3 x 25 = 65 (bông)\nTổng số cái gai là: 65 x 8 = 520 (cái gai)\nĐáp số: 520 cái gai", 1.25, "CALCULATOR_ERROR", "Nhân sai bước 1 (3 x 25 = 65), bước 2 đúng theo ECF."),
            ("5A2", "Tổng số bông hoa hồng trong vườn là: 3 x 25 = 75 (bông)\nĐáp số: 75 cái gai", 1.0, "ONE_STEP_MISSING", "Đúng bước 1 nhưng quên nhân 8 gai mỗi bông."),
            ("5A1", "Số bông hoa hồng trong vườn là: 3 x 25 = 75 (bông)\nĐáp số: 75 bông", 1.0, "ONE_STEP_MISSING", "Chỉ tìm số bông hoa mà chưa tìm số gai."),
            ("5A1", "Vậy vườn có tất cả 600 cái gai.", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số cuối."),
            ("5A1", "Ta lấy 25 x 24 = 600 (cái gai)\nĐáp số: 600 cái gai", 0.5, "CORRECT_BY_CHANCE", "Thiếu bước giải thích số 24 lấy từ đâu."),
            ("5A1", "Số bông hoa hồng là: 3 + 25 = 28 (bông)\nTổng số cái gai là: 28 + 8 = 36 (cái gai)\nĐáp số: 36 cái gai", 0.0, "SEMANTIC_ERROR", "Dùng phép cộng thay vì phép nhân."),
            ("5A1", "Tổng số cái gai là: 25 - 8 - 3 = 14 (cái gai)\nĐáp số: 14 cái gai", 0.0, "SEMANTIC_ERROR", "Hiểu sai hoàn toàn quan hệ nhân giữa các đại lượng."),
        ],
        "P4": [
            ("6A1", "Hai lần số đồng xu vàng là: 110 + 30 = 140 (đồng)\nSố đồng xu vàng An có là: 140 : 2 = 70 (đồng)\nĐáp số: 70 đồng xu vàng", 2.0, "CORRECT", "Đúng chuẩn công thức tổng hiệu."),
            ("6A1", "Hai lần số đồng xu bạc là: 110 - 30 = 80 (đồng)\nSố đồng xu bạc là: 80 : 2 = 40 (đồng)\nSố đồng xu vàng là: 40 + 30 = 70 (đồng)\nĐáp số: 70 đồng xu vàng", 2.0, "CORRECT", "Cách giải khác hợp lệ (tìm số bé trước rồi cộng hiệu)."),
            ("6A1", "Hai lần số đồng xu vàng là: 110 + 30 = 140 (đồng)\nSố đồng xu vàng là: 140 : 2 = 60 (đồng)\nĐáp số: 60 đồng xu vàng", 1.5, "CALCULATOR_ERROR", "Bước 1 đúng, bước 2 chia nhầm 140 : 2 = 60."),
            ("6A1", "Hai lần số đồng xu vàng là: 110 + 30 = 150 (đồng)\nSố đồng xu vàng là: 150 : 2 = 75 (đồng)\nĐáp số: 75 đồng xu vàng", 1.25, "CALCULATOR_ERROR", "Cộng nhầm 110 + 30 = 150, bước 2 chia đúng theo ECF."),
            ("6A1", "Hai lần số đồng xu vàng là: 110 + 30 = 140 (đồng)\nĐáp số: 140 đồng xu vàng", 1.0, "ONE_STEP_MISSING", "Quên chia đôi ở bước cuối."),
            ("6A1", "Tổng và hiệu là: 110 + 30 = 140 (đồng)\nVậy An có 140 đồng xu vàng.", 1.0, "ONE_STEP_MISSING", "Thiếu bước chia 2."),
            ("6A1", "Đáp số: 70 đồng xu vàng", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số."),
            ("6A1", "Ta lấy 110 - 40 = 70 (đồng)\nĐáp số: 70 đồng xu vàng", 0.5, "CORRECT_BY_CHANCE", "Đáp số đúng nhưng tự bịa số 40 không lập luận."),
            ("6A1", "Số đồng xu bạc là: 110 - 30 = 80 (đồng)\nSố đồng xu vàng là: 110 - 80 = 30 (đồng)\nĐáp số: 30 đồng xu vàng", 0.0, "SEMANTIC_ERROR", "Chuyển thể Bảng 11 bài báo gốc: quên chia 2 khi tìm tổng-hiệu."),
            ("6A1", "Số đồng xu vàng là: 110 : 2 = 55 (đồng)\nĐáp số: 55 đồng xu vàng", 0.0, "SEMANTIC_ERROR", "Bỏ qua dữ kiện chênh lệch 30 đồng xu."),
        ],
        "P5": [
            ("7A1", "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đã đi là: 3 x 10 = 30 (km)\nThời gian tàu quay trở về là: 30 : 6 = 5 (giờ)\nĐáp số: 5 giờ", 2.0, "CORRECT", "Đúng hoàn toàn."),
            ("7A1", "Tàu đi từ 1 giờ đến 4 giờ hết: 4 - 1 = 3 (giờ)\nĐộ dài quãng đường xuôi là: 10 x 3 = 30 (km)\nLúc về tàu đi hết thời gian: 30 : 6 = 5 (giờ)\nĐáp số: 5 giờ", 2.0, "CORRECT", "Cách diễn đạt khác nhưng chính xác từng bước."),
            ("7A1", "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đi được là: 3 x 10 = 30 (km)\nThời gian tàu quay về là: 30 : 6 = 6 (giờ)\nĐáp số: 6 giờ", 1.75, "CALCULATOR_ERROR", "Chia sai ở bước cuối (30 : 6 = 6)."),
            ("7A1", "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đi là: 3 x 10 = 36 (km)\nThời gian tàu quay về là: 36 : 6 = 6 (giờ)\nĐáp số: 6 giờ", 1.5, "CALCULATOR_ERROR", "Nhân sai bước 2 (3 x 10 = 36), bước 3 tính đúng theo ECF."),
            ("7A1", "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đã đi là: 3 x 10 = 30 (km)\nĐáp số: 30 giờ", 1.25, "ONE_STEP_MISSING", "Thiếu bước chia cho vận tốc lúc về."),
            ("7A1", "Thời gian tàu đi lúc đầu là: 4 - 1 = 3 (giờ)\nQuãng đường tàu đi được là: 3 x 6 = 18 (km)\nĐáp số: 18 giờ", 0.5, "SYMBOL_MAPPING_ERROR", "Chuyển thể Hình 10 (lỗi PaLM 62B): nhầm vận tốc về 6 thay vì 10."),
            ("7A1", "Ta lấy 10 - 6 + 1 = 5 (giờ)\nĐáp số: 5 giờ", 0.5, "CORRECT_BY_CHANCE", "Trùng đáp số 5 nhưng công thức hoàn toàn sai."),
            ("7A1", "Đáp số: 5 giờ", 0.5, "CORRECT_BY_CHANCE", "Không có bước lập luận."),
            ("7A1", "Thời gian đi về là: 10 + 6 = 16 (giờ)\nĐáp số: 16 giờ", 0.0, "SEMANTIC_ERROR", "Cộng hai vận tốc ra thời gian."),
            ("7A1", "Quãng đường là: 4 x 6 = 24 (km)\nThời gian về là: 24 : 10 = 2.4 (giờ)\nĐáp số: 2.4 giờ", 0.0, "SEMANTIC_ERROR", "Sai cả thời gian đi lẫn đảo ngược vận tốc đi và về."),
        ],
        "P6": [
            ("8A1", "Ta có phương trình: 2x + 6 = 20\nChuyển vế sang phải: 2x = 20 - 6\nThu gọn ta được: 2x = 14\nChia cả hai vế cho 2: x = 7\nVậy nghiệm của phương trình là x = 7.", 2.0, "CORRECT", "Biến đổi tương đương chuẩn."),
            ("8A1", "Chia cả hai vế cho 2 ta được: x + 3 = 10\nChuyển vế suy ra: x = 7\nVậy x = 7.", 2.0, "CORRECT", "Cách giải khác hợp lệ (chia 2 trước)."),
            ("8A1", "Ta có: 2x + 6 = 20\nChuyển vế: 2x = 26\nChia hai vế cho 2: x = 13\nVậy x = 13.", 0.0, "CALCULATOR_ERROR", "Chuyển vế quên đổi dấu (+6 không đổi thành -6)."),
            ("8A1", "Ta có: 2x + 6 = 20\nChuyển vế: 2x = 14\nChia hai vế cho 2: x = 8\nVậy x = 8.", 1.0, "CALCULATOR_ERROR", "Chuyển vế đúng (2x = 14), bước chia 14:2 sai ra 8."),
            ("8A1", "Ta có: 2x + 6 = 20\nChuyển vế ta được: 2x = 14\nVậy phương trình có 2x = 14.", 1.0, "ONE_STEP_MISSING", "Dừng lại ở 2x = 14, quên chia 2 tìm x."),
            ("8A1", "Chuyển vế: 2x = 20 - 6\nVậy x = 14.", 1.0, "CALCULATOR_ERROR", "Biến đổi từ 2x = 14 sang x = 14 sai."),
            ("8A1", "Vậy x = 7.", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi nghiệm, không trình bày bước giải."),
            ("8A1", "Thử nhẩm thấy 2x + 6 = 20 nên đáp số là 7.", 0.5, "CORRECT_BY_CHANCE", "Không có biến đổi đại số trung gian."),
            ("8A1", "Ta lấy 20 + 6 + 2 = 28\nVậy x = 28.", 0.0, "SEMANTIC_ERROR", "Không biết cách giải phương trình bậc nhất."),
            ("8A1", "Ta lấy 20 - 2 = 18\nVậy x = 18.", 0.0, "SEMANTIC_ERROR", "Lập luận đại số sai hoàn toàn."),
        ],
        "P7": [
            ("6A1", "Nửa chu vi mảnh vườn hình chữ nhật là: 56 : 2 = 28 (m)\nChiều rộng mảnh vườn là: 28 - 18 = 10 (m)\nDiện tích mảnh vườn là: 18 x 10 = 180 (m2)\nĐáp số: 180 m2", 2.0, "CORRECT", "Chính xác từng bước."),
            ("6A1", "Hai lần chiều dài mảnh vườn là: 18 x 2 = 36 (m)\nHai lần chiều rộng là: 56 - 36 = 20 (m)\nChiều rộng mảnh vườn là: 20 : 2 = 10 (m)\nDiện tích mảnh vườn là: 18 x 10 = 180 (m2)\nĐáp số: 180 m2", 2.0, "CORRECT", "Cách giải khác hợp lệ (tính 2 lần chiều dài trước)."),
            ("6A1", "Nửa chu vi mảnh vườn là: 56 : 2 = 26 (m)\nChiều rộng mảnh vườn là: 26 - 18 = 8 (m)\nDiện tích mảnh vườn là: 18 x 8 = 144 (m2)\nĐáp số: 144 m2", 1.25, "CALCULATOR_ERROR", "Chia nhầm nửa chu vi (56:2=26), bước 2-3 đúng theo ECF."),
            ("6A1", "Nửa chu vi mảnh vườn là: 56 : 2 = 28 (m)\nChiều rộng mảnh vườn là: 28 - 18 = 10 (m)\nDiện tích mảnh vườn là: 18 x 10 = 190 (m2)\nĐáp số: 190 m2", 1.75, "CALCULATOR_ERROR", "Nhân nhầm bước cuối (18 x 10 = 190)."),
            ("6A1", "Nửa chu vi mảnh vườn là: 56 : 2 = 28 (m)\nChiều rộng mảnh vườn là: 28 - 18 = 10 (m)\nĐáp số: 10 m2", 1.25, "ONE_STEP_MISSING", "Tìm đúng chiều rộng nhưng quên bước tính diện tích."),
            ("6A1", "Nửa chu vi mảnh vườn là: 56 : 2 = 28 (m)\nChiều rộng mảnh vườn là: 56 - 18 = 38 (m)\nĐáp số: 38 m", 0.5, "SYMBOL_MAPPING_ERROR", "Tính đúng nửa chu vi 28 nhưng khi trừ lại lấy nhầm chu vi 56."),
            ("6A1", "Đáp số: 180 m2", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số."),
            ("6A1", "Ta lấy 18 x 10 = 180 (m2)\nĐáp số: 180 m2", 0.5, "CORRECT_BY_CHANCE", "Thiếu chứng minh chiều rộng bằng 10 m."),
            ("6A1", "Chiều rộng mảnh vườn là: 56 - 18 = 38 (m)\nDiện tích là: 38 x 18 = 684 (m2)\nĐáp số: 684 m2", 0.0, "SEMANTIC_ERROR", "Quên chia đôi chu vi trước khi trừ chiều dài."),
            ("6A1", "Diện tích mảnh vườn là: 56 x 18 = 1008 (m2)\nĐáp số: 1008 m2", 0.0, "SEMANTIC_ERROR", "Nhầm chu vi là chiều rộng."),
        ],
        "P8": [
            ("5A1", "Số vận động viên của mỗi trường là: 2 x 5 = 10 (người)\nTổng số người mỗi trường cử là: 10 + 2 = 12 (người)\nTổng số người cả 4 trường đã cử là: 4 x 12 = 48 (người)\nĐáp số: 48 người", 2.0, "CORRECT", "Chính xác hoàn toàn."),
            ("5A1", "Tổng số đội của 4 trường là: 4 x 2 = 8 (đội)\nMỗi đội gồm VĐV và HLV có số người là: 5 + 1 = 6 (người)\nTổng số người cả 4 trường cử là: 8 x 6 = 48 (người)\nĐáp số: 48 người", 2.0, "CORRECT", "Cách giải khác hợp lệ (tính tổng số đội trước)."),
            ("5A1", "Số vận động viên mỗi trường là: 2 x 5 = 10 (người)\nTổng số người mỗi trường là: 10 + 2 = 12 (người)\nTổng số người cả 4 trường là: 4 x 12 = 44 (người)\nĐáp số: 44 người", 1.75, "CALCULATOR_ERROR", "Nhân nhầm ở bước cuối (4 x 12 = 44)."),
            ("5A1", "Số vận động viên mỗi trường là: 2 x 5 = 12 (người)\nTổng số người mỗi trường là: 12 + 2 = 14 (người)\nTổng số người cả 4 trường là: 4 x 14 = 56 (người)\nĐáp số: 56 người", 1.25, "CALCULATOR_ERROR", "Sai phép nhân bước 1 (2x5=12), bước sau tính đúng theo ECF."),
            ("5A1", "Số vận động viên của mỗi trường là: 2 x 5 = 10 (người)\nTổng số người của mỗi trường là: 10 + 2 = 12 (người)\nĐáp số: 12 người", 1.25, "ONE_STEP_MISSING", "Quên nhân với 4 trường ở bước cuối."),
            ("5A1", "Số vận động viên mỗi trường là: 2 x 5 = 10 (người)\nTổng số người mỗi trường là: 10 + 4 = 14 (người)\nĐáp số: 14 người", 0.5, "SYMBOL_MAPPING_ERROR", "Gán nhầm 4 trường thành 4 huấn luyện viên của mỗi trường."),
            ("5A1", "Đáp số: 48 người", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số."),
            ("5A1", "Ta lấy 40 + 8 = 48 (người)\nĐáp số: 48 người", 0.5, "CORRECT_BY_CHANCE", "Không giải thích 40 và 8 tính từ đâu."),
            ("5A1", "Tổng số người là: 4 + 2 + 5 + 1 = 12 (người)\nĐáp số: 12 người", 0.0, "SEMANTIC_ERROR", "Cộng tất cả các số trong đề bài."),
            ("5A1", "Tổng số vận động viên là: 4 x 5 = 20 (người)\nTổng số người là: 20 + 4 = 24 (người)\nĐáp số: 24 người", 0.0, "SEMANTIC_ERROR", "Hiểu sai mỗi trường chỉ có 1 đội thay vì 2 đội."),
        ],
        "P9": [
            ("7A1", "Số giờ dạy thêm cả tháng là: 4 x 15 = 60 (giờ)\nTiền công dạy thêm là: 60 x 40 = 2400 (nghìn đồng)\nTiền công trợ giảng là: 4 x 10 x 45 = 1800 (nghìn đồng)\nTổng thu nhập cả tháng là: 2400 + 1800 = 4200 (nghìn đồng)\nĐáp số: 4200 nghìn đồng", 2.0, "CORRECT", "Chính xác hoàn toàn."),
            ("7A1", "Tiền công dạy thêm một tuần là: 15 x 40 = 600 (nghìn đồng)\nTiền công trợ giảng một tuần là: 10 x 45 = 450 (nghìn đồng)\nTổng thu nhập một tuần là: 600 + 450 = 1050 (nghìn đồng)\nTổng thu nhập cả tháng 4 tuần là: 1050 x 4 = 4200 (nghìn đồng)\nĐáp số: 4200 nghìn đồng", 2.0, "CORRECT", "Cách giải khác hợp lệ (tính thu nhập 1 tuần trước rồi nhân 4)."),
            ("7A1", "Tiền công dạy thêm là: 4 x 15 x 40 = 2400 (nghìn đồng)\nTiền công trợ giảng là: 4 x 10 x 45 = 1800 (nghìn đồng)\nTổng thu nhập là: 2400 + 1800 = 4100 (nghìn đồng)\nĐáp số: 4100 nghìn đồng", 1.75, "CALCULATOR_ERROR", "Cộng nhầm ở bước cuối (2400 + 1800 = 4100)."),
            ("7A1", "Tiền công dạy thêm là: 4 x 15 x 40 = 2000 (nghìn đồng)\nTiền công trợ giảng là: 4 x 10 x 45 = 1800 (nghìn đồng)\nTổng thu nhập là: 2000 + 1800 = 3800 (nghìn đồng)\nĐáp số: 3800 nghìn đồng", 1.5, "CALCULATOR_ERROR", "Tính sai tiền công dạy thêm (ra 2000 thay vì 2400), bước sau đúng theo ECF."),
            ("7A1", "Tiền công dạy thêm trong tháng là: 4 x 15 x 40 = 2400 (nghìn đồng)\nTiền công trợ giảng trong tháng là: 4 x 10 x 45 = 1800 (nghìn đồng)\nĐáp số: 1800 nghìn đồng", 1.5, "ONE_STEP_MISSING", "Tính đúng hai khoản nhưng quên cộng tổng thu nhập."),
            ("7A1", "Tiền công dạy thêm trong tháng là: 4 x 15 x 40 = 2400 (nghìn đồng)\nTiền công trợ giảng là: 10 x 45 = 450 (nghìn đồng)\nĐáp số: 450 nghìn đồng", 0.75, "SYMBOL_MAPPING_ERROR", "Quên nhân 4 tuần cho khoản trợ giảng (gán sai hệ số thời gian)."),
            ("7A1", "Đáp số: 4200 nghìn đồng", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số."),
            ("7A1", "Ta có 2400 + 1800 = 4200 (nghìn đồng)\nĐáp số: 4200 nghìn đồng", 0.5, "CORRECT_BY_CHANCE", "Không trình bày cách tính ra 2400 và 1800."),
            ("7A1", "Tổng thu nhập là: 15 x 40 + 10 x 45 = 1050 (nghìn đồng)\nĐáp số: 1050 nghìn đồng", 0.0, "SEMANTIC_ERROR", "Chỉ tính thu nhập 1 tuần thay vì cả tháng 4 tuần."),
            ("7A1", "Tổng tiền công là: 40 + 45 = 85 (nghìn đồng)\nĐáp số: 85 nghìn đồng", 0.0, "SEMANTIC_ERROR", "Cộng hai đơn giá thay vì nhân số giờ và số tuần."),
        ],
        "P10": [
            ("5A2", "Đổi chiều dài cuộn dây ra cm: 4 x 100 = 400 (cm)\nSố đoạn dây cô Hoa cắt được là: 400 : 50 = 8 (đoạn)\nĐáp số: 8 đoạn dây", 2.0, "CORRECT", "Chuyển thể Hình 10: đổi đơn vị chuẩn và chia chính xác."),
            ("5A2", "Đổi 50 cm sang mét là: 50 : 100 = 0.5 (m)\nSố đoạn dây cắt được là: 4 : 0.5 = 8 (đoạn)\nĐáp số: 8 đoạn dây", 2.0, "CORRECT", "Cách giải khác hợp lệ (đổi cm sang mét)."),
            ("5A2", "Đổi chiều dài cuộn dây ra cm: 4 x 100 = 400 (cm)\nSố đoạn dây cô Hoa cắt được là: 400 : 50 = 6 (đoạn)\nĐáp số: 6 đoạn dây", 1.5, "CALCULATOR_ERROR", "Đổi đơn vị đúng nhưng chia sai 400 : 50 = 6."),
            ("5A2", "Đổi chiều dài cuộn dây ra cm: 4 x 100 = 450 (cm)\nSố đoạn dây cắt được là: 450 : 50 = 9 (đoạn)\nĐáp số: 9 đoạn dây", 1.25, "CALCULATOR_ERROR", "Nhân nhầm bước đổi đơn vị (4x100=450), bước 2 đúng theo ECF."),
            ("5A2", "Đổi chiều dài cuộn dây ra cm: 4 x 100 = 400 (cm)\nĐáp số: 400 đoạn dây", 1.0, "ONE_STEP_MISSING", "Mới đổi đơn vị xong thì dừng, quên chia cho 50."),
            ("5A2", "Đổi 4 m ra cm là: 4 x 100 = 400 (cm)\nVậy cuộn dây dài 400 cm.", 1.0, "ONE_STEP_MISSING", "Thiếu bước chia tìm số đoạn."),
            ("5A2", "Đáp số: 8 đoạn dây", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số."),
            ("5A2", "Ta lấy 4 + 4 = 8 (đoạn)\nĐáp số: 8 đoạn dây", 0.5, "CORRECT_BY_CHANCE", "Trùng đáp số 8 nhưng phép tính sai bản chất."),
            ("5A2", "Số đoạn dây cắt được là: 4 x 50 = 200 (đoạn)\nĐáp số: 200 đoạn dây", 0.0, "SEMANTIC_ERROR", "Lỗi kinh điển Hình 10 bài báo gốc: quên đổi đơn vị và nhân ngược."),
            ("5A2", "Số đoạn dây là: 50 - 4 = 46 (đoạn)\nĐáp số: 46 đoạn dây", 0.0, "SEMANTIC_ERROR", "Trừ hai đại lượng khác đơn vị."),
        ],
        "P11": [
            ("8A1", "Ta có phương trình: 5x - 7 = 2x + 8\nChuyển vế và thu gọn ta được: 3x = 15\nChia cả hai vế cho 3 ta được: x = 5\nVậy nghiệm phương trình là x = 5.", 2.0, "CORRECT", "Chuyển vế đổi dấu và giải đúng."),
            ("8A1", "Ta có: 5x - 7 = 2x + 8\nChuyển ẩn sang trái: 5x - 2x = 8 + 7\nThu gọn: 3x = 15\nChia 3: x = 5\nVậy x = 5.", 2.0, "CORRECT", "Đầy đủ từng bước biến đổi tương đương."),
            ("8A1", "Ta có: 5x - 7 = 2x + 8\nChuyển vế: 3x = 1\nChia hai vế cho 3: x = 0.33\nVậy x = 0.33.", 0.0, "CALCULATOR_ERROR", "Chuyển -7 sang phải nhưng không đổi dấu (8 - 7 = 1)."),
            ("8A1", "Ta có: 5x - 7 = 2x + 8\nChuyển vế thu gọn: 3x = 15\nChia hai vế cho 3: x = 4\nVậy x = 4.", 1.0, "CALCULATOR_ERROR", "Chuyển vế đúng (3x=15) nhưng chia nhầm 15:3 = 4."),
            ("8A1", "Ta có: 5x - 7 = 2x + 8\nChuyển vế và thu gọn ta được: 3x = 15\nVậy 3x = 15.", 1.0, "ONE_STEP_MISSING", "Thu gọn đúng 3x = 15 nhưng quên chia 3."),
            ("8A1", "Ta có: 5x - 7 = 2x + 8\nChuyển vế: 7x = 15\nVậy x = 15/7.", 0.0, "CALCULATOR_ERROR", "Chuyển 2x sang trái quên đổi dấu nên thành 7x."),
            ("8A1", "Vậy x = 5.", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi nghiệm cuối."),
            ("8A1", "Nhẩm nhanh ra đáp số x = 5.", 0.5, "CORRECT_BY_CHANCE", "Thiếu bước biến đổi đại số."),
            ("8A1", "Ta lấy 8 + 7 + 5 + 2 = 22\nVậy x = 22.", 0.0, "SEMANTIC_ERROR", "Cộng tất cả hệ số, không biết giải phương trình."),
            ("8A1", "Ta lấy 5 - 2 = 3\nVậy x = 3.", 0.0, "SEMANTIC_ERROR", "Bỏ qua hoàn toàn các hằng số tự do."),
        ],
        "P12": [
            ("9A1", "Gọi tuổi con là x, tuổi bố là 3x. Ta có phương trình: x + 3x = 48\nThu gọn ta được: 4x = 48\nChia hai vế cho 4 ta được: x = 12\nVậy hiện nay con 12 tuổi.", 2.0, "CORRECT", "Lập và giải phương trình chuẩn xác."),
            ("9A1", "Tổng số phần bằng nhau là: 1 + 3 = 4 (phần)\nTuổi con hiện nay là: 48 : 4 = 12 (tuổi)\nĐáp số: 12 tuổi.", 2.0, "CORRECT", "Cách giải khác hợp lệ (tổng-tỉ) ra đúng đáp số."),
            ("9A1", "Lập phương trình: x + 3x = 48\nThu gọn: 4x = 48\nChia hai vế cho 4: x = 14\nVậy con 14 tuổi.", 1.0, "CALCULATOR_ERROR", "Lập phương trình đúng nhưng chia sai 48 : 4 = 14."),
            ("9A1", "Lập phương trình: x + 3x = 48\nThu gọn: 3x = 48\nChia hai vế cho 3: x = 16\nVậy con 16 tuổi.", 1.0, "CALCULATOR_ERROR", "Lập đúng x + 3x = 48 nhưng thu gọn sai thành 3x = 48."),
            ("9A1", "Gọi tuổi con là x, tuổi bố là 3x.\nTa lập được phương trình: x + 3x = 48\nThu gọn: 4x = 48.", 1.0, "ONE_STEP_MISSING", "Mới lập và thu gọn đến 4x = 48, chưa tìm ra x."),
            ("9A1", "Ta có phương trình tuổi hai bố con là: 4x = 48.", 1.0, "ONE_STEP_MISSING", "Thiếu bước chia 4 tìm nghiệm."),
            ("9A1", "Vậy hiện nay con 12 tuổi.", 0.5, "CORRECT_BY_CHANCE", "Chỉ ghi đáp số cuối."),
            ("9A1", "Ta lấy 48 : 4 = 12 (tuổi)\nĐáp số: 12 tuổi", 0.5, "CORRECT_BY_CHANCE", "Không giải thích vì sao chia 4 (thiếu bước lập phương trình hoặc tổng số phần)."),
            ("9A1", "Tuổi con là: 48 : 3 = 16 (tuổi)\nĐáp số: 16 tuổi", 0.0, "SEMANTIC_ERROR", "Nhầm tổng tuổi hai bố con thành tuổi bố."),
            ("9A1", "Tuổi con là: 48 - 3 = 45 (tuổi)\nĐáp số: 45 tuổi", 0.0, "SEMANTIC_ERROR", "Hiểu sai gấp 3 lần thành hơn 3 tuổi."),
        ],
    }

    submissions = []
    counter = 1
    for p in PROBLEMS:
        pid = p["id"]
        entries = raw_by_problem[pid]
        for idx, (cls, sol, gt_score, gt_err, note) in enumerate(entries):
            student_name = STUDENTS_POOL[(counter - 1) % len(STUDENTS_POOL)][0]
            submissions.append(
                {
                    "id": f"S{counter:03d}",
                    "problem_id": pid,
                    "student_name": student_name,
                    "class_name": cls,
                    "student_solution": sol,
                    "ground_truth_score": gt_score,
                    "ground_truth_error": gt_err,
                    "note": note,
                }
            )
            counter += 1
    return submissions


def main() -> None:
    submissions = build_submissions()
    dataset = {
        "metadata": {
            "name": "ViMath-CoT-120",
            "version": "2.0",
            "description": "Bộ dữ liệu chuẩn 120 bài làm tự luận Toán lớp 4–9 tiếng Việt (12 đề toán, 6 lớp học, 6 nhóm lỗi theo Phụ lục D.1 & D.2 của Wei et al., NeurIPS 2022).",
            "num_problems": len(PROBLEMS),
            "num_submissions": len(submissions),
            "max_score_scale": 2.0,
            "error_classes": [
                "CORRECT",
                "CORRECT_BY_CHANCE",
                "CALCULATOR_ERROR",
                "SYMBOL_MAPPING_ERROR",
                "ONE_STEP_MISSING",
                "SEMANTIC_ERROR",
            ],
        },
        "problems": PROBLEMS,
        "submissions": submissions,
    }

    json_path = DATA_DIR / "benchmark_vn_math.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)

    # Export CSV for Excel / Data Analytics / Batch Import testing
    csv_path = DATA_DIR / "vimath_cot_120.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["id", "problem_id", "student_name", "class_name", "student_solution", "ground_truth_score", "ground_truth_error", "note"]
        )
        for s in submissions:
            writer.writerow(
                [
                    s["id"],
                    s["problem_id"],
                    s["student_name"],
                    s["class_name"],
                    s["student_solution"],
                    s["ground_truth_score"],
                    s["ground_truth_error"],
                    s["note"],
                ]
            )

    # Export JSONL for Big Data / Spark / Hive ingestion
    jsonl_path = DATA_DIR / "vimath_cot_120.jsonl"
    prob_map = {p["id"]: p for p in PROBLEMS}
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for s in submissions:
            p = prob_map[s["problem_id"]]
            rec = {
                **s,
                "grade": p["grade"],
                "difficulty": p["difficulty"],
                "topic": p["topic"],
                "expected_answer": p["expected_answer"],
                "max_score": p["max_score"],
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Generated {len(PROBLEMS)} problems & {len(submissions)} submissions.")
    print(f"Saved: {json_path}, {csv_path}, {jsonl_path}")


if __name__ == "__main__":
    main()
