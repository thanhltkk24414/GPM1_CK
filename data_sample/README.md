# data_sample: dữ liệu mẫu rút gọn từ dữ liệu thu thật

**trích từ dữ liệu thu ngày 18-19/11/2026, 40 mã, không phải toàn bộ.**

Đây là dữ liệu thật do collector thu từ SSI FastConnect Data (WebSocket) và bảng `securitiesSummary` (REST), không phải fixture của test và
không phải dữ liệu bịa. Chỉ là một phần nhỏ để người chấm chạy được dashboard và các truy vấn mà không cần thu lại. Số liệu thị trường này
chỉ dùng cho học tập và kiểm chứng đồ án.

- Ngày: 2026-11-18, 2026-11-19. Giờ lưu theo Asia/Ho_Chi_Minh.
- Mã: 40 mã (UPCOM 13, HNX 13, HOSE 14); danh sách ở `symbols.txt`. Chọn theo từng sàn: ưu tiên các mã dùng để đối chiếu với `securitiesSummary`,
  rồi các mã có giá trị khớp cao nhất trong hai ngày. Mã còn lại của thị trường không có trong gói này.
- File: `liquidity_lens_sample.db` (SQLite, schema giữ nguyên như dự án, thêm một bảng nhỏ `data_sample_info` để dashboard nhận biết đây là DB mẫu;
  kích thước 115.4 MB). Giới hạn kích thước mặc định của script là 200 MB (chọn khi thiết kế): đề thi không nêu
  giới hạn dung lượng nộp bài; đổi bằng `--max-mb`.

Số dòng mỗi bảng:
- `book_snapshot`: 488.056 dòng
- `trade_tick`: 283.058 dòng
- `session_flag`: 70 dòng
- `metrics_1m`: 17.933 dòng
- `alerts`: 1.804 dòng
- `collector_events`: 1.844 dòng
- `daily_summary`: 36 dòng
- `symbol_board`: 40 dòng

Giới hạn cần biết:
- Bảng `raw_message` (khung thô) để trống nên thanh trạng thái của dashboard ghi "DB mẫu: không có luồng trực tiếp"; không ảnh hưởng đến các trang còn lại.
- `metrics_1m`, `alerts` của các mã được chọn giữ nguyên giá trị đã tính trên toàn bộ thị trường. Ngưỡng cảnh báo hiển thị trên dashboard được tính lại
  từ z-score còn trong mẫu này, nên có thể khác ngưỡng của toàn bộ dữ liệu (`docs/design.md` mục 2.1); ngưỡng vẫn là tạm thời.
- `collector_events` và `session_flag` giữ đủ các ngày trên, gồm cả các sự kiện kết nối.
- `daily_summary` chỉ có các mã trong mẫu và ba chỉ số (VNINDEX, HNXINDEX, UPCOMINDEX); chênh lệch của chỉ số chỉ được ghi lại, không dùng làm bằng chứng.
- Không có số liệu của ngày 20/11 (phiên có gián đoạn 13:00-14:18) trong mẫu này.

Chạy dashboard với mẫu: đặt biến môi trường `LL_DB_PATH` trỏ tới `data_sample/liquidity_lens_sample.db` rồi `streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost`
(hoặc nhập đường dẫn ở ô "Cơ sở dữ liệu SQLite" trên thanh bên).
