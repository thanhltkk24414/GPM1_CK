# Liquidity Lens

Giám sát thanh khoản và mất cân bằng sổ lệnh (order book imbalance) của cổ phiếu Việt Nam (HOSE, HNX, UPCOM) theo thời gian thực. Đồ án FinTech, học phần Gói phần mềm ứng dụng cho tài chính 1 (UEL).

> **Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** OBI và z-score là chỉ báo mô tả trạng thái sổ lệnh và hoạt động khớp lệnh: không dự báo giá, không phải tín hiệu mua bán và không phải bằng chứng thao túng. Một cảnh báo chỉ nói rằng một giá trị bất thường về mặt thống kê so với chính mã đó trong 30 thanh gần nhất.

## Mục tiêu và phạm vi

- Thu dữ liệu sổ lệnh 3 mức giá và khớp lệnh từ **SSI FastConnect Data** (WebSocket, kênh `DATA`), lưu vào SQLite, tính spread, OBI, độ sâu 3 mức và khối lượng theo phút, rồi phát hiện bất thường thống kê bằng rolling z-score.
- Phạm vi: cổ phiếu (`stockType == "Stock"`) của ba sàn (HOSE 410, HNX 299, UPCOM 808 mã theo danh sách ngày 2026-11-17). Không có chứng quyền, ETF, phái sinh.
- **Chỉ dùng Market Data.** Không bao giờ gọi Trading API, `order.*`, `fco.*` hay kênh `TRADING`. Token chỉ lấy bằng `apiKey` và `apiSecret` (không `otp`, không `transactionId`).

## Kiến trúc

```
SSI WebSocket (DATA) --> collector --> SQLite (data/liquidity_lens.db)
                                            |-- dữ liệu thu: raw_message, trade_tick, book_snapshot, session_flag, collector_events
                                            |-- analytics (offline, scripts/): symbol_board, metrics_1m, alerts, daily_summary
                                            `-- dashboard Streamlit (chỉ đọc)
```

- **collector** (`src/liquidity_lens/collector/`): kết nối, subscribe, chuẩn hóa, ghi SQLite, tự kết nối lại. Là tiến trình duy nhất giữ token.
- **SQLite**: một tệp, chế độ WAL, timestamp `Asia/Ho_Chi_Minh`, giá VND số nguyên. Mô tả từng bảng và cột: [docs/data_dictionary.md](docs/data_dictionary.md).
- **analytics** (`src/liquidity_lens/analytics/`, `finance/`): spread, OBI, độ sâu, thanh phút, z-score, hiệu chỉnh ngưỡng, đối chiếu `securitiesSummary`, bảng số liệu cho báo cáo.
- **dashboard** (`src/liquidity_lens/app/`): Streamlit, mở SQLite ở chế độ `mode=ro`, không đăng nhập và không gọi mạng.

Đặc tả và các quyết định thiết kế: [docs/design.md](docs/design.md). Tài liệu API SSI đã lưu: [docs/ssi/](docs/ssi/README.md).

## Cài đặt

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,app]"
```

Trên macOS/Linux dùng `source .venv/bin/activate`. Cần Python từ 3.10. Nhóm `dev` là pytest; nhóm `app` là pandas, plotly và streamlit (Streamlit ghim `>=1.67,<1.68`).

## Chạy thử nhanh không cần khóa SSI

Không cần khóa SSI, không cần `.env`, không cần mạng: gói nộp có `data_sample/liquidity_lens_sample.db` (DB trích từ dữ liệu thu thật ngày 18-19/11/2026, 40 mã, không phải toàn thị trường; xem `data_sample/README.md`).

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,app]"
PYTHONPATH=src pytest -q          # PowerShell: $env:PYTHONPATH = "src"; pytest -q
```

Chạy dashboard với DB mẫu (dashboard nhận đường dẫn DB qua biến môi trường `LL_DB_PATH`, hoặc ô "Cơ sở dữ liệu SQLite" ở thanh bên; không có tham số `--db`):

```
# PowerShell
$env:LL_DB_PATH = "data_sample\liquidity_lens_sample.db"
streamlit run src/liquidity_lens/app/dashboard.py
```

```
# macOS/Linux
LL_DB_PATH=data_sample/liquidity_lens_sample.db streamlit run src/liquidity_lens/app/dashboard.py
```

Dashboard hiện dòng nhãn "Đang xem dữ liệu mẫu trích (40 mã, 18-19/11/2026), không phải toàn thị trường." và ghi "DB mẫu: không có luồng trực tiếp" ở mục trạng thái kết nối. Các lệnh cần khóa SSI (collector, `smoke_test.py`, `reconcile_run.py`) không chạy được nếu thiếu `SSI_API_KEY` và `SSI_API_SECRET`; các phần còn lại (test, dashboard, `materialize.py`, `export_report_tables.py` trên DB có dữ liệu) không cần khóa.

## Cấu hình khóa

Không có khóa nào trong repo. Tạo tệp `.env` ở thư mục gốc (tệp này bị `.gitignore`), mẫu ở `.env.example` (chỉ có tên biến, không có giá trị):

```
SSI_API_KEY=<apiKey của bạn>
SSI_API_SECRET=<apiSecret của bạn>
```

Có thể đặt thẳng trong môi trường thay cho `.env` (biến đã đặt trong shell được ưu tiên). Khóa và token không bao giờ được in ra log hay ghi xuống đĩa. Mỗi `apiKey` chỉ có **một phiên**: không chạy collector cùng lúc với `scripts/smoke_test.py` hay `scripts/reconcile_run.py` (xin token lúc đang thu sẽ làm đứt collector).

## Cách chạy

**1. Chuẩn bị danh sách mã** (một lần): `hose_all.txt`, `hnx_all.txt`, `upcom_all.txt` đã có trong repo (từ `scripts/list_securities.py`). Gộp thành một tệp cho collector, ví dụ trên PowerShell:

```
Get-Content hose_all.txt, hnx_all.txt, upcom_all.txt | Where-Object { $_ -notmatch '^#' } | Set-Content all3.txt
python scripts/load_symbol_board.py --db data/liquidity_lens.db
```

`load_symbol_board.py` nạp ánh xạ mã sang sàn vào bảng `symbol_board` (cần cho mọi phân tích theo sàn; không tạo CSDL mới, chạy lại an toàn).

**2. Collector** (khuyến nghị bật lúc 08:45 để bắt cờ ATO, dừng bằng Ctrl+C sau khi đóng cửa):

```
python -m liquidity_lens.collector.main --symbols all3.txt --db data/liquidity_lens.db
```

Không có `--symbols` thì chỉ theo dõi `config.DEFAULT_WATCHLIST` (VIC, HPG, FPT).

**3. Tính chỉ số và cảnh báo của một ngày** (offline, đọc và ghi cùng tệp SQLite, chạy lại được):

```
python scripts/materialize.py --db data/liquidity_lens.db --date 2026-11-18
```

Tính ngưỡng WATCH/ALERT theo phân vị p95/p99 của |z| trên các ngày trong `config.CALIBRATION_DATES` **trước khi ghi**, rồi ghi `metrics_1m` và `alerts` của ngày đó **một lần, trong một transaction** (xóa và ghi lại), và kiểm tra ngay trong transaction rằng số `alerts` khớp số đếm theo ngưỡng hiện hành; lệch thì rollback, không ghi gì, báo lỗi to và thoát với mã 3. Ngắt giữa chừng (Ctrl+C) không để lại trạng thái dở. Cuối cùng in báo cáo chất lượng dữ liệu cùng bảng độ nhạy sàn σ của spread.

**4. Đối chiếu khối lượng với `securitiesSummary`** (chỉ chạy sau 15:00 khi collector đã dừng; 3 chỉ số + 15 mã, dừng khi `X-RateLimit-Remaining` <= 2):

```
python scripts/reconcile_run.py --db data/liquidity_lens.db --date 2026-11-18 --dry-run
python scripts/reconcile_run.py --db data/liquidity_lens.db --date 2026-11-18
python scripts/reconcile_run.py --db data/liquidity_lens.db --date 2026-11-18 --resume
```

`--dry-run` chỉ in kế hoạch (không token, không mạng, không tạo bảng). `--resume` bỏ qua các mã `daily_summary` đã có; nếu đã đủ thì chỉ in lại báo cáo từ DB, không gọi mạng. Kết quả lưu vào bảng `daily_summary`.

**5. Bảng số liệu cho báo cáo** (chỉ đọc DB, chạy lại khi có thêm phiên; mặc định bỏ phiên dượt 17/11):

```
python scripts/export_report_tables.py --db data/liquidity_lens.db --out reports/tables
```

Sinh 12 bảng CSV (UTF-8 có BOM) và `report_tables.md`. Nếu bảng `alerts` của một ngày không khớp số đếm theo ngưỡng hiện hành, script ghi cảnh báo lớn ở đầu `report_tables.md`, in lỗi ra stderr và thoát với mã 3 (các tệp vẫn được ghi để kiểm tra); khi đó chạy lại `materialize.py` cho ngày đó.

**6. Dashboard** (chỉ đọc DB; nên chạy trên bản sao DB trong giờ giao dịch):

```
streamlit run src/liquidity_lens/app/dashboard.py
```

Đặt đường dẫn DB bằng biến môi trường `LL_DB_PATH` hoặc ô nhập ở thanh bên. Ba trang: xếp hạng thanh khoản, chi tiết mã (`?ma=FPT` mở thẳng hộp chi tiết), cảnh báo.

**7. Kiểm thử**:

```
PYTHONPATH=src pytest -q          # PowerShell: $env:PYTHONPATH = "src"; pytest -q
```

Cần `PYTHONPATH=src`: vài test chạy script con (`scripts/*.py`), và script con import `liquidity_lens` từ bản cài editable, có thể trỏ tới checkout khác (worktree) và thiếu code mới.

**8. Báo cáo gián đoạn dữ liệu của một ngày** (chỉ đọc DB): liệt kê sự kiện `DISCONNECT`, `CONNECT_FAILED`, `RECONNECT_WAIT`, `COLLECTOR_START`, khoảng mất kết nối trong giờ giao dịch (09:00-11:30 và 13:00-15:00), phút có số frame thấp bất thường so với trung vị cùng pha của phiên, và số thanh `metrics_1m` thiếu; không điền hay nội suy.

```
python scripts/gap_report.py --db data/liquidity_lens.db --date 2026-11-19 --out reports/gaps_2026-11-19.md
```

Các script khác: `scripts/list_securities.py` (danh sách mã từ REST), `scripts/build_watchlist.py`, `scripts/replay_capture.py` (phát lại tệp ghi thô), `scripts/smoke_test.py` (thử REST và WebSocket, không chạy khi collector đang chạy).

## Tái lập kết quả từ DB

Mọi bảng dẫn xuất tính lại được từ dữ liệu thu. Với một bản sao DB đã thu đủ các phiên:

```
python scripts/load_symbol_board.py --db data/liquidity_lens.db
python scripts/materialize.py --db data/liquidity_lens.db --date 2026-11-18
python scripts/export_report_tables.py --db data/liquidity_lens.db --out reports/tables
```

Chạy `materialize.py` cho từng ngày (ngày hiệu chỉnh ngưỡng trước), rồi xuất bảng. Kết quả phụ thuộc vào dữ liệu thu, `config.py` (ngưỡng, cửa sổ z-score, `SPREAD_SIGMA_FLOOR_REL`, `CALIBRATION_DATES`) và danh sách mã. Khi chưa có DB thật, test dùng dữ liệu mẫu (xem dưới).

## Dữ liệu mẫu và dữ liệu thật

- `tests/fixtures/` và các DB dựng trong test là **dữ liệu mẫu có nhãn** (mã bịa như AAA, H1, U1; số bịa; mẫu cấu trúc theo tài liệu SSI). Không phải dữ liệu thị trường và không dùng để phân tích.
- `data_sample/` (trong gói nộp) là DB rút gọn **trích từ dữ liệu thu thật** ngày 18-19/11/2026 (40 mã, không phải toàn bộ), kèm `README.md` và `symbols.txt`; tạo bởi `scripts/build_data_sample.py`, còn gói nộp do `scripts/make_submission.py` tạo (ngoài thư mục dự án, có quét khóa).
- Dữ liệu thu thật nằm ở `data/liquidity_lens.db` (không commit, `.gitignore`). Phiên 2026-11-17 là phiên dượt (collector bắt đầu muộn) và bị loại khỏi bảng báo cáo.

## Hạn chế đã biết

- **Ít phiên dữ liệu**: mới có phiên 18/11 là phiên đầy đủ. Ngưỡng cảnh báo (p95/p99) đang hiệu chỉnh và đánh giá trong mẫu, ghi nhãn "ngưỡng tạm thời"; chốt khi có từ 4 phiên và kiểm tra ngoài mẫu.
- **Sổ lệnh chỉ 3 mức giá đầu** được lưu và dùng cho chỉ số (frame có tới 10 mức; `raw_message` giữ đủ). Mọi chỉ số mô tả phần sổ nhìn thấy, không phải toàn bộ sổ.
- **`book_snapshot.session_flag` sai với HNX và UPCOM** (collector gắn cờ HOSE cho mọi mã). Lớp phân tích bỏ qua cột này và dùng cờ hiệu dụng theo sàn từ bảng `session_flag`. Cờ UPCOM đến trễ khoảng 1 giây ở vài mốc nên một ít snapshot đầu phiên chiều bị gán `BREAK`.
- **`market_ref` rỗng 100%** (không có trần, sàn, tham chiếu qua WebSocket), nên kiểm tra `OUT_OF_BAND` không chạy; **`spread_ticks` rỗng** vì chưa có bảng bước giá được xác minh [Kiểm tra].
- **Thanh phút và z-score**: snapshot trùng khung trước không được lưu, nên phút mà sổ không đổi không có thanh; cửa sổ z-score là 30 thanh (trung vị khoảng 31 phút, p99 khoảng 118 phút). z của spread có sàn σ 10% của |μ|; z của volume chưa xử lý (chuỗi thưa, đuôi nặng).
- **Khớp mở cửa HOSE và khớp ATC** nằm trong `trade_tick` nhưng không nằm trong volume thanh; giao dịch thỏa thuận (`put`) không được thu.
- **Ý nghĩa trường `si`** (mua hay bán chủ động) chưa xác minh [Kiểm tra]. Chưa xét ngày lễ và phiên đặc biệt.
- **Đối chiếu `securitiesSummary`**: 15/15 mã khớp tuyệt đối ngày 18/11; tổng theo chỉ số lệch nhẹ và chưa giải thích được [Kiểm tra] (phạm vi của `totalMatch` chỉ số chưa rõ).
- **Kết nối**: collector tự kết nối lại; các khoảng đứt được ghi trong `collector_events` và thống kê trong bảng báo cáo. Mỗi `apiKey` một phiên.

Danh sách đầy đủ và các điểm còn `[Kiểm tra]`: [docs/design.md](docs/design.md).
