# Từ điển dữ liệu: `data/liquidity_lens.db`

SQLite, chế độ WAL. Tài liệu này mô tả mọi bảng và cột của CSDL do collector và các script phân tích tạo ra, đối chiếu từng cột với schema thật bằng test (`tests/test_docs.py`). Đặc tả thiết kế: [design.md](design.md).

## Quy ước chung

- **Múi giờ**: mọi timestamp là chuỗi ISO-8601 theo `Asia/Ho_Chi_Minh` với hậu tố `+07:00` (ví dụ `2026-11-18T09:15:00.005+07:00`). Vì độ lệch cố định và độ chính xác cố định trong từng cột, so sánh chuỗi theo thứ tự thời gian là đúng. Trường `t` của SSI (`YYYY/MM/DD HH:mm:ss`, giờ Việt Nam: trung vị độ trễ tick sáng 18/11 so với giờ máy thu là 0,056 giây) được đổi sang dạng này.
- **Độ chính xác thời gian**: `received_at`, `ts` của `trade_tick`/`book_snapshot`/`session_flag`/`collector_events` có mili-giây (`ts` của quote và cờ chỉ có độ phân giải giây); `minute` của `metrics_1m` và `alerts` chỉ có giây (`...:00+07:00`).
- **Giá** là **VND, số nguyên** (SSI gửi giá bằng đồng: HPG 20850, FPT 49400). Khối lượng tính bằng **cổ phiếu** (tài liệu SSI không nêu đơn vị; xác định từ dữ liệu: mọi khối lượng là bội số của lô 100 và tổng khớp trùng `securitiesSummary`). Giá trị là VND. Chỉ số trong `daily_summary` là điểm chỉ số (số thập phân).
- **NULL nghĩa là không tính được hoặc không có**, không phải 0 (ví dụ một phía sổ trống thì spread và OBI là NULL).
- Dữ liệu chỉ gồm thị trường cổ phiếu và **Market Data**; không có dữ liệu từ Trading API.

## Phân loại bảng

| Loại | Bảng | Ghi bởi |
|---|---|---|
| Dữ liệu thu (không tính lại được) | `raw_message`, `trade_tick`, `book_snapshot`, `session_flag`, `collector_events`, `market_ref` (không được điền) | collector |
| Ánh xạ nạp ngoài collector | `symbol_board` | `scripts/load_symbol_board.py` |
| Dẫn xuất, **tính lại được** từ dữ liệu thu | `metrics_1m`, `alerts` | `scripts/materialize.py` |
| Nguồn REST | `daily_summary` | `scripts/reconcile_run.py` |

Chỉ có `metrics_1m` và `alerts` được xóa và ghi lại khi chạy `materialize` (theo ngày, trong một giao dịch). Bảng `sqlite_sequence` là bảng nội bộ của SQLite cho các cột `AUTOINCREMENT`, không thuộc dữ liệu.

## `raw_message`

Loại: **dữ liệu thu**. Mọi khung `quote`, `trade` và `market_flag` nhận được, giữ nguyên để dựng lại mọi bảng khác (số dòng quote và trade khớp `book_snapshot` cộng khung trùng và `trade_tick`). Khung ack, heartbeat không được lưu ở đây.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `id` | INTEGER (khóa, tự tăng) | | Thứ tự nhận. |
| `received_at` | TEXT | ISO-8601, mili-giây, +07:00 | Thời điểm collector nhận khung. |
| `kind` | TEXT | `quote`, `trade`, `market_flag` | Loại khung. |
| `payload` | TEXT | JSON | Phần `data` của khung đúng như nhận (ví dụ quote: `s`, `t`, `bids`, `asks` với 10 mức mỗi phía, mức đệm là `["0","0"]`; giá là chuỗi đồng). |

## `trade_tick`

Loại: **dữ liệu thu**. Mỗi bản tin `trade` là một dòng (một lần khớp, **không phải một lệnh đặt**). Gồm cả khớp mở cửa (ATO) và khớp ATC; không gồm giao dịch thỏa thuận (`put`). Chỉ mục `ix_trade_tick_symbol_ts (symbol, ts)`.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `symbol` | TEXT | mã cổ phiếu | |
| `ts` | TEXT | ISO-8601, mili-giây, +07:00 | Thời điểm khớp (`t` của SSI). Khớp mở cửa HOSE đóng dấu `09:15:00.005`, khớp ATC đóng dấu `14:45:00.0xx`. |
| `price` | INTEGER | VND | Giá khớp. |
| `qty` | INTEGER | cổ phiếu | Khối lượng của lần khớp. |
| `side` | TEXT | `B`, `S` hoặc rỗng | Trường `si` của SSI: `B` mua chủ động, `S` bán chủ động (docs/ssi/05; phiên 18/11 có 84,3% tick `B` khớp từ giá bán tốt nhất trở lên, 80,7% tick `S` khớp từ giá mua tốt nhất trở xuống). Rỗng ở 200 trong 383.238 tick ngày 18/11 (88 lúc 14:45:00, 44 lúc 09:15:00, còn lại rải rác), chưa rõ nguyên nhân. |
| `total_vol` | INTEGER | cổ phiếu | Trường `v` của SSI: tổng khối lượng cộng dồn của mã trong ngày, lưu nguyên giá trị. Không dùng để tính volume theo phút. |
| `received_at` | TEXT | ISO-8601, mili-giây, +07:00 | Thời điểm collector nhận. |

## `book_snapshot`

Loại: **dữ liệu thu**. Snapshot sổ lệnh của một mã. Quote là snapshot đầy đủ, nên khung giống hệt khung liền trước của cùng mã **không được lưu** (ngày 18/11: 853.426 khung, 656.562 snapshot); phút mà sổ không đổi vì vậy không có snapshot mới. Chỉ **3 mức giá tốt nhất mỗi phía** được lưu. Chỉ mục `ix_book_snapshot_symbol_ts (symbol, ts)`.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `symbol` | TEXT | | Mã cổ phiếu. |
| `ts` | TEXT | ISO-8601, độ phân giải giây (`.000`), +07:00 | Thời điểm của khung (`t` của SSI), không phải thời điểm nhận. |
| `received_at` | TEXT | ISO-8601, mili-giây, +07:00 | Thời điểm collector nhận; dùng thay cho `ts` khi cần thứ tự chính xác. |
| `bid_p1`, `bid_p2`, `bid_p3` | INTEGER | VND | Giá mua tốt nhất, thứ nhì, thứ ba (giảm dần). NULL nếu mức không có. |
| `bid_q1`, `bid_q2`, `bid_q3` | INTEGER | cổ phiếu | Khối lượng chờ mua ở mức tương ứng. |
| `ask_p1`, `ask_p2`, `ask_p3` | INTEGER | VND | Giá bán tốt nhất, thứ nhì, thứ ba (tăng dần). |
| `ask_q1`, `ask_q2`, `ask_q3` | INTEGER | cổ phiếu | Khối lượng chờ bán ở mức tương ứng. |
| `n_bids`, `n_asks` | INTEGER | số mức | Số mức khác 0 mà **frame** mang theo mỗi phía (từ 0 đến 10; 0 là phía trống), **không phải** số mức được lưu (tối đa 3). Ngày 18/11: 75.962 snapshot bên mua có đủ 10 mức, 391 mã có hơn 3 mức tại một thời điểm nào đó; `raw_message` giữ đủ 10 mức. |
| `session_flag` | TEXT | `ATO`, `LO`, `ATC`, ... hoặc NULL | **Lỗi đã biết**: collector gắn **cờ HOSE cho mọi mã** (kể cả HNX và UPCOM), nên cột này sai với hai sàn đó (ví dụ phiên 26/11: 2.003 snapshot UPCOM trong 14:45:10-15:00:00 mang `C` dù UPCOM còn `LO`; xem design.md mục 1.1). Lớp phân tích **bỏ qua cột này** và dùng **cờ hiệu dụng theo sàn** (cờ gần nhất của sàn của mã trong bảng `session_flag`, rồi lịch dự phòng theo sàn). |
| `flags` | TEXT | danh sách cách nhau dấu phẩy, hoặc rỗng | Cờ chất lượng của collector: `EMPTY_BID`, `EMPTY_ASK` (một phía trống), `CROSSED` (bid1 >= ask1), `BID_ORDER`, `ASK_ORDER` (thứ tự mức sai), `OUT_OF_BAND` (giá ngoài sàn/trần; không chạy vì `market_ref` rỗng), `OFF_TICK` (lệch bước giá; collector không truyền bước giá nên cột đã lưu không có cờ này, và cờ này không loại snapshot khỏi thanh phút), `BAD_QTY` (khối lượng <= 0). Snapshot có `CROSSED`, `BID_ORDER`, `ASK_ORDER`, `OUT_OF_BAND` hoặc `BAD_QTY` bị loại khỏi thanh phút. |

## `session_flag`

Loại: **dữ liệu thu**. Thông điệp cờ phiên `market.flag` (`{"b": sàn, "t": giờ, "f": cờ}`), chỉ được gửi khi cờ đổi, nên cờ phải được nạp lại từ bảng này khi collector khởi động lại. Có dòng lặp (cùng cờ gửi nhiều lần).

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `board` | TEXT | `HOSE`, `HNX`, `UPCOM`, `DER` | Sàn (`b`). `DER` (phái sinh) không nằm trong phạm vi và bị bỏ qua. |
| `ts` | TEXT | ISO-8601, độ phân giải giây, +07:00 | Thời điểm đổi cờ (`t` của thông điệp). |
| `flag` | TEXT | `ATO`, `LO`, `BREAK`, `ATC`, `C` | Cờ: ATO (khớp định kỳ mở cửa, chỉ HOSE), `LO` (khớp liên tục), `BREAK` (nghỉ trưa), `ATC` (khớp định kỳ đóng cửa, HOSE và HNX), `C` (đóng cửa). Quy chế HNX có phiên `PLO` sau 14:45; trong sáu phiên thu không có cờ này. Cờ UPCOM đến trễ khoảng 1 giây ở 11:30 và 13:00 (quan sát 2 ngày). |

## `market_ref`

Loại: **dữ liệu thu, không được điền**. Dành cho giá trần, sàn, tham chiếu theo ngày và mã. Server không gửi `market.<mã>` qua WebSocket, nên bảng **rỗng 100%** (0 dòng); mọi snapshot đều "không có `market_ref`", kiểm tra `OUT_OF_BAND` không chạy.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `trading_date` | TEXT (khóa) | `YYYY-MM-DD` | Ngày giao dịch. |
| `symbol` | TEXT (khóa) | | Mã cổ phiếu. |
| `board` | TEXT | | Sàn. |
| `ceiling`, `floor`, `ref` | INTEGER | VND | Giá trần, giá sàn, giá tham chiếu. |

## `collector_events`

Loại: **dữ liệu thu**. Nhật ký vận hành của collector; từ đây dựng lại các khoảng đứt kết nối.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `id` | INTEGER (khóa, tự tăng) | | Thứ tự ghi. |
| `ts` | TEXT | ISO-8601, mili-giây, +07:00 | Thời điểm sự kiện. |
| `event` | TEXT | tên sự kiện | Có trong dữ liệu các phiên đến 26/11: `COLLECTOR_START`, `CONNECT`, `CONNECT_FAILED`, `RECONNECT_WAIT`, `DISCONNECT`, `SESSION_SUMMARY`, `SUBSCRIBE_SENT`, `SUBSCRIBE_ACK`, `SILENCE_WARNING` (30 giây không có khung trong giờ giao dịch), `SILENCE_RECONNECT` (90 giây không có khung: đóng kết nối và kết nối lại). Mã còn định nghĩa thêm: `LIST_SUBSCRIPTION`, `STOPPED`, `PARSE_ERROR`, `UNKNOWN_FRAME`, `FLUSH_ERROR`, `AUTH_ERROR`, `NON_HOSE_SYMBOL`. |
| `detail` | TEXT | văn bản hoặc JSON, có thể NULL | Chi tiết (danh sách mã, URL WebSocket, tóm tắt phiên). Với lỗi chỉ lưu tên lớp ngoại lệ, không bao giờ lưu khóa hay token. |

## `symbol_board`

Loại: **ánh xạ nạp ngoài collector**, bảng thêm bằng `CREATE TABLE IF NOT EXISTS`. Nạp bởi `scripts/load_symbol_board.py` từ `hose_all.txt`, `hnx_all.txt`, `upcom_all.txt` (REST `securitiesByBoard`, chỉ `stockType == "Stock"`, ngày 2026-11-17). Nếu bảng rỗng hoặc thiếu, mọi mã được coi là HOSE; mã không có trong bảng thì không có cờ phiên và không có thanh phút.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `symbol` | TEXT (khóa) | | Mã cổ phiếu. |
| `board` | TEXT | `HOSE`, `HNX`, `UPCOM` | Sàn niêm yết. |

## `metrics_1m`

Loại: **dẫn xuất, tính lại được**. Một dòng cho mỗi (mã, phút) có thanh. Ghi bởi `scripts/materialize.py` từ `book_snapshot`, `trade_tick` và `session_flag`; chạy lại cùng ngày xóa và ghi lại, không nhân đôi dòng (khóa `(symbol, minute)`).

**Thanh phút** = snapshot dùng được **cuối cùng** của phút trong phiên khớp liên tục (cờ hiệu dụng của sàn là `LO`, không dính cờ loại); không lấy trung bình, không điền tiếp, nên phút không có snapshot mới thì không có thanh.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `symbol` | TEXT (khóa) | | Mã cổ phiếu. |
| `minute` | TEXT (khóa) | ISO-8601 giây, +07:00 | Đầu phút. |
| `spread_abs` | INTEGER | VND | `ask1 - bid1`. NULL nếu một phía trống. |
| `spread_bps` | REAL | điểm cơ bản | `spread_abs / mid × 10.000`, `mid = (ask1 + bid1) / 2`. |
| `spread_ticks` | REAL | bước giá | Số bước giá giữa bid1 và ask1, đếm trên lưới giá theo sàn của mã (`finance.metrics.ticks_between`; bảng bước giá và các giới hạn: design.md mục 16). NULL khi không tính được, ví dụ một phía sổ trống. |
| `obi1`, `obi3` | REAL | trong [-1, 1] | Order book imbalance `(ΣV_bid - ΣV_ask) / (ΣV_bid + ΣV_ask)` trên 1 và 3 mức tốt nhất. NULL nếu một phía trống. **Chỉ báo mô tả**, không dự báo giá. |
| `depth_bid3`, `depth_ask3` | INTEGER | cổ phiếu | Tổng khối lượng 3 mức giá tốt nhất mỗi phía. |
| `depth_val_bid3`, `depth_val_ask3` | INTEGER | VND | Tổng `giá × khối lượng` của 3 mức mỗi phía. |
| `volume` | INTEGER | cổ phiếu | Tổng khối lượng khớp của phút từ `trade_tick`, **không gồm** khớp mở cửa HOSE (tick trong `[09:15:00, 09:15:01)`); khớp ATC không có thanh nên không nằm ở đâu. Bằng 0 nếu phút không có lần khớp (khoảng 44% thanh ngày 18/11). |
| `z_obi3`, `z_spread_bps`, `z_volume` | REAL | không đơn vị | Rolling z-score `(x - μ) / σ_eff` với μ và σ (mẫu, ddof = 1) của tối đa 30 thanh trước đó (tối thiểu 15) của cùng mã, cùng ngày, cùng buổi sáng/chiều. Sàn của mẫu số: OBI3 `σ_eff = max(σ; 0,05829)`; spread `σ_eff = max(σ; 0,10 × \|μ\|; 1 × tick_bps)`, với `tick_bps` là một bước giá tại mid của chính thanh đó quy ra bps; volume `σ_eff = max(σ; 0,10 × \|μ\|; 1.000)` (cổ phiếu). z của volume chỉ có khi trong cửa sổ có ít nhất 8 thanh có volume > 0. NULL khi giá trị NULL, chưa đủ lịch sử hoặc không đạt điều kiện đó. **Chỉ báo mô tả**, không dự báo giá. Cửa sổ là 30 **thanh**, không phải 30 phút (trung vị 31 phút). z của volume có đuôi nặng, chưa xử lý riêng. |
| `n_obs` | INTEGER | số quan sát | Số quan sát `obi3` không NULL đã có trước thanh này trong cửa sổ (tối đa 30), dùng để biết cửa sổ đã đủ lịch sử hay chưa. |
| `slip_buy_100m`, `slip_sell_100m`, `slip_buy_1b`, `slip_sell_1b` | REAL | điểm cơ bản | Slippage **ước lượng** khi mua hoặc bán 100 triệu hay 1 tỷ đồng qua 3 mức giá tốt nhất của snapshot dùng cho thanh (`analytics/slippage.py`, design.md mục 14). NULL khi 3 mức không đủ độ sâu hoặc không tính được mid. Không phải giá khớp thực tế. Các cột này do `materialize` thêm vào bảng. |

## `alerts`

Loại: **dẫn xuất, tính lại được**. Một dòng cho mỗi cảnh báo: một chỉ số của một thanh có |z| đạt ngưỡng. Ghi bởi `scripts/materialize.py` (hoặc `rebuild_alerts`) từ z đã lưu trong `metrics_1m`; chạy lại cùng ngày xóa và ghi lại, không nhân đôi; `metrics_1m` và `alerts` của một ngày được ghi cùng lúc trong một transaction với ngưỡng đã hiệu chỉnh, rồi kiểm tra số dòng khớp số đếm theo ngưỡng hiện hành (không còn giai đoạn ghi bằng ngưỡng cố định 2,0/3,0). Ngưỡng WATCH = p95 và ALERT = p99 của |z| từng chỉ số, hiệu chỉnh trên `config.CALIBRATION_DATES`: 18, 19, 23 và 25/11/2026 (**ngưỡng chính thức**; đánh giá ngoài mẫu mới có phiên 26/11, chưa đủ để kết luận ngưỡng ổn định). Hai quy tắc áp thêm: ALERT cần đạt ngưỡng trong ít nhất 2 phút liên tiếp của cùng mã và chỉ số, một phút đơn lẻ ghi là WATCH; không ghi cảnh báo nào khi giá trị khớp lũy kế của mã trong phiên còn dưới 500.000.000 đồng. Cảnh báo là **bất thường thống kê**, không dự báo giá, không kết luận về hành vi nhà đầu tư.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `id` | INTEGER (khóa, tự tăng) | | Số thứ tự. |
| `symbol` | TEXT | | Mã cổ phiếu. |
| `minute` | TEXT | ISO-8601 giây, +07:00 | Đầu phút của thanh. |
| `metric` | TEXT | `obi3`, `spread_bps`, `volume` | Chỉ số có bất thường. z âm của volume bị chặn dưới nên cảnh báo `volume` với z âm rất hiếm (3 dòng trong dữ liệu đến 26/11). |
| `value` | REAL | theo chỉ số | Giá trị của chỉ số tại thanh. |
| `z` | REAL | không đơn vị, có dấu | z-score tại thanh. |
| `severity` | TEXT | `WATCH`, `ALERT` | `ALERT` khi \|z\| >= ngưỡng p99 trong ít nhất 2 phút liên tiếp; `WATCH` khi \|z\| >= ngưỡng p95, gồm cả phút đơn lẻ đạt p99. |
| `message` | TEXT | tiếng Việt | Mô tả: "bất thường thống kê so với chỉ số gần đây của chính mã này". |

## `daily_summary`

Loại: **nguồn REST**, bảng thêm bằng `CREATE TABLE IF NOT EXISTS` bởi `scripts/reconcile_run.py` (không sửa bảng cũ). Kết quả `GET /api/v3/data/securitiesSummary` theo ngày cho 3 chỉ số và tối đa 15 mã, dùng để đối chiếu với `trade_tick`. Ghi lại cùng khóa thì thay thế nên chạy lại không nhân đôi. `totalMatch` tính bằng cổ phiếu (gồm cả khớp ATO và ATC), `totalMatchValue` là VND; giao dịch thỏa thuận ở các trường `totalDeal*` riêng. Phạm vi của `totalMatch` của chỉ số chưa rõ.

| Cột | Kiểu | Đơn vị / định dạng | Ý nghĩa |
|---|---|---|---|
| `kind` | TEXT (khóa) | `symbol`, `index` | Mã cổ phiếu hay chỉ số. |
| `code` | TEXT (khóa) | | Mã (ví dụ `FPT`) hoặc chỉ số (`VNINDEX`, `HNXINDEX`, `UPCOMINDEX`). |
| `trading_date` | TEXT (khóa) | `YYYY-MM-DD` | Ngày giao dịch (`tradingDate` của SSI, dạng `YYYY/MM/DD`, đã đổi). |
| `total_match` | INTEGER | cổ phiếu | `totalMatch`: tổng khối lượng khớp lệnh. |
| `total_match_value` | INTEGER | VND | `totalMatchValue`. |
| `total_deal` | INTEGER | cổ phiếu | `totalDeal`: khối lượng thỏa thuận. |
| `total_deal_value` | INTEGER | VND | `totalDealValue`. |
| `open`, `high`, `low`, `close` | REAL | VND với mã, điểm với chỉ số | Giá mở cửa, cao nhất, thấp nhất, đóng cửa. |
| `fetched_at` | TEXT | ISO-8601 giây, +07:00 | Thời điểm lấy từ REST. |
| `raw` | TEXT | JSON | Bản ghi `data[]` nguyên bản (25 trường của tài liệu), mọi giá trị là chuỗi. |

## Lỗi và giới hạn đã biết của dữ liệu

- **`book_snapshot.session_flag` sai với HNX và UPCOM**: collector gắn cờ HOSE cho mọi mã. Mọi phân tích dùng cờ hiệu dụng theo sàn. Không sửa collector để giữ dữ liệu đã thu nhất quán.
- **`market_ref` rỗng 100%**: xem bảng trên.
- **`book_snapshot` chỉ 3 mức** dù frame mang tới 10 mức (`n_bids`, `n_asks`); `raw_message` có đủ nếu cần dựng độ sâu 10 mức.
- **Snapshot trùng khung trước không được lưu**; mất thời điểm các khung trùng (chỉ còn trong `raw_message`). Collector khởi động lại có thể làm lệch khoảng 369 khung.
- **Các khoảng đứt kết nối** nằm trong `collector_events`; trong lúc đứt không có khung nào để lưu.
- **Mã không có trong `symbol_board`** không có thanh phút. Chỉ cổ phiếu (`stockType == "Stock"`).
- Phiên 2026-11-17 là phiên dượt (collector bắt đầu muộn), nằm ở CSDL riêng và bị loại khỏi bảng báo cáo.
