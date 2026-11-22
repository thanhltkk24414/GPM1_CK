# Danh sách kiểm trước khi nộp (hạn nộp 2026-12-01)

Cập nhật 2026-11-22. Mục chưa xác minh ghi `[Kiểm tra]`. Không có mục nào dưới đây đã được nộp.

## 1. Ba file nộp

| # | File | Trạng thái |
|---|---|---|
| 1 | `K244141644_LeTranKimThanh_SSI_FinTech.zip`: mã nguồn, test, tài liệu, bảng số liệu, `data_sample/`. Tạo bằng `python scripts/make_submission.py` (ghi vào `D:\GPM1_CK_backup\submission\`, ngoài thư mục dự án). | Có script; dựng lại ngay trước ngày nộp |
| 2 | Báo cáo 8-12 trang: `K244141644_LeTranKimThanh_BaoCao.pdf` (hoặc `.docx`), tên theo chỉ định của người dùng ngày 22/11. | Phải làm tay |
| 3 | Video demo 3-5 phút: `K244141644_LeTranKimThanh_Demo.mp4` (hoặc đường dẫn video), tên theo chỉ định của người dùng ngày 22/11. | Phải làm tay |

Tên zip `K244141644_LeTranKimThanh_SSI_FinTech.zip` (thư mục gốc trong zip cùng tên) đổi từ mẫu `MSSV_HoTen_NEOAPI_FinTech.zip` của đề vì dự án dùng SSI FastConnect API V3 làm nguồn dữ liệu; **`[Kiểm tra]`** người chấm có chấp nhận tên khác mẫu của đề không (cùng vấn đề xác nhận bằng chữ về việc dùng SSI thay NEO API, `docs/design.md` mục 1). Mỗi file nộp là một file riêng, không nén báo cáo và video vào zip trừ khi đề yêu cầu `[Kiểm tra]`.

## 2. Việc còn phải làm tay

- [ ] **Báo cáo 8-12 trang** (PDF/DOCX). Số liệu lấy từ `reports/tables_*/report_tables.md` (10 bảng), không điền tay. Phải nêu: phiên 20/11 là phiên một phần (mất dữ liệu 13:00-14:18, `docs/design.md` mục 12), ngưỡng cảnh báo là tạm thời và hiệu chỉnh trong mẫu, z volume dùng N = 8 `[Giả định]`, OBI và z-score không phải tín hiệu dự báo hay bằng chứng thao túng. Đưa vào phụ lục tin nhắn của giảng viên về việc dùng SSI thay NEO API (`docs/design.md` mục 1, hiện là việc cần xác nhận bằng chữ).
- [ ] **Hiệu chỉnh ngưỡng chính thức** tối 24/11 trên các ngày 18, 19, 23, 24/11 (mục 12), rồi chạy lại `materialize` các ngày đó, rồi tạo lại bảng báo cáo và dữ liệu mẫu nếu ngưỡng đổi. `config.CALIBRATION_DATES` hiện vẫn là `("2026-11-18",)`.
- [ ] **Số phiên:** đề cần tối thiểu 5 phiên (ưu tiên 10). Đã có 18, 19, 20/11 (20/11 một phần); phiên dượt 17/11 không tính. Đếm lại các phiên thực có trước khi viết báo cáo.
- [ ] **Video demo 3-5 phút:** quay dashboard (dùng DB mẫu hoặc DB thật), cảnh báo, ghi chú gián đoạn; nêu giới hạn. Không để lộ `.env`, khóa hay token trong màn hình.
- [ ] **Đọc lại `README.md`** theo người chấm chưa biết gì: phần "Chạy thử nhanh không cần khóa SSI" chạy được từ máy sạch; không còn đoạn "chưa viết" hay đường dẫn máy cá nhân.
- [ ] Mở `docs/ui-screenshots/` và chọn ảnh cho báo cáo (sáng, tối, ghi chú gián đoạn, DB mẫu).

## 3. Kiểm tra tự động trước khi nộp

- [ ] `pytest -q` xanh và `python -m liquidity_lens.collector.main --help` nạp được.
- [ ] `git status` sạch (trừ `data/`), không có `.env` hay file `.db` trong commit.
- [ ] Dựng lại gói: `python scripts/make_submission.py` (nạp `SSI_API_KEY` và `SSI_API_SECRET` thật vào bộ nhớ để quét, không in).
- [ ] Giải nén gói vào thư mục tạm ngoài repo, tạo venv mới, `pip install -e ".[dev,app]"`, `pytest -q`, khởi động dashboard với `LL_DB_PATH=data_sample/liquidity_lens_sample.db`; không có `.env`, không có `data/`, không có mạng. Xóa thư mục tạm.
- [ ] Mở zip, xem lại danh sách file: không có `.env`, `.git`, `.venv`, `__pycache__`, `data/`, bản backup, file `.db` nào khác ngoài `data_sample/liquidity_lens_sample.db`.

## 4. Quét khóa

`scripts/make_submission.py` quét mọi file trong zip (kể cả DB mẫu, dạng nhị phân) bằng ba luật (gán khóa/secret/token có giá trị, `Bearer ...`, JWT) và tìm hai giá trị thật của `SSI_API_KEY`, `SSI_API_SECRET` trên máy. Thấy gì thì dừng, không tạo zip, chỉ in tên file và tên luật, không in giá trị. Lần dựng gần nhất: không thấy khóa hay token. Giới hạn: quét chỉ bắt dạng chuỗi đã biết; vẫn nên tự đọc lướt `.env.example` và `README.md` trước khi nộp. Khóa chỉ nằm ở `.env` (bị `.gitignore` và bị loại khỏi zip). Nếu nghi khóa từng bị lộ ở đâu đó thì đổi khóa ở SSI.

## 5. Dung lượng

| Thành phần | Dung lượng |
|---|---|
| Zip | khoảng 18 MB (nén) |
| `data_sample/liquidity_lens_sample.db` | 114,9 MB giải nén |
| Phần còn lại (src, tests, scripts, docs, bảng) | khoảng 4 MB giải nén |

Đề thi không nêu giới hạn dung lượng nộp bài; mốc 200 MB của `scripts/build_data_sample.py` là `[Giả định]` (hằng số `analytics/data_sample.MAX_BYTES`, đổi bằng `--max-mb`). Xem lại nếu hệ thống nộp bài giới hạn dung lượng file `[Kiểm tra]`; khi đó giảm `data_sample` (40 mã x 1 ngày là khoảng 53 MB, 30 mã x 1 ngày khoảng 44 MB) và sửa nhãn "18-19/11" cho khớp.
