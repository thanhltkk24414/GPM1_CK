# Danh sách kiểm trước khi nộp (hạn nộp 2026-12-01)

Theo dữ liệu thu đến phiên 26/11. Mục chưa xác minh ghi `[Kiểm tra]`. Không có mục nào dưới đây đã được nộp.

## 1. Các file

| # | File | Cách tạo | Nơi nộp |
|---|---|---|---|
| 1 | `K244141644_LeTranKimThanh_SSI_FinTech.zip`: mã nguồn, test, tài liệu, bảng số liệu (`reports/tables_2026-11-26/`), `data_sample/`. Không có báo cáo viết và video. | `python scripts/make_submission.py --out <thư mục mới ngoài dự án>` | Hệ thống nộp bài |
| 2 | Báo cáo 8-12 trang: `K244141644_LeTranKimThanh_BaoCao.pdf` (hoặc `.docx`) | Viết tay | Hệ thống nộp bài |
| 3 | Video demo 3-5 phút: `K244141644_LeTranKimThanh_Demo.mp4` (hoặc đường dẫn video) | Quay tay | Hệ thống nộp bài |
| 4 | DB đầy đủ không kèm `raw_message`: `liquidity_lens_full_20261126.db` (863,6 MB) | `scripts/export_full_db.py` (đã tạo) | Google Drive, link dán vào `README.md` |

Tên zip đổi từ mẫu `MSSV_HoTen_NEOAPI_FinTech.zip` của đề vì dự án dùng SSI FastConnect API V3 làm nguồn dữ liệu; `[Kiểm tra]` người chấm có chấp nhận tên khác mẫu không (cùng vấn đề xác nhận bằng chữ về việc dùng SSI thay NEO API, `docs/design.md` mục 1). Mỗi file nộp là một file riêng, không nén báo cáo và video vào zip trừ khi đề yêu cầu `[Kiểm tra]`.

## 2. Việc làm tay, theo thứ tự

1. [ ] **Tải DB đầy đủ lên Google Drive**, đặt quyền xem cho người chấm. Tải ngược về một bản và so SHA-256 với giá trị trong `README.md` (`Get-FileHash <tệp> -Algorithm SHA256`).
2. [ ] **Dán link Drive** vào `README.md` ở chỗ `TODO: dán link Drive`, commit.
3. [ ] **Dựng lại zip** sau bước 2 (link nằm trong `README.md` của zip), rồi làm lại mục 3 trên zip mới.
4. [ ] **Báo cáo 8-12 trang.** Số liệu lấy từ `reports/tables_2026-11-26/`, không điền tay: quy mô và chất lượng dữ liệu (bảng 01, 03, `validation/`), sự cố (`su_co/`, `total_vol_gaps/`, bảng 15), cảnh báo và ngưỡng (bảng 05, 13), đối chiếu (bảng 08), độ trễ thô (bảng 14), slippage (bảng 11, 12). Phải nêu:
   - Các phiên 18, 19, 20 (một phần), 23, 25, 26/11; 24/11 nghỉ lễ. Đề cần tối thiểu 5 phiên, ưu tiên 10.
   - Ngưỡng phương pháp variant c hiệu chỉnh trên 18, 19, 23, 25/11 (trong mẫu); 25/11 đưa vào dù đối chiếu cấp mã 0/15; đánh giá ngoài mẫu mới có 26/11.
   - z volume chỉ tính khi cửa sổ có ít nhất 8 thanh có khớp `[Giả định]`.
   - OBI và z-score không phải tín hiệu dự báo giá hay bằng chứng thao túng; không khuyến nghị mua bán.
   - Phụ lục: tin nhắn của giảng viên về việc dùng SSI thay NEO API (`docs/design.md` mục 1).
5. [ ] **Video demo 3-5 phút.** Chạy dashboard với `--server.address localhost`; đi qua đủ 5 trang, một cảnh báo, ghi chú gián đoạn 20/11, nêu giới hạn. Không để lộ `.env`, khóa hay token trên màn hình.
6. [ ] **Chọn ảnh cho báo cáo:** `reports/screenshots/` (5 trang trên DB đầy đủ, không nằm trong zip) hoặc `docs/ui-screenshots/` (5 trang trên DB mẫu, có nhãn ở chân ảnh).
7. [ ] **Đọc lại `README.md`** như người chấm chưa biết gì: không còn `TODO`.

## 3. Kiểm tra tự động trên zip cuối cùng

- [ ] `git status`: không có `.env`, file `.db`, zip hay dữ liệu trong commit.
- [ ] `PYTHONPATH=src pytest -q` xanh trong dự án.
- [ ] `python scripts/make_submission.py` chạy xong, không báo khóa hay token.
- [ ] Giải nén vào thư mục mới, trống, ngoài dự án; tạo venv mới; `pip install -e ".[dev,app]"`; `PYTHONPATH=src pytest -q`.
- [ ] Trong thư mục đó: `LL_DB_PATH=data_sample/liquidity_lens_sample.db`, `streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost`; mở đủ 5 trang không lỗi; không cần `.env`, `data/` hay khóa SSI.
- [ ] Danh sách file trong zip: không có `.env`, `.git`, `.venv`, `__pycache__`, `*.egg-info`, `data/`, `scratch/`, bản backup, file `.db` nào khác ngoài `data_sample/liquidity_lens_sample.db`; `raw_message` của DB mẫu 0 dòng.

## 4. Quét khóa

`scripts/make_submission.py` quét mọi file trong zip (kể cả DB mẫu, dạng nhị phân) bằng ba luật (gán khóa/secret/token có giá trị, `Bearer ...`, JWT) và tìm hai giá trị thật của `SSI_API_KEY`, `SSI_API_SECRET` trên máy. Thấy gì thì dừng, không tạo zip, chỉ in tên file và tên luật, không in giá trị. Giới hạn: chỉ bắt dạng chuỗi đã biết; vẫn nên tự đọc lướt `.env.example` và `README.md`. Khóa chỉ nằm ở `.env` (bị `.gitignore` và bị loại khỏi zip). Nếu nghi khóa từng bị lộ thì đổi khóa ở SSI.

## 5. Dung lượng

- `data_sample/liquidity_lens_sample.db`: 115,4 MB giải nén (40 mã, 18-19/11). Vượt 100 MB nên không đưa lên Git; chỉ đi kèm trong zip. Đề thi không nêu giới hạn dung lượng nộp bài `[Kiểm tra]` giới hạn của hệ thống nộp bài.
- Kích thước zip: đọc từ kết quả `scripts/make_submission.py` của lần dựng cuối.
