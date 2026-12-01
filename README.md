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

Trên macOS/Linux dùng `source .venv/bin/activate`. Cần Python từ 3.11 để chạy đủ bộ test (một số test dùng `tomllib`); đã kiểm trên Python 3.13. Nhóm `dev` là pytest; nhóm `app` là pandas, plotly và streamlit (Streamlit ghim `>=1.67,<1.68`).

## Chạy thử nhanh không cần khóa SSI

Không cần khóa SSI và không cần `.env`; chỉ bước `pip install` cần mạng để tải gói. Gói nộp có `data_sample/liquidity_lens_sample.db` (DB trích từ dữ liệu thu thật ngày 18-19/11/2026, 40 mã, không phải toàn thị trường; xem `data_sample/README.md`). File `.db` này **có sẵn trong gói zip**. Trên GitHub nó lớn hơn 100 MB nên được lưu dạng nén `sample_db/liquidity_lens_sample.zip`, cần giải nén một lần (lệnh bên dưới).

Có hai cách lấy mã nguồn:

- **Gói zip:** giải nén, mở terminal trong thư mục `K244141644_LeTranKimThanh_SSIAPI_FinTech` vừa giải nén. DB mẫu đã có sẵn.
- **GitHub:** tải về (hoặc `git clone https://github.com/thanhltkk24414/GPM1_CK`), mở terminal trong thư mục dự án, rồi giải nén DB mẫu một lần:

```
python -m zipfile -e sample_db/liquidity_lens_sample.zip data_sample
```

```
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,app]"
$env:PYTHONPATH = "src"; pytest -q
```

```
# macOS/Linux
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,app]"
PYTHONPATH=src pytest -q
```

Bộ test chạy vài phút, không cần khóa. Nếu PowerShell chặn script kích hoạt, chạy `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` rồi kích hoạt lại.

Chạy dashboard với DB mẫu (dashboard nhận đường dẫn DB qua biến môi trường `LL_DB_PATH`, hoặc ô "Cơ sở dữ liệu SQLite" ở thanh bên; không có tham số `--db`):

```
# PowerShell
$env:LL_DB_PATH = "data_sample\liquidity_lens_sample.db"
streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost
```

```
# macOS/Linux
LL_DB_PATH=data_sample/liquidity_lens_sample.db streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost
```

`--server.address localhost` để Streamlit chỉ nhận kết nối từ chính máy đang chạy (mặc định nó lắng nghe trên mọi địa chỉ mạng).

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

Ba bảng bổ sung (13: tỷ lệ vượt ngưỡng theo sàn, trong và ngoài mẫu; 14: độ trễ thô; 15: sự kiện collector) và `report_tables_extra.md` được tạo bằng:

```
python scripts/export_extra_tables.py --db data/liquidity_lens.db --out reports/tables
```

Trang "Phương pháp & giới hạn" lấy số đánh giá ngoài mẫu từ bảng 13 và 05 của thư mục `reports/tables*` mới nhất; số liệu của đồ án nằm ở [reports/tables_2026-11-26/](reports/tables_2026-11-26/).

**6. Dashboard** (chỉ đọc DB; nên chạy trên bản sao DB trong giờ giao dịch):

```
streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost
```

Đặt đường dẫn DB bằng biến môi trường `LL_DB_PATH` hoặc ô nhập ở thanh bên. Năm trang: xếp hạng thanh khoản, chi tiết mã (`?ma=FPT` mở thẳng hộp chi tiết), cảnh báo, kiểm chứng dữ liệu (đọc các bảng trong `docs/validation/`), phương pháp và giới hạn.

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

## Cấu trúc dữ liệu

Dữ liệu nằm trong một tệp SQLite (chế độ WAL), mặc định `data/liquidity_lens.db`. Quy ước chung:

- Thời gian là chuỗi ISO-8601 theo `Asia/Ho_Chi_Minh` (`+07:00`). Giá và giá trị là VND; giá lưu dạng số nguyên.
- Khối lượng khớp (`qty`, `total_vol`) và khối lượng chờ (`bid_q1` đến `ask_q3`) tính bằng cổ phiếu. Tài liệu SSI không nêu đơn vị cho các trường này; đề tài xác định từ dữ liệu: mọi khối lượng khớp và khối lượng ở giá tốt nhất đều là bội số của lô 100, và ở 18, 19, 23/11 tổng khối lượng khớp của 15 mã mỗi ngày trùng `securitiesSummary` (bảng 08 trong `reports/`).
- `NULL` nghĩa là không có hoặc không tính được, không phải 0.
- Không có khóa ngoại: các bảng nối với nhau theo `symbol` và thời gian; sàn của mã lấy từ `symbol_board`.

Luồng dữ liệu: collector ghi `raw_message`, `trade_tick`, `book_snapshot`, `session_flag`, `collector_events`; `scripts/materialize.py` tính `metrics_1m` rồi `alerts` (chạy lại được); `daily_summary` lấy từ REST để đối chiếu.

| Bảng | Loại | Một dòng là | Cột |
| --- | --- | --- | --- |
| `raw_message` | dữ liệu thu | một khung WebSocket nguyên bản | `id`, `received_at`, `kind`, `payload` |
| `trade_tick` | dữ liệu thu | một bản tin khớp lệnh | `symbol`, `ts`, `price`, `qty`, `side`, `total_vol`, `received_at` |
| `book_snapshot` | dữ liệu thu | sổ lệnh 3 mức tốt nhất mỗi phía của một mã (khung trùng khung trước không lưu) | `symbol`, `ts`, `received_at`, `bid_p1`, `bid_p2`, `bid_p3`, `bid_q1`, `bid_q2`, `bid_q3`, `ask_p1`, `ask_p2`, `ask_p3`, `ask_q1`, `ask_q2`, `ask_q3`, `n_bids`, `n_asks`, `session_flag`, `flags` |
| `session_flag` | dữ liệu thu | một thông điệp cờ phiên của một sàn | `board`, `ts`, `flag` |
| `collector_events` | dữ liệu thu | một sự kiện vận hành của collector | `id`, `ts`, `event`, `detail` |
| `market_ref` | dữ liệu thu, đang rỗng | giá trần, sàn, tham chiếu theo ngày và mã | `trading_date`, `symbol`, `board`, `ceiling`, `floor`, `ref` |
| `symbol_board` | ánh xạ nạp ngoài collector | sàn của một mã | `symbol`, `board` |
| `metrics_1m` | dẫn xuất | chỉ số của một mã trong một phút (từ snapshot dùng được cuối phút, phiên khớp liên tục) | `symbol`, `minute`, `spread_abs`, `spread_bps`, `spread_ticks`, `obi1`, `obi3`, `depth_bid3`, `depth_ask3`, `depth_val_bid3`, `depth_val_ask3`, `volume`, `z_obi3`, `z_spread_bps`, `z_volume`, `n_obs`, `slip_buy_100m`, `slip_sell_100m`, `slip_buy_1b`, `slip_sell_1b` |
| `alerts` | dẫn xuất | một chỉ số của một thanh phút đạt ngưỡng cảnh báo | `id`, `symbol`, `minute`, `metric`, `value`, `z`, `severity`, `message` |
| `daily_summary` | nguồn REST | tổng hợp ngày của một mã hoặc chỉ số | `kind`, `code`, `trading_date`, `total_match`, `total_match_value`, `total_deal`, `total_deal_value`, `open`, `high`, `low`, `close`, `fetched_at`, `raw` |

Không dùng cột `book_snapshot.session_flag` khi tự truy vấn (xem [Hạn chế đã biết](#hạn-chế-đã-biết)). DB đầy đủ có cùng các bảng, riêng `raw_message` để trống; DB mẫu có thêm bảng `data_sample_info` ghi phạm vi trích. Mô tả chi tiết từng cột: [docs/data_dictionary.md](docs/data_dictionary.md).

## Dữ liệu mẫu và dữ liệu thật

- `tests/fixtures/` và các DB dựng trong test là **dữ liệu mẫu có nhãn** (mã bịa như AAA, H1, U1; số bịa; mẫu cấu trúc theo tài liệu SSI). Không phải dữ liệu thị trường và không dùng để phân tích.
- `data_sample/` (trong gói nộp) là DB rút gọn **trích từ dữ liệu thu thật** ngày 18-19/11/2026 (40 mã, không phải toàn bộ), kèm `README.md` và `symbols.txt` (trên Git, tệp `.db` được lưu dạng nén ở `sample_db/`); tạo bởi `scripts/build_data_sample.py`, còn gói nộp do `scripts/make_submission.py` tạo (ngoài thư mục dự án, có quét khóa).
- Dữ liệu thu thật nằm ở `data/liquidity_lens.db` (không commit, `.gitignore`). Phiên 2026-11-17 là phiên dượt (collector bắt đầu muộn) và bị loại khỏi bảng báo cáo.

## DB đầy đủ (không kèm raw_message)

- Tệp `liquidity_lens_full_20261126.db`, 905.523.200 byte (863,6 MB), không nằm trong repo hay gói zip. Tải từ thư mục Google Drive: <https://drive.google.com/drive/folders/1hYQDtz1OmQN7FsUj5-0yvYzFn75qLPGC>
- SHA-256: `2372365a9f7ae3bd943f38d68530e85c8706088234ba006899fa4c26e4dcc8bb`
- **Kiểm hash sau khi tải về** (đứng trong thư mục chứa tệp). PowerShell in `True` nếu khớp:

```
(Get-FileHash .\liquidity_lens_full_20261126.db -Algorithm SHA256).Hash -eq "2372365a9f7ae3bd943f38d68530e85c8706088234ba006899fa4c26e4dcc8bb"
```

  Linux: `sha256sum liquidity_lens_full_20261126.db`; macOS: `shasum -a 256 liquidity_lens_full_20261126.db`; so chuỗi in ra với SHA-256 ở trên. Không khớp thì tệp tải lỗi hoặc không phải bản này.
- Dữ liệu thu thật các ngày 18, 19, 20, 23, 25 và 26/11/2026 (24/11 chỉ có `collector_events`; 20/11 là phiên một phần). Mọi bảng và index giữ nguyên, riêng bảng `raw_message` để trống.
- Tạo bằng `python scripts/export_full_db.py --db <bản sao của DB> --out <tệp mới>`. Chạy dashboard: đặt `LL_DB_PATH` trỏ tới tệp này rồi `streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost`.

## Hạn chế đã biết

Số liệu của mục này lấy từ [reports/tables_2026-11-26/](reports/tables_2026-11-26/) và [docs/design.md](docs/design.md).

**Phiên dữ liệu**

| Phiên | Tình trạng | Đối chiếu khối lượng với `securitiesSummary` (15 mã) |
|---|---|---|
| 18/11 | không có khoảng đứt trong giờ giao dịch | 15/15 khớp |
| 19/11 | không có khoảng đứt trong giờ giao dịch | 15/15 khớp |
| 20/11 | **phiên một phần**: không có frame quote hay trade từ 13:00 đến 14:17 (78 phút); khoảng hụt `total_vol` 183.285.100 cổ phiếu ở 555 mã | 0/15 khớp, do mất dữ liệu |
| 23/11 | không có khoảng đứt trong giờ giao dịch | 15/15 khớp |
| 24/11 | **ngày nghỉ lễ**: không có phiên, chỉ có sự kiện kết nối của collector | không có |
| 25/11 | mất 13:00:00-13:01:42; khoảng hụt `total_vol` 6.290.700 cổ phiếu ở 319 mã | 0/15 khớp; chênh của cả 15 mã bằng đúng khoảng hụt `total_vol` của mã đó |
| 26/11 | không có khoảng đứt kết nối trong giờ giao dịch; hụt `total_vol` 37.400 cổ phiếu ở 5 mã HOSE | 14/15 khớp; FPT thiếu 8.500 cổ phiếu, bằng khoảng hụt của FPT |

- **Ít phiên**: 6 ngày có dữ liệu giao dịch, trong đó 20/11 là phiên một phần. Không đủ để nói gì về tính ổn định dài hạn; chưa có phiên đặc biệt nào được xét.
- **Dữ liệu mất không khôi phục được**: không điền, không nội suy.
- **Đối chiếu chỉ 15 mã mỗi ngày** (5 mã giá trị khớp cao nhất mỗi sàn); kết quả không suy rộng cho các mã khác. Khối lượng theo chỉ số lệch với dữ liệu thu cả ở ngày không đứt và chưa giải thích được.

**Ngưỡng cảnh báo**

- Phương pháp variant c (z chuẩn với sàn mẫu số: spread không nhỏ hơn 10% của |trung bình| và 1 bước giá; OBI3 không nhỏ hơn 0,05829; volume không nhỏ hơn 10% của |trung bình| và 1.000 cổ phiếu, chỉ tính z khi cửa sổ có ít nhất 8 thanh có khớp), **hiệu chỉnh trên 18, 19, 23 và 25/11**. WATCH = p95, ALERT = p99 của |z|: OBI3 2,5127 / 3,9878; spread 1,4848 / 2,4823; volume 2,4567 / 7,6052.
- Bốn phiên đó là **trong mẫu**: tỷ lệ vượt ngưỡng xấp xỉ 5% và 1% theo cấu trúc, không phải kiểm định. 25/11 được đưa vào dù đối chiếu cấp mã 0/15 khớp; đây là một nới lỏng điều kiện, ghi ở `docs/design.md` mục 2.1.
- **Đánh giá ngoài mẫu hiện chỉ có 26/11** (20/11 cũng không dùng để hiệu chỉnh nhưng là phiên một phần, nằm trước ngày hiệu chỉnh cuối). Tỷ lệ thanh vượt WATCH / ALERT ngày 26/11, trong ngoặc là trung bình các phiên hiệu chỉnh: OBI3 4,75% / 0,91% (5,00% / 1,00%); spread 6,23% / 1,39% (5,01% / 1,00%); volume 5,13% / 0,82% (5,00% / 1,00%). Tỷ lệ thanh có ít nhất một cảnh báo là 7,48% (phiên hiệu chỉnh: 6,38%-6,62%). Một phiên chưa đủ để kết luận ngưỡng ổn định, đề tài cũng không xác định vì sao spread vượt ngưỡng nhiều hơn.
- ALERT cần ít nhất 2 phút liên tiếp, nên đột biến chỉ ở một phút luôn là WATCH; mã chưa khớp lũy kế 0,5 tỷ đồng trong ngày thì không có cảnh báo.

**Dữ liệu và chỉ số**

- **Sổ lệnh chỉ 3 mức giá đầu** được lưu và dùng cho chỉ số (frame có tới 10 mức). Mọi chỉ số mô tả phần sổ nhìn thấy, không phải toàn bộ sổ.
- **Cột `book_snapshot.session_flag` là cờ lưu lúc thu, không đáng tin cho HNX và UPCOM**: collector gắn cờ của HOSE cho mọi mã. Không dùng cột này khi tự truy vấn DB. Chỉ số theo phút, bảng slippage, bảng thống kê theo sàn và dashboard dùng **cờ hiệu lực** theo sàn của mã (`analytics.materialize.effective_flag_at`, dựng từ bảng `session_flag`, lịch niêm yết khi chưa có cờ hoặc cờ `BREAK` bị kẹt). Chỗ duy nhất đọc cột lưu sẵn là thống kê chẩn đoán trong `data/report.py`: bảng "Snapshots by STORED session flag column" mà `scripts/materialize.py` in ra (có ghi rõ không hợp lệ cho HNX và UPCOM); `scripts/replay_capture.py` cũng in số đếm này trong JSON.
  - Ví dụ phiên 26/11 (`docs/design.md` mục 1.1): 09:00:10-09:14:55 có 6.899 snapshot HNX và 5.364 snapshot UPCOM mang `ATO` trong khi hai sàn đang `LO`; 14:30:10-14:44:55 có 1.829 snapshot UPCOM mang `ATC`; 14:45:10-15:00:00 có 2.003 snapshot UPCOM mang `C` dù còn `LO`. Cả ngày, UPCOM có 11.390 snapshot mang `ATO` và 1.875 mang `ATC`, HNX có 13.059 snapshot mang `ATO`, đều là cờ sàn đó không có.
- Cờ UPCOM đến trễ khoảng 1 giây ở vài mốc nên một ít snapshot đầu phiên chiều bị gán `BREAK`.
- **`market_ref` rỗng 100%** (không có trần, sàn, tham chiếu qua WebSocket), nên kiểm tra `OUT_OF_BAND` không chạy.
- **Bước giá** dùng cho `spread_ticks` lấy từ tài liệu của công ty chứng khoán (`docs/design.md` mục 16), cần đối chiếu lại khi quy chế đổi; dữ liệu không có cột phân biệt ETF hay chứng chỉ quỹ có mã 3 ký tự.
- **Thanh phút và z-score**: snapshot trùng khung trước không được lưu, nên phút mà sổ không đổi không có thanh; cửa sổ z-score là 30 thanh, không phải 30 phút (trung vị 31-32 phút, p99 118-128 phút tùy phiên, bảng `07_be_rong_cua_so.csv`).
- **Khớp mở cửa HOSE và khớp ATC** nằm trong `trade_tick` nhưng không nằm trong volume thanh; giao dịch thỏa thuận (`put`) không được thu.
- **Độ trễ**: đồng hồ máy thu lệch so với giờ sàn và độ lệch thay đổi trong ngày, nên bảng `14_do_tre.csv` là số thô, chưa trừ độ lệch, không đọc như độ trễ mạng. Thanh phút gán theo giờ sàn nên tin đến muộn vẫn vào đúng phút.
- **Trường `si`**: theo tài liệu SSI, B là mua chủ động và S là bán chủ động; phiên 18/11 có 84,3% tick B khớp từ giá bán tốt nhất trở lên và 80,7% tick S khớp từ giá mua tốt nhất trở xuống (so với sổ lưu ngay trước tick). Chỉ ngày lễ 24/11 được khai báo (`config.MARKET_HOLIDAYS`); ngày lễ khác bị coi là ngày giao dịch.
- **Kết nối**: collector tự kết nối lại, gồm cả khi kết nối còn mở nhưng im lặng 90 giây trong 09:00-11:30 và 13:00-14:45; im lặng ngoài hai khung đó không được canh. Các khoảng đứt được ghi trong `collector_events`. Mỗi `apiKey` một phiên.

Chi tiết thiết kế và giới hạn: [docs/design.md](docs/design.md).
