# LIQUIDITY LENS – Design (spec)

Đồ án cá nhân cuối kỳ, học phần Gói phần mềm ứng dụng cho tài chính 1 (UEL). **Hạn nộp: 2026-12-01.**
Hệ thống giám sát thanh khoản và mất cân bằng sổ lệnh theo thời gian thực trên thị trường chứng khoán Việt Nam.
Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.

Quy ước: **[Xác nhận]** = có trong tài liệu SSI đã đọc; các quyết định còn lại là lựa chọn thiết kế. Ghi chú: các log chạy nêu trong tài liệu này là tệp làm việc, không kèm trong repo.

## 1. Nguồn dữ liệu: SSI FastConnect API V3

Đề thi nêu NEO API (VPBankS) là API chính, SSI chỉ bổ sung; giảng viên đã dặn miệng "dùng API nào cũng được".

| Mục | Trạng thái |
|---|---|
| `POST https://api.ssi.com.vn/api/v3/auth/token` body `apiKey`, `apiSecret`; trả `tokenType`, `accessToken`, `expiresAt`, `refreshToken`, `refreshExpiresAt` | [Xác nhận] |
| Token chỉ đọc dữ liệu: **không** truyền `otp`/`transactionId` | [Xác nhận] |
| `POST /api/v3/auth/refresh` body `refreshToken` | [Xác nhận] |
| `expiresAt`: tài liệu ghi mili-giây, nhưng thực tế 10 chữ số = **giây** (smoke test REST 2026-11-16); SDK cũng ghi epoch giây. đề tài không ghi lại giá trị `refreshExpiresAt` | [Xác nhận bằng thực nghiệm 2026-11-16]; vẫn nhận biết theo số chữ số |
| WebSocket `wss://stream.ssi.com.vn/ws/v3` (tài liệu ghi gốc không có `/ws/v3`), kênh `DATA`, thông điệp `{"method":"SUBSCRIBE","channel":"DATA","topics":[...]}`; server trả frame xác nhận `{"method":"SUBSCRIBE","channel":"DATA","status":"ok","message":"Subscribed to N topic(s)"}` | [Xác nhận bằng thực nghiệm 2026-11-16] |
| Topic: `trade`, `quote`, `room`, `put`, `oddlot`, `market`, `trade.index`, `indexsummary`; nhiều mã nối bằng `-` | [Xác nhận] |
| `quote`: `s`, `t` (`YYYY/MM/DD HH:mm:ss`), `bids`, `asks` = danh sách `[giá, khối lượng]` (chuỗi). Mẫu trong tài liệu có 5 mức; thực tế 10 mức/phía, 3 mức thật, còn lại là `["0","0"]` (xem quan sát 2026-11-17) | [Xác nhận] cấu trúc; số mức: [Xác nhận bằng thực nghiệm 2026-11-17] |
| `trade`: `s`,`t`,`p` (đồng),`q`,`a`,`si` (B/S),`o`,`h`,`l`,`v` (tổng KL cộng dồn); `t` có mili-giây (`09:15:00.005`) | [Xác nhận]; mili-giây: [Xác nhận bằng thực nghiệm 2026-11-17] |
| `market`: `ce`,`fl`,`ref` (giá trần/sàn/tham chiếu) và thông điệp cờ phiên `{b,t,f}` với `f` như ATO, LO, ATC | [Xác nhận] |
| Heartbeat: server gửi `{"method":"PING","channel":"HEARTBEAT","time":...}`, client trả `PONG` cùng định dạng, nếu không phiên bị đóng | [Xác nhận] |
| REST `GET /api/v3/data/securitiesSummary` (symbol hoặc index, from, to, phân trang) trả dữ liệu theo ngày, gồm `totalMatch`, `totalMatchValue` | [Xác nhận] |
| Header giới hạn tần suất: server gửi `X-RateLimit-Limit` và `X-RateLimit-Remaining`, **không** gửi `Reset`. `auth/token` limit 200, `securitiesSummary` limit 20 (server không gửi chu kỳ hồi) | [Xác nhận bằng thực nghiệm 2026-11-16]; chu kỳ hồi: server không gửi |
| REST `securitiesSummary`: body 200 có thêm `code` (số nguyên 200) và `msg` (rỗng); 25 trường đúng tài liệu; các bản ghi **không sắp xếp theo ngày**; `close` tính bằng đồng | [Xác nhận bằng thực nghiệm 2026-11-16] |
| Gắn token khi kết nối WebSocket: header HTTP `Authorization: Bearer <accessToken>` ở bước handshake được chấp nhận; không cần `client_id`, không OTP | [Xác nhận bằng thực nghiệm 2026-11-16] |
| Cờ phiên: topic `market.flag` cho mọi sàn (board `HOSE/HNX/UPCOM/DER`, giá trị ví dụ `ATO`, `LO`, `ATC`); trần/sàn/tham chiếu: tài liệu nêu topic `market.<mã>` hoặc REST master data, nhưng `market.<mã>` không gửi khung nào khi chạy thật | [Xác nhận từ tài liệu SDK và thực nghiệm 2026-11-17] |
| Mỗi `apiKey` chỉ có **1 phiên hoạt động**; dùng lại refresh token làm server thu hồi mọi phiên của key (401103). Tối đa 10 kết nối WebSocket mỗi client | [Xác nhận từ tài liệu SDK]; lấy token mới có làm rớt WebSocket đang mở hay không: tài liệu không nêu |

### Quan sát thật 2026-11-17 (3495 frame, 09:05 đến 09:20, VIC/HPG/FPT, `wss://stream.ssi.com.vn/ws/v3`)
- **[Xác nhận bằng thực nghiệm 2026-11-17]** Giá `quote` và `trade` tính bằng **đồng** (HPG 20850, FPT 49400). `QUOTE_PRICE_MULTIPLIER = 1`; mẫu 45.45 trong tài liệu SSI không đúng với thực tế.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** Mỗi `quote` luôn có 10 mức mỗi phía, mức đệm là `["0","0"]`, chỉ 3 mức đầu là thật (2649/2649 frame); `parse_quote` bỏ mức có giá hoặc khối lượng 0.
- **[Xác nhận bằng thực nghiệm 2026-11-18] Số mức thật trong một frame không luôn là 3:** trên toàn bộ 1.299 mã, `book_snapshot.n_bids`/`n_asks` (số mức khác 0 mà frame mang theo) lên tới 10; 75.962 snapshot bên mua và 80.896 bên bán có đủ 10 mức, 391 mã có hơn 3 mức lúc nào đó. Ghi chú "chỉ 3 mức đầu là thật" ở trên đúng với 3 mã VIC, HPG, FPT lúc 09:05-09:20 ngày 17/11, không đúng chung. Collector vẫn chỉ **lưu 3 mức** (cột `bid_p1..3`...), nên mọi chỉ số (spread, OBI, độ sâu 3 mức) tính trên 3 mức; `raw_message` giữ đủ 10 mức nên dựng được độ sâu sâu hơn nếu cần.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** `quote` là **snapshot đầy đủ**, không phải delta: 1368/2649 cặp frame liên tiếp giống hệt nhau, 1129 cặp chỉ khác 1 mức nhưng vẫn mang đủ cả 6 mức.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** Cờ phiên (`market.FLAG`, `{"b":"HOSE","t":"...","f":"LO"}`) **chỉ gửi khi đổi trạng thái**, không gửi lại khi subscribe: kết nối lúc 09:05 không nhận được cờ ATO, chỉ nhận `LO` lúc 09:15:00. Hệ quả: phải kết nối trước khi cờ đổi, và nạp lại cờ từ SQLite khi collector khởi động lại.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** `market.VIC/HPG/FPT` không gửi frame nào (không có trần/sàn/tham chiếu qua WebSocket). **Quyết định:** collector **không còn subscribe `market.<mã>`**: topic này không cho frame nào nên chỉ tốn chỗ trong giới hạn topic. Mỗi mã chỉ còn `quote.<mã>` và `trade.<mã>`, cộng `market.flag` một lần cho cả sàn (410 mã = 821 topic = 42 khung SUBSCRIBE; 30 mã = 61 topic = 4 khung; 20 topic/khung). **Hệ quả:** không có nguồn trần/sàn/tham chiếu (`ceiling`/`floor`/`ref`) nào trong luồng WebSocket, nên bảng `market_ref` không được điền, kiểm tra `OUT_OF_BAND` không chạy và báo cáo chất lượng đếm các snapshot đó trong `snapshots_without_ref`. Nếu sau này cần các giá này thì phải lấy từ nguồn khác (REST master data; tài liệu đã đọc không nêu đường dẫn trong docs đã đọc).
- **[Xác nhận bằng thực nghiệm 2026-11-17]** **0 frame HEARTBEAT trong 15 phút**, kết nối vẫn mở khi client không gửi gì.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** Khớp mở cửa: toàn bộ trade mở cửa mang `t` = `09:15:00.005` (FPT 240, HPG 147, VIC 14 trade, cùng một giá); không có trade nào trước 09:15:00; trade liên tục đầu tiên từ `09:15:01.649`. Một trade HPG ở `09:15:00.438` (giá mở cửa) không phân loại được. Các trade trong `[09:15:00, 09:15:01)` được lưu trong `trade_tick` nhưng không cộng vào `volume` của thanh phút (`config.OPENING_MATCH_WINDOW`; trong cả sáu phiên HOSE không có tick nào trước 09:15:00).

### Các điểm đã đối chiếu với dữ liệu thật
1. ~~Cách gắn token và vai trò `client_id`~~: đã xác nhận bằng thực nghiệm 2026-11-16 (header `Authorization: Bearer`, không `client_id`, không OTP). Nếu sau này server đòi OTP thì dừng và báo, không dùng OTP.
2. **[Xác nhận bằng thực nghiệm 2026-11-17]** `quote` luôn là **snapshot đầy đủ** (không phải delta): 2649/2649 frame của VIC/HPG/FPT mang đủ 3 mức thật mỗi phía (+7 mức đệm `["0","0"]`). Bằng chứng: giữa hai frame liên tiếp của cùng mã, 1368/2649 cặp giống hệt nhau (server gửi lại nguyên trạng thái) và 1129 cặp chỉ khác đúng 1 trong 6 mức nhưng frame sau vẫn mang đủ cả 6 mức (ví dụ HPG bid1 179700→179800, 5 mức còn lại gửi lại không đổi). Thứ tự tốt nhất trước: không có sổ chéo, sai thứ tự hay giá ngoài biên trong 1281 snapshot đã lưu. Tài liệu SSI báo bản nâng cấp sau sẽ chỉ gửi phần thay đổi: nếu thấy frame ít hơn 3 mức/phía mà không phải do sổ trống thì phải xử lý delta (chỉ cần đến nếu SSI đổi hành vi). **Đóng mục snapshot hay delta:** phiên 18/11 (853.426 khung của 1.299 mã) nhất quán với snapshot đầy đủ: 197.233 khung giống hệt khung liền trước của cùng mã (chỉ xảy ra nếu mỗi khung mang đủ trạng thái), 0 `PARSE_ERROR`, không thấy dấu hiệu delta. Nếu SSI đổi hành vi thì phải làm lại mục này.
3. Đơn vị giá: **[Xác nhận bằng thực nghiệm 2026-11-17]** `quote` và `trade` đều tính bằng **đồng** (HPG 20850, FPT 49400; xem `data/smoke/ws_20261117T090521.jsonl`). Do đó `QUOTE_PRICE_MULTIPLIER = 1`, thay cho giá trị 1000 dùng ban đầu (mẫu 45.45 trong tài liệu SSI không phản ánh thực tế). `parse_*` báo lỗi nếu gặp giá không nguyên đồng thay vì cắt cụt. Đơn vị của `market.<mã>` (trần/sàn/tham chiếu) không cần dùng: server không gửi frame nào cho topic này.
4. Múi giờ của `t` (giờ Việt Nam: trung vị độ trễ tick sáng 18/11 là 0,056 giây), tần suất cập nhật (độ phân giải giây).
5. Cú pháp subscribe `quote.SYM` có/không `@tick`: `quote.VIC` (không `@tick`) được chấp nhận (2026-11-16); collector subscribe không có `@tick` và nhận dữ liệu trong cả sáu phiên. `LIST_SUBSCRIPTION` trả `{"trading":"","data":"<topic nối bằng ;>"}` [Xác nhận bằng thực nghiệm 2026-11-16].
6. Cờ phiên thực tế: cờ `LO` của HOSE đến lúc 09:15:00 và 13:00:00, đúng đầu hai đợt khớp liên tục, nên `LO` được dùng làm cờ khớp liên tục.
   - Khung giờ dự phòng khi snapshot chưa có `session_flag` nay **theo từng sàn** (`config.CONTINUOUS_WINDOWS_BY_BOARD`, `config.AUCTION_WINDOWS_BY_BOARD`); xem mục 1.1. `config.CONTINUOUS_WINDOWS` vẫn là khung của HOSE (09:15-11:30, 13:00-14:30) và không đổi.
   - **[Xác nhận bằng thực nghiệm 2026-11-17]** Server không gửi `market.<mã>` nên không có `market_ref`/board theo mã. Collector/Pipeline (không đổi) coi mọi mã là `config.DEFAULT_BOARD = "HOSE"` khi gắn cờ nên cột `book_snapshot.session_flag` sai với HNX/UPCOM; lớp phân tích tự xác định board từ `symbol_board` (mục 1.1). Kiểm tra `OUT_OF_BAND` chỉ chạy khi có `market_ref`; số snapshot không có tham chiếu được báo trong `data_quality_report` (`snapshots_without_ref`). Cờ phiên chỉ được gửi khi đổi trạng thái nên được nạp lại từ SQLite khi collector khởi động lại.
7. Chiều heartbeat: `docs/ssi/04` ghi server gửi `PING`, client trả `PONG` có `time`; SDK lại tự gửi `{"method":"PING_PONG","channel":"HEARTBEAT"}` từ client. Collector ghi mọi frame `HEARTBEAT` vào `collector_events`, và trong sáu phiên không có sự kiện nào như vậy, nên dữ liệu không cho biết chiều heartbeat; collector không phụ thuộc vào nó (smoke test 2026-11-16 17:34: 60 giây không có PING).
8. Bước giá (tick size) theo mức giá và sàn: **đã xác minh 23/11/2026** từ hai nguồn (mục 16), cài ở `finance.metrics.tick_size`.
9. **Quy tắc phiên**: chỉ collector giữ token và kết nối WebSocket; dashboard Streamlit không bao giờ gọi `auth`; không chạy smoke test hay xin token thủ công khi collector đang chạy.
10. Đơn vị giá, số mức giá, snapshot hay delta và múi giờ của `t` đã được đối chiếu bằng frame thật (mục 2, 3 và 4).

11. **Danh sách mã theo sàn (REST `GET /api/v3/data/securitiesByBoard?board=HOSE`, quan sát 2026-11-17; mẫu response chưa có trong tài liệu SSI).** Response là một danh sách (không bọc ngoài) gồm **926** phần tử, `board` = `HOSE` ở cả 926 phần tử, 19 trường giống nhau ở mọi phần tử: `symbol`, `symbolNameVi`, `symbolNameEn`, `board`, `lotSize`, `maturityDate`, `firstTradingDate`, `lastTradingDate`, `cwUnderlyingSymbol`, `cwExercisePrice`, `cwExecutionRatio`, `listedShare`, `icbCode`, `icbName`, `iIndex`, `iNav`, `openInterest`, `settlementPrice`, `stockType`. Phản hồi thô lưu ở `data/smoke/securities_HOSE.json` (không commit). **Danh sách có lẫn loại không phải cổ phiếu:** theo trường `stockType` có `Stock` 410, `CW Product` 461, `ETF Product` 21, `Investment Fund` 3 và `null` 31 (gồm các mã chỉ số như `VN30`, `VNINDEX`, `VN100` và 3 mã 3 chữ cái `AMY`, `BMJ`, `ATP`). Cả 410 mã `stockType = Stock` đều có 3 chữ cái (lô 100); chứng quyền có 8 ký tự và lô 10; ETF/quỹ có tiền tố `FU` và lô 1. Cả 30 mã trong `watchlist.txt` đều có trong danh sách và đều là `Stock`. **Đã xác nhận (chủ dự án, 2026-11-17):** trường mã = `symbol`, trường loại = `stockType`, chỉ lấy `stockType == "Stock"`; 3 mã `AMY`, `BMJ`, `ATP` (`stockType` rỗng, `lotSize` rỗng) bị loại. `python scripts/list_securities.py --board HOSE --write-watchlist hose_all.txt` ghi `hose_all.txt` (410 mã, đã commit, danh sách mã công khai). Giới hạn tần suất của endpoint: 20 request.

### 1.1 Ba sàn: ánh xạ mã sang sàn, cờ phiên theo sàn và lịch dự phòng

**Quy tắc làm việc (từ 2026-11-17): không sửa collector/pipeline trước phiên 18/11.** Mọi xử lý theo sàn nằm ở **lớp phân tích** (materialize, bars, báo cáo) và đọc dữ liệu đã thu.

**Bản collector biết sàn (nạp CSV, ghi `symbol_board`, gắn cờ theo sàn ngay lúc thu): các commit nằm trong lịch sử `main`, nhưng mã collector đó không còn trong `main`** (kiểm bằng git, chỉ đọc):
- Đỉnh nhánh `feature/board-aware-collector` (`9df0b3b`, 17/11 12:58; bản cục bộ và `origin` giống nhau) **là tổ tiên của `main`** (`git merge-base --is-ancestor`), và `git log main..feature/board-aware-collector` rỗng.
- Cùng ngày lúc 15:26, commit `847c13a` trên `main` hoàn tác phần collector: chỉ đổi `collector/main.py`, `collector/pipeline.py`, `data/schema.py` và `tests/test_boards.py`; ba tệp mã sau commit này trùng với `4527fb0` (trước các commit biết sàn). Message của commit: "restore collector, pipeline and schema to the proven state before the 18/11 session. The board-aware collector work is kept on branch feature/board-aware-collector."
- Sau đó collector chỉ thay đổi vì watchdog (`960cd64`, `8dbc098`, mục 12); `src/liquidity_lens/collector/` của `main` không nhắc đến `symbol_board`. `git merge` nhánh này không đem mã trở lại, vì nhánh đã là tổ tiên của `main`.

**Quan sát thật 2026-11-17 và 2026-11-18 (CSDL thu của hai ngày; 17/11 collector chạy từ 09:55, 18/11 từ 08:48):**
- **[Xác nhận bằng thực nghiệm 2026-11-17 và 2026-11-18]** `market.FLAG` gửi cờ của cả bốn sàn (`HOSE`, `HNX`, `UPCOM`, `DER`) và chỉ khi đổi trạng thái. Các giá trị cờ đã thấy: **`ATO`, `LO`, `BREAK`, `ATC`, `C`**. Giờ trong bảng là thời điểm `t` của thông điệp cờ (giờ Việt Nam):

| Cờ | HOSE | HNX | UPCOM | DER |
|---|---|---|---|---|
| `ATO` | 18/11 09:00:02 | không có | không có | không thấy |
| `LO` (liên tục, buổi sáng) | 18/11 09:15:00 | 18/11 09:00:00 | 18/11 09:00:05 | 18/11 09:00:05 |
| `BREAK` (nghỉ trưa) | 17/11 và 18/11 11:30:00 | 17/11 và 18/11 11:30:00 | 17/11 11:30:00; 18/11 **11:30:01** | 11:30:00 |
| `LO` (liên tục, buổi chiều) | 13:00:00 | 13:00:00 | 17/11 13:00:00; 18/11 **13:00:01** | 13:00:00 |
| `ATC` | 14:30:00 | 14:30:00 | không có | 14:30:00 |
| `C` (đóng cửa) | 17/11 14:45:01; 18/11 14:45:03 | 17/11 14:45:00 đến 14:45:01; 18/11 14:45:00 và 14:45:02 | 17/11 15:00:02; 18/11 15:00:06 | 14:45:00 đến 14:45:02 |

  Tên cờ liên tục của cả ba sàn là `LO`. HNX **không** có `ATO` (vào thẳng `LO` lúc 09:00:00) và **không** có cờ `PLO`: sau `ATC` nó chuyển thẳng sang `C` lúc 14:45 (cả hai ngày). UPCOM không có `ATC` và đóng cửa lúc 15:00.
- **[Xác nhận bằng thực nghiệm 2026-11-18]** Thông điệp cờ của UPCOM đến muộn hơn HOSE/HNX khoảng 1 giây tại các mốc đổi phiên (`BREAK` 11:30:01, `LO` 13:00:01) và `LO` buổi sáng lúc 09:00:05 (HNX 09:00:00). Hệ quả: quote đầu phiên chiều của UPCOM mang `t` = 13:00:00 nằm trước cờ `LO` 13:00:01 nên bị gán `BREAK` (18/11: 308 snapshot của 117 mã, tất cả có `t` đúng 13:00:00.000, nhận 2 đến 5 giây sau đó); HOSE/HNX có cờ `LO` đóng dấu 13:00:00 nên không gặp hiện tượng này.
- **[Xác nhận bằng thực nghiệm 2026-11-17]** Danh sách mã theo sàn từ REST `securitiesByBoard`, chỉ giữ `stockType == "Stock"`: **HOSE 410, HNX 299, UPCOM 808** mã (`hose_all.txt`, `hnx_all.txt`, `upcom_all.txt`); không mã nào nằm ở hai sàn.
- **[Xác nhận bằng thực nghiệm 2026-11-17 và 2026-11-26] Collector hiện tại gắn cờ của HOSE cho mọi mã, nên cột `book_snapshot.session_flag` sai với mã HNX và UPCOM.**
  - Mã: `collector/pipeline.py` lấy `board = ref.board if ref else config.DEFAULT_BOARD` (`"HOSE"`) rồi gắn cờ mới nhất của sàn đó; `market_ref` có 0 dòng (không có frame `market.<mã>`), nên mọi snapshot nhận cờ của HOSE.
  - Bảng `session_flag` **có phân biệt sàn**: cột `board` lấy từ trường `b` của `market.flag`; ngày 26/11 có 35 dòng của HOSE, HNX, UPCOM và DER. Lỗi chỉ ở cột `book_snapshot.session_flag`.
  - 17/11: 2060 snapshot mang cờ `C` (cờ đóng cửa của HOSE lúc 14:45:01) trong khi UPCOM vẫn giao dịch liên tục đến 15:00 (cờ hiệu lực của UPCOM lúc đó là `LO`).
  - 26/11 (đếm trên bản sao DB đầy đủ, chỉ đọc; nhóm theo sàn của mã trong `symbol_board`, khung giờ theo `received_at`):

| Khung giờ nhận | Cờ của từng sàn trong `session_flag` | Cờ lưu trong snapshot (số snapshot) |
|---|---|---|
| 09:00:10-09:14:55 | HOSE `ATO`; HNX, UPCOM `LO` | HOSE `ATO` 20.927; **HNX `ATO` 6.899; UPCOM `ATO` 5.364** |
| 14:30:10-14:44:55 | HOSE, HNX `ATC`; UPCOM `LO` | HOSE `ATC` 23.220; HNX `ATC` 2.342; **UPCOM `ATC` 1.829** |
| 14:45:10-15:00:00 | HOSE `C`; UPCOM `LO` | **UPCOM `C` 2.003** |

  - Cả ngày 26/11: UPCOM có 11.390 snapshot mang `ATO` và 1.875 mang `ATC` dù sàn này không có hai cờ đó; HNX có 13.059 snapshot mang `ATO` dù không có phiên ATO.
  - **Lớp phân tích bỏ qua cột này** và dùng cờ hiệu lực theo sàn (bên dưới).

**Ghi nhận thêm:**
- Ngày 26/11 có 332 snapshot (mã HNX) cờ rỗng, nhận từ 08:59:59.050 đến 09:00:00.027, đều trước snapshot đầu tiên có cờ (09:00:00.050). Khả năng là lúc đó collector chưa có cờ HOSE nào trong ngày.
- Cờ của HNX sau 14:45 ngoài `C`: quy chế có phiên `PLO` 14:45-15:00 nhưng trong sáu phiên thu không có cờ `PLO`, dữ liệu chuyển thẳng sang `C`.
- Cờ của DER không được dùng (phái sinh không nằm trong phạm vi).
- Ngày nghỉ lễ khai báo trong `config.MARKET_HOLIDAYS` (hiện có 24/11/2026); đồ án không xử lý riêng ngày có phiên đặc biệt.
- Độ trễ cờ UPCOM trong sáu phiên: cờ `LO` buổi sáng đến từ 09:00:00 đến 09:00:07; ở 11:30 và 13:00 trễ không quá 1 giây.

**Lớp phân tích (đã làm):**
1. **Bảng `symbol_board(symbol, board)`**: `python scripts/load_symbol_board.py [--db PATH]` nạp từ `hose_all.txt`, `hnx_all.txt`, `upcom_all.txt` bằng `CREATE TABLE IF NOT EXISTS`; script chỉ ghi bảng này (không tạo hay sửa bảng khác), không bao giờ tạo CSDL mới, dừng và không ghi gì nếu một mã nằm ở hai sàn, chạy lại an toàn. Khi bảng rỗng hoặc chưa có, mọi mã được coi là HOSE như trước và báo cáo in cảnh báo.
2. **Cờ hiệu lực của mỗi snapshot** = cờ gần nhất (tại hoặc trước `ts`, cùng ngày) của **sàn của mã** trong bảng `session_flag` (`analytics/sessions.py`); nếu sàn đó chưa có cờ nào trong ngày thì dùng lịch dự phòng bên dưới; mã không có trong `symbol_board` thì **không có cờ và không có thanh** (không đoán).
3. **Thanh phút và `volume`:** chỉ snapshot có cờ hiệu lực là `LO`; loại trừ khớp định kỳ mở cửa khỏi `volume` chỉ áp dụng cho mã HOSE.
4. **`data_quality_report` / `scripts/materialize.py`:** thống kê theo sàn (số mã mong đợi, số mã có snapshot, snapshot theo cờ hiệu lực, số snapshot phải dùng lịch dự phòng), số snapshot của mã chưa có trong `symbol_board`, và **danh sách khoảng đứt kết nối** dựng lại từ `collector_events` (`disconnect`, `collector_stopped`, `restart_without_summary`; mốc bắt đầu của trường hợp collector bị tắt không ghi `SESSION_SUMMARY` là ước lượng, đánh dấu `~`).

**Lịch phiên dự phòng theo sàn** (chỉ dùng khi sàn đó chưa có cờ nào trong ngày; nguồn: quy chế HOSE/HNX do chủ dự án tra, **không phải dữ liệu SSI**):

| Sàn | Liên tục | ATO | ATC | Sau giờ |
|---|---|---|---|---|
| HOSE | 09:15-11:30, 13:00-14:30 | 09:00-09:15 | 14:30-14:45 | không |
| HNX | 09:00-11:30, 13:00-14:30 | không | 14:30-14:45 | PLO 14:45-15:00 |
| UPCOM | 09:00-11:30, 13:00-15:00 | không | không | không |

Hạn chế đã biết: một ngày có 1517 mã sẽ cho hàng triệu snapshot; `materialize_metrics` nạp cả ngày vào bộ nhớ (hôm nay 355 nghìn snapshot mất khoảng 24 giây). Số topic khi theo dõi cả ba sàn là 3035 (152 khung SUBSCRIBE với `market.<mã>`; xem nhánh collector cho phương án bỏ `market.<mã>`).

## 2. Công thức (đơn vị nội bộ: VND, số nguyên)

- `mid = (ask1 + bid1)/2`; `spread = ask1 − bid1`; `spread_bps = spread/mid × 10000`; `spread_ticks = spread/tick_size(mid, sàn)` (bước giá theo mục 16).
- `OBI_k = (ΣV_bid − ΣV_ask)/(ΣV_bid + ΣV_ask)` trên k mức tốt nhất, k = 1 và 3. Thuộc [−1, 1].
- `depth_qty(side,k) = ΣV`; `depth_value(side,k) = ΣP×V` (VND).
- Trượt giá mua khối lượng Q: duyệt các mức bán, `avg = Σ(P×Q_i)/Q`, `slippage_bps = (avg−mid)/mid × 10000`; nếu Q lớn hơn độ sâu k mức: không khớp hết, **không ngoại suy**.
- Rolling Z-score: `z_t = (x_t − μ)/σ` với μ, σ (sample, ddof=1) tính trên tối đa `w` quan sát **trước** t, cùng nhóm (mã, ngày, AM/PM). Không đủ `min_periods` hoặc σ = 0 → không tính. Mặc định `w=30`, `min_periods=15` (lựa chọn thiết kế). Từ 23/11/2026 có thêm sàn mẫu số cho OBI3 và volume, điều kiện ALERT ≥ 2 phút liên tiếp và điều kiện GTGD lũy kế (mục 2.3); z vững (median/MAD) chỉ là tùy chọn `config.ZSCORE_METHOD = "robust"`, mặc định vẫn là z chuẩn. **Cửa sổ là 30 thanh (bar), không phải 30 phút**: phút không có thanh (sổ không đổi, không có snapshot mới) bị bỏ qua nên cửa sổ thực tế rộng hơn (mục 2.2). Riêng `spread_bps` có **sàn σ tương đối**: `σ_eff = max(σ, 0,10 × |μ|)` (`config.SPREAD_SIGMA_FLOOR_REL`); OBI3 và volume giữ quy tắc cũ.
- Ngưỡng cảnh báo hiệu chỉnh bằng phân vị phân phối |z| thực tế, không đặt tùy ý: **WATCH = p95, ALERT = p99, tính riêng cho từng chỉ số** (`obi3`, `spread_bps`, `volume`), gộp ba sàn. Tham số nằm ở `config.py` (`CALIBRATION_DATES`, `ALERT_WATCH_PERCENTILE`, `ALERT_ALERT_PERCENTILE`, `THRESHOLD_FINAL_MIN_SESSIONS`); chi tiết ở mục 2.1.
- Mọi chỉ số chỉ trên phần sổ lệnh nhìn thấy (k mức), không phải toàn bộ sổ lệnh.

### 2.1 Hiệu chỉnh ngưỡng cảnh báo

**Trước khi hiệu chỉnh (2026-11-18, ngưỡng cố định 2,0 / 3,0, là tham số mặc định của `materialize_metrics`, chưa có cơ sở thống kê):** 12.286 cảnh báo trên 68.502 bar; 10.249 bar (15,0%) có ít nhất một cảnh báo. Phân vị thực tế của |z| cho thấy 2,0 chỉ ở khoảng p90 và 3,0 ở khoảng p97, thấp hơn mục tiêu p99.

**Thiết kế (đã cài đặt, `analytics/calibration.py`):** `scripts/materialize.py` tính `metrics_1m`, rồi `calibrate_thresholds` lấy |z| của các ngày trong `config.CALIBRATION_DATES` để ra ngưỡng từng chỉ số, rồi `rebuild_alerts` ghi lại `alerts` của ngày đó từ z đã lưu. Công thức z-score không đổi. Hiệu chỉnh và đánh giá trên cùng dữ liệu luôn cho đúng 5% / 1% theo cấu trúc (p99 của một mẫu bị chính mẫu đó vượt 1%), nên báo cáo gắn nhãn `in-sample` / `out-of-sample` và chỉ các ngày ngoài mẫu mới kiểm tra được ngưỡng.

**Trạng thái (quyết định 25/11/2026): hiệu chỉnh chính thức trên 4 phiên 18, 19, 23 và 25/11** (`config.CALIBRATION_DATES`; 24/11 là ngày nghỉ lễ; 20/11 là phiên một phần, không dùng, mục 12), đủ `THRESHOLD_FINAL_MIN_SESSIONS` = 4. Đánh giá ngoài mẫu bắt đầu từ 26/11: bốn phiên trên là **trong mẫu** (tỷ lệ chạm ngưỡng theo cấu trúc, khoảng 5% và 1%); 20/11 là ngày ngoài mẫu duy nhất hiện có nhưng là phiên một phần.

Ngưỡng chính thức (|z|, WATCH = p95 / ALERT = p99, gộp ba sàn; số quan sát): OBI3 **2,5127 / 3,9878** (176.661); spread_bps **1,4848 / 2,4823** (176.661); volume **2,4567 / 7,6052** (151.834). Ngưỡng tạm thời trước đó (chỉ 18/11): 2,5105 / 3,9647; 1,4429 / 2,4558; 2,5060 / 7,8358. Chênh giữa hai bộ dưới 3,1% (lớn nhất là volume ALERT, 7,8358 xuống 7,6052).

**Nhãn trên dashboard (25/11/2026).** Các chip và thẻ không còn cứng chữ "ngưỡng tạm thời": nhãn do `app/labels.py` tạo từ số phiên hiệu chỉnh có z-score. Từ `THRESHOLD_FINAL_MIN_SESSIONS` phiên trở lên: "ngưỡng p95/p99 hiệu chỉnh trên N phiên"; ít hơn: "ngưỡng tạm thời". Banner trang Cảnh báo và trang Phương pháp ghi "Chưa đánh giá ngoài mẫu; đánh giá từ 26/11"; không dùng chữ "đã kiểm định" hay "xác nhận" vì chưa có đánh giá ngoài mẫu.

**25/11 vào hiệu chỉnh là một nới lỏng điều kiện "đối chiếu khớp", không phải 25/11 khớp.** Điều kiện đặt ra là khoảng đứt nhỏ và đối chiếu khớp. Khoảng đứt 13:00:00-13:01:42 nhỏ (khoảng 1,7 phút trong 330 phút giao dịch) và cờ phiên đạt (0 snapshot bị gán BREAK sau quy tắc BREAK cũ). Nhưng đối chiếu `securitiesSummary` cấp mã ngày 25/11 là **0/15 mã khớp** (chênh từ -0,10% đến -4,99% khối lượng) và VNINDEX lệch -1,51% (các ngày 18, 19, 23: -0,12% đến -0,16%; cấp mã đều 0,00%). Chủ dự án chấp nhận dùng 25/11 vì chênh lệch được giải thích **hoàn toàn** bằng khoảng đứt 13:00:00-13:01:42 (khoảng hụt `total_vol` do sàn gửi bằng đúng chênh lệch của từng mã; mục 18). Đây là quyết định nới lỏng điều kiện, ghi lại để người đọc không hiểu nhầm.

**Kiểm tra độ nhạy trước khi áp dụng (25/11/2026, chỉ đọc, log chạy `calibration_proposal_2026-11-25.txt`):** tính lại ngưỡng khi **loại các thanh phút 13:00-13:05 của 25/11** khỏi hiệu chỉnh: mọi ngưỡng đổi 0,000% (các thanh 13:00-13:05 không có z vì mỗi buổi cần 15 thanh trước khi có z, nên không thanh nào bị loại khỏi mẫu z). Thử chặt hơn, loại mọi z của thanh 13:00-13:35 ngày 25/11 (cửa sổ z 30 thanh còn chứa các thanh đầu buổi chiều): 3.117 z (OBI3, spread_bps) và 2.783 z (volume) bị bỏ; ngưỡng đổi tối đa 0,58% (volume ALERT 7,6052 xuống 7,5611; các ngưỡng khác dưới 0,3%). Mọi thay đổi dưới 1% nên dùng ngưỡng đầy đủ 4 ngày.

**Độ ổn định giữa các ngày (|z|, p95 / p99 riêng từng ngày):**

| Ngày | OBI3 | spread_bps | volume |
|---|---|---|---|
| 18/11 | 2,511 / 3,965 | 1,443 / 2,456 | 2,506 / 7,836 |
| 19/11 | 2,535 / 3,977 | 1,458 / 2,435 | 2,456 / 7,561 |
| 20/11 (không dùng) | 2,388 / 3,792 | 1,492 / 2,408 | 2,301 / 7,551 |
| 23/11 | 2,513 / 4,118 | 1,537 / 2,545 | 2,404 / 7,208 |
| 25/11 | 2,501 / 3,877 | 1,499 / 2,494 | 2,450 / 7,776 |

Trong 4 phiên hiệu chỉnh, biên độ (lớn nhất chia nhỏ nhất trừ 1) của WATCH là 1,3% (OBI3), 6,5% (spread_bps), 4,2% (volume); của ALERT là 6,2%, 4,5%, 8,7%. ALERT của volume dao động nhiều nhất giữa các ngày.

**Sàn σ của OBI3 (0,05829) vẫn lấy từ p10 của σ trượt ngày 18/11** (`config.SIGMA_FLOOR_SOURCE`); chưa tính lại trên 4 phiên và chưa đổi (đổi là đổi phương pháp, cần quyết định riêng).

**Lịch sử (trước 25/11): ngưỡng tạm thời, hiệu chỉnh trong mẫu** (mới có phiên 18/11). Bảng dưới đây là ngưỡng của phương pháp z cũ trên 18/11, giữ để truy vết:

| Chỉ số | WATCH (p95) | ALERT (p99) | số bar có z |
|---|---|---|---|
| obi3 | 2,620 | 4,270 | 46.034 |
| spread_bps | 2,749 | 5,295 | 42.109 |
| volume | 2,811 | 10,010 | 46.234 |

Kết quả trên 18/11 (trong mẫu): 6.720 cảnh báo (WATCH 5.374 + ALERT 1.346), 5.780 bar (8,4%) có ít nhất một cảnh báo; mỗi chỉ số đúng 5,00% bar có z đạt WATCH và 1,00% đạt ALERT (do cách hiệu chỉnh, không phải kết quả kiểm định).

**Đo thêm, chưa đổi quy tắc (18/11, ngưỡng p95/p99; các số trong mục 2.1 này là TRƯỚC sàn σ của spread_bps, xem mục 2.2 cho số sau sàn):**
- *Dấu của z với volume:* với ngưỡng mới, 2.312/2.312 cảnh báo volume có z > 0 (cũ: 3.241/3.245). z_volume thấp nhất là -2,36 (volume không âm nên z bị chặn dưới dù 74% bar có z_volume < 0), vì vậy cảnh báo volume thực chất chỉ báo "volume cao bất thường"; "volume thấp bất thường" không xảy ra dù 44% bar có volume = 0. Với obi3: 964 dương / 1.338 âm; spread_bps: 1.735 dương / 371 âm (spread nới nhiều hơn thu hẹp). Cột `z` của `alerts` đã mang dấu nên không cần tách cột; có thể tách khi hiển thị.
- *Gộp thành đợt (episode)* (cùng mã, cùng chỉ số, cách nhau <= 5 phút): cũ 12.286 cảnh báo thành 5.575 đợt; mới 6.720 thành 4.042 đợt (obi3 2.302 thành 1.135, spread_bps 2.106 thành 1.132, volume 2.312 thành 1.775). Riêng ALERT: 1.346 thành 1.194.
- *Phân bố theo giờ sau hiệu chỉnh (tỷ lệ bar có ít nhất một cảnh báo; cũ trong ngoặc):* 09:00-09:29 1,3% (2,0); 09:30 7,6% (14,1); 10:00 10,5% (18,5); 10:30 9,3% (17,2); 11:00 10,8% (19,4); 13:00 4,3% (7,5); 13:30 9,5% (17,1); **14:00-14:29 14,1% (23,7)**; 14:30-15:00 11,0% (20,6). Con số "29,6%" nêu trước đó là 2.730 cảnh báo chia 9.220 bar (một bar có thể có nhiều cảnh báo); tỷ lệ bar có cảnh báo của 14:00-14:29 trước hiệu chỉnh là 23,7%. Sau hiệu chỉnh 14:00-14:29 vẫn cao hơn giữa buổi (theo chỉ số 6,4-7,0% so với khoảng 4-5%), tức xu hướng tăng về cuối phiên chiều còn lại. Nguyên nhân khả dĩ (đề tài không kiểm định: hoạt động tăng trước ATC làm z so với 30 thanh trước lệch; 13:00-13:29 thấp vì cửa sổ z của buổi chiều cần `min_periods` = 15 phút).
- *Chưa lọc mã ít hoạt động, chưa cooldown:* mã ít hoạt động đóng góp rất ít cảnh báo (498 mã có hơn 90% bar volume = 0 chỉ tạo 151 cảnh báo cũ; nhóm 25% mã hoạt động nhất có 0,216 cảnh báo/bar). Gộp đợt giảm khoảng 40% số dòng nhưng mất thông tin đợt kéo dài bao lâu; đề xuất hiển thị theo đợt ở dashboard thay vì xóa dòng. Quyết định của chủ dự án: chưa áp dụng.

**Ghi atomic và kiểm tra sau khi ghi (sửa 2026-11-19).** Trước đó một ngày được ghi hai lần: `materialize_metrics` ghi `metrics_1m` và `alerts` với ngưỡng cố định 2,0/3,0 rồi commit, sau đó `scripts/materialize.py` hiệu chỉnh p95/p99 và ghi lại `alerts` ở một transaction khác. Ngắt giữa hai bước (xảy ra thật ngày 19/11: Ctrl+C khi chạy ngày 18/11) để lại `alerts` ngưỡng cố định: 10.902 dòng thay vì 6.916. Nay `materialize_metrics(..., calibration_dates=...)` tính ngưỡng **trước khi ghi** (từ z sắp ghi của ngày hiệu chỉnh cộng z đã lưu của các ngày hiệu chỉnh khác), ghi `metrics_1m` và `alerts` một lần trong **một transaction**, và `verify_alerts` đối chiếu `alerts` với số đếm theo z đã lưu và ngưỡng hiện hành ngay trong transaction; lệch thì `AlertMismatch` làm rollback cả ngày và script thoát với mã 3. `export_report_tables.py` cũng thoát mã 3 và ghi cảnh báo lớn khi bảng 5 thấy `alerts` không khớp. Công thức, tên file và tên hàm không đổi; không có `calibration_dates` thì hành vi cũ (ngưỡng cố định) được giữ. Test `tests/test_materialize_atomic.py` mô phỏng ngắt ở từng điểm.

### 2.2 Sàn σ cho z của spread_bps

**Vấn đề (đo trên 18/11, bản sao DB):** 208 bar có |z| > 100 (cao nhất 3.132, trong khi p99 là 5,3). Tính lại cửa sổ cho thấy cả 208 bar đều nằm trong cửa sổ mà `spread_abs` chỉ có **một giá trị** (spread đúng 1 hoặc 2 bước giá không đổi); σ còn lại chỉ do giá giữa (mid) nhúc nhích, σ/μ khoảng 0,05% (ví dụ ACV 10:11: μ = 26,42 bps, σ = 0,0128, z = 2.062 cho một lần spread tăng gấp đôi). 23,3% cửa sổ có `spread_abs` không đổi; 232/411 bar vượt p99 cũ nằm trong nhóm đó. Ngược lại 3.925 bar có σ đúng bằng 0 nên **không có z**: spread đứng yên rồi nhảy không tạo cảnh báo nào (điểm mù). `spread_ticks` chưa được điền (0/68.502 dòng) nên không có số liệu theo tick.

**Quyết định (chủ dự án, phương án A'):** sàn σ tương đối 10% cho `spread_bps`: `σ_eff = max(σ, 0,10 × |μ|)`, chỉ áp dụng cho spread (tham số `sigma_floor_rel` của `rolling_zscore`, mặc định 0 = quy tắc cũ cho OBI3 và volume). Với cửa sổ phẳng, ALERT (p99 = 5,3) nghĩa là spread lệch khoảng 53% so với trung bình, WATCH (p95 = 2,17) khoảng 22%. Hệ số 10% nằm ở đầu dưới của σ/μ tự nhiên (p25 = 17%) nên chỉ sàn các cửa sổ suy biến. **Điểm mù σ = 0 của spread đã được đóng** (46.034 bar có z, trước đó 42.109; bằng số bar của OBI3). Một chỉ số mà gần như mọi z bằng 0 (p95 = 0) không có ngưỡng thay vì ngưỡng 0 (`calibrate_thresholds`), tránh gắn cờ mọi bar.

**Kết quả trên 18/11 (trong mẫu, ngưỡng tạm thời; bảng độ nhạy do `scripts/materialize.py` in ra):**

| Sàn σ | WATCH / ALERT | số z | cảnh báo spread | mức ALERT | đợt | bar gắn cờ (mọi chỉ số) | max \|z\| |
|---|---|---|---|---|---|---|---|
| không sàn | 2,75 / 5,29 | 42.109 | 2.106 | 422 | 1.132 | 5.780 | 3.132 |
| 5% | 2,19 / 5,29 | 46.034 | 2.302 | 461 | 1.148 | 6.132 | 157,2 |
| **10% (áp dụng)** | 2,17 / 5,29 | 46.034 | 2.302 | 461 | 1.139 | 6.133 | 78,6 |

Tổng cảnh báo cả ba chỉ số: 6.916 (trước sàn: 6.720); bar có ít nhất một cảnh báo 6.133 (8,95%; trước 5.780, 8,4%). Số cảnh báo tăng một phần vì có thêm 3.925 bar đo được, không vì ngưỡng nới. Số cảnh báo luôn xấp xỉ 5% và 1% số z theo cách hiệu chỉnh trong mẫu; điều đổi thật là bar nào bị gắn cờ (còn 70% cảnh báo spread cũ) và thang của z (max 78,6 nên cắt hiển thị ±99 hầu như không còn tác dụng; vẫn giữ). Chạy lại `materialize` cùng một ngày không nhân đôi dòng ở `metrics_1m` và `alerts` (đã kiểm tra: 68.502 và 6.916 dòng sau mỗi lần chạy).

**Bề rộng cửa sổ thực tế:** vì cửa sổ là 30 thanh chứ không phải 30 phút, bề rộng theo thời gian của 30 thanh có trung vị 31 phút, p90 67 phút, p99 119 phút trên các cửa sổ có z (42.109) và 118 phút trên mọi cửa sổ spread có đủ lịch sử (46.034, `scripts/export_report_tables.py`, bảng 7); mã thưa thanh có cửa sổ rất rộng.

**Giới hạn còn lại:** sàn σ tương đối không giải quyết hết tính rời rạc của spread theo bước giá (spread chỉ nhảy theo bội của một tick; thay đổi một tick của spread hẹp luôn lớn so với μ). Hướng tốt hơn là sàn theo tick (σ_eff >= một tick quy ra bps) khi bảng bước giá được xác minh (đã làm ngày 23/11, xem phần sàn bước giá). Ước lượng thử bước giá từ sổ lệnh đã thu (khoảng cách dương nhỏ nhất giữa các mức; 1.176/1.299 mã có) cho p95/p99 = 1,45 / 2,48 và chỉ giữ 31% cảnh báo cũ, nên chưa dùng.

### 2.3 Z-score, sàn mẫu số, ALERT bền vững và điều kiện thanh khoản (Task 3, 23/11/2026)

**Vì sao.** Phiên 23/11 (trạng thái cũ) có 6.047 cảnh báo, 3.516 đợt, 1.186 ALERT trên 406 mã. ACV lúc 14:59 có volume z = +69,4 và spread z = +39,6 vì σ của mã ít giao dịch rất nhỏ: spread đứng yên ở 27,4 bps cả buổi chiều rồi nhảy một phút lên 136 bps, và volume vài trăm cổ phiếu mỗi phút rồi một phút 150.000.

**Quyết định của chủ dự án (23/11/2026): mặc định z chuẩn (standard) kèm sàn mẫu số mới; z vững (median/MAD) giữ làm tùy chọn.** Tên tham số là `config.ZSCORE_METHOD` (`"standard"` hoặc `"robust"`); code của z vững không bị xóa.

**Cài đặt (`finance/zscore.py`, `analytics/alerts.py`, `analytics/materialize.py`; mọi tham số trong `config.py`).**
1. Z chuẩn: `z = (x − trung bình)/σ`, σ mẫu (ddof = 1) của tối đa 30 thanh, tối thiểu 15 quan sát, cùng nhóm (mã, ngày, buổi). Z vững (tùy chọn): `z = (x − median)/(1,4826 × MAD)` trên cùng cửa sổ.
2. Sàn mẫu số: `σ_eff = max(σ, rel × |tâm|, abs)`, tâm là trung bình (standard) hoặc trung vị (robust).
   - **OBI3**: abs = 0,05829 (`OBI3_SIGMA_FLOOR_ABS`), không có sàn tương đối.
   - **spread_bps**: `σ_eff = max(σ, 10% × |trung bình|, k × tick_bps)`, `tick_bps = tick_size(mid, sàn) / mid × 10⁴` của chính thanh phút đó, `k = SPREAD_SIGMA_FLOOR_TICKS = 1` (quyết định ngày 23/11/2026, thay sàn p10; xem dưới).
   - **volume**: rel = 10% (`VOLUME_SIGMA_FLOOR_REL`) và abs = 1.000 cổ phiếu (`VOLUME_SIGMA_FLOOR_ABS`), tức 10 lô chẵn (lô 100 cổ phiếu): dưới cỡ này một thay đổi của khối lượng nằm trong độ thô của lô và nhiễu của mã mỏng.
   - Cơ sở của sàn abs của OBI3: **p10 của phân phối σ trượt** (cửa sổ 30 thanh, ≥ 15 quan sát, cùng nhóm với z) trên phiên hiệu chỉnh 18/11 (46.145 cửa sổ), tính bằng `scripts/compute_sigma_floors.py` ngày 23/11/2026, ghi ở `config.SIGMA_FLOOR_SOURCE`. OBI3 không có cửa sổ nào σ = 0 (p5 = 0,0366; p10 = 0,0583; trung vị 0,193) nên p10 có ý nghĩa.
   - **Vì sao spread_bps dùng sàn theo bước giá thay cho p10.** Với spread_bps 8,5% cửa sổ có σ = 0 (spread đứng yên), nên p10 của σ chỉ là 0,0151 bps, thấp hơn nhiều sàn tương đối (3 bps ở spread 30 bps), tức không có tác dụng. Spread nhảy theo bậc của bước giá: khi spread đứng yên ở 1 bước giá rồi nới thêm 1 bước thì chênh lệch đúng bằng 1 bước giá (`tick_bps`). Đặt sàn mẫu số bằng `k × tick_bps` làm z xấp xỉ **số bước giá spread nới rộng so với mức bình thường** (k = 1): nới 1 bước cho |z| ≤ 1; nới 5 bước cho |z| ≈ 5, bất kể mã giá thấp hay cao và bất kể spread bps của mã đó, nên thang z so sánh được giữa các mã có bước giá khác nhau. Bước giá lấy tại giá giữa của chính thanh phút (`finance.metrics.tick_size`, bảng ở mục 16).

**Bảng nhạy của k (spread_bps; ngưỡng p95/p99 hiệu chỉnh trên 18/11; điều kiện 2 phút và 0,5 tỷ; `scripts/spread_floor_sensitivity.py`, `docs/validation/spread_floor_sensitivity.csv`; giá giữa của thanh suy ra từ spread_abs và spread_bps).**

| Sàn | p95 / p99 | 18/11: ALERT / mã có cảnh báo / max \|z\| | 23/11: ALERT / mã có cảnh báo / max \|z\| | SIP 14:19 | ACV 14:59 |
|---|---|---|---|---|---|
| p10 (trước): 10% + 0,01508 bps | 2,17 / 5,30 | 69 / 241 / 78,6 | 49 / 224 / 49,8 | z 49,8 ALERT | z 39,6 WATCH |
| k = 0,5 | 1,85 / 3,18 | 131 / 242 / 46,5 | 135 / 222 / 29,8 | z 10,0 ALERT | z 8,0 WATCH |
| **k = 1** | 1,44 / 2,46 | 131 / 165 / 41,1 | 175 / 158 / 27,9 | z 5,0 ALERT | z 4,0 WATCH |
| k = 2 | 1,07 / 1,95 | 118 / 118 / 20,5 | 134 / 124 / 13,9 | z 2,5 ALERT | z 2,0 WATCH |

Đổi sang sàn theo bước giá làm z của spread thành "số bước giá": ngưỡng p95/p99 của spread giảm từ 2,17 / 5,30 xuống 1,44 / 2,46, |z| lớn nhất ngày 23/11 từ 49,8 xuống 27,9, và số mã có cảnh báo spread giảm (224 xuống 158) nhưng số ALERT spread tăng (49 xuống 175) vì ngưỡng thấp hơn và chuỗi 2 phút dễ đạt hơn. SIP 14:19 (z = 5,0, tức spread nới 5 bước giá) vẫn là ALERT; ACV 14:59 (z = 4,0) là WATCH vì chỉ một phút cuối buổi. Kết quả toàn bộ sau khi áp dụng k = 1 và tính lại DB chính (cảnh báo / đợt / ALERT / mã có cảnh báo): 18/11 4.863 / 2.650 / 278 / 286; 19/11 4.897 / 2.584 / 305 / 274; 20/11 2.648 / 1.414 / 179 / 235; 23/11 4.848 / 2.558 / 360 / 262 (trước khi đổi sàn spread: 5.311 / 2.994 / 216 / 285; 5.240 / 2.906 / 182 / 271; 2.839 / 1.602 / 124 / 233; 4.952 / 2.809 / 234 / 260). Các số của phương án (c) ở bảng so sánh phía dưới được tính với sàn p10 cũ của spread.
3. ALERT bền vững (`ALERT_MIN_CONSECUTIVE_MINUTES = 2`): chỉ những phút nằm trong một chuỗi từ 2 phút liên tiếp trở lên (cùng mã, cùng chỉ số) có |z| ≥ ngưỡng p99 mới là ALERT; một phút đơn lẻ vượt p99 là WATCH (|z| và giá trị không đổi). Phút không có thanh ngắt chuỗi.
4. Điều kiện thanh khoản (`ALERT_MIN_CUM_TRADE_VALUE_VND` = 0,5 tỷ): không phát cảnh báo nào (cả WATCH lẫn ALERT) khi GTGD lũy kế của mã trong ngày, tính đến hết phút cảnh báo (mọi tick, gồm ATO/ATC), chưa đạt mức này. Áp dụng trước điều kiện bền vững.
5. Ngưỡng p95/p99 hiệu chỉnh trên toàn bộ |z| của các phiên hiệu chỉnh (không lọc theo GTGD), nay trên z chuẩn có sàn; nay là ngưỡng chính thức hiệu chỉnh trên 4 phiên 18, 19, 23 và 25/11 (25/11/2026, mục 2.1); đánh giá ngoài mẫu từ 26/11. `verify_alerts` kiểm tra bảng `alerts` đã ghi với cùng các điều kiện.

**Bảng nhạy của sàn abs của volume (18 và 23/11 gộp; ngưỡng p95/p99 hiệu chỉnh trên 18/11; điều kiện bền vững và thanh khoản như trên; hai cột cuối chỉ đếm cảnh báo volume; `docs/validation/volume_floor_sensitivity.csv`).**

| Bộ quy tắc | p95 | p99 | max \|z\| | bar \|z\| > 50 | ACV 14:59 | ALERT volume | mã có cảnh báo volume |
|---|---|---|---|---|---|---|---|
| chuẩn, không sàn (cũ) | 2,64 | 8,31 | 360,4 | 21 | 69,4 | 30 | 283 |
| chuẩn, rel 10% | 2,64 | 8,31 | 360,4 | 21 | 69,4 | 30 | 283 |
| chuẩn, rel 10% + abs 100 | 2,64 | 8,31 | 360,4 | 21 | 69,4 | 30 | 283 |
| chuẩn, rel 10% + abs 500 | 2,57 | 8,12 | 251,1 | 17 | 69,4 | 30 | 283 |
| **chuẩn, rel 10% + abs 1.000** | 2,46 | 7,56 | 251,1 | 14 | 69,4 | 32 | 276 |
| chuẩn, rel 10% + abs 2.000 | 2,24 | 6,74 | 251,1 | 10 | 69,4 | 44 | 268 |
| vững, rel 10% | 20,23 | 88,36 | 16.187,8 | 1.201 | 143,7 | 142 | 254 |
| vững, rel 10% + abs 100 | 26,98 | 111,74 | 16.187,8 | 2.012 | 143,7 | 150 | 280 |
| vững, rel 10% + abs 500 | 12,39 | 42,77 | 4.800,0 | 601 | 143,7 | 164 | 263 |
| vững, rel 10% + abs 1.000 | 9,12 | 29,29 | 2.400,0 | 303 | 143,7 | 161 | 252 |
| vững, rel 10% + abs 2.000 | 6,18 | 19,90 | 1.200,0 | 148 | 74,5 | 188 | 235 |

**So sánh 3 phương án trên 4 phiên (`docs/validation/zscore_methods_comparison.csv`, kèm `_top10_2026-11-23.csv` và `_ACV.csv`).** Cả ba dùng cùng điều kiện bền vững (2 phút) và thanh khoản (0,5 tỷ); ngưỡng hiệu chỉnh trên 18/11 theo z của chính phương án đó. (a) = chuẩn như cũ, không sàn mới (chỉ sàn spread 10% có từ trước); (b) = vững, sàn như đã cài hôm 23/11 (spread rel 10%, volume rel 10% + abs 1.000, OBI3 không sàn); (c) = chuẩn + sàn mới. "Cũ" = trạng thái trước Task 3 (z chuẩn, mọi lần vượt ngưỡng là cảnh báo, không điều kiện thanh khoản).

| Phiên | Số liệu | Cũ | (a) | (b) | (c) |
|---|---|---|---|---|---|
| 18/11 | cảnh báo / đợt / ALERT / mã | 6.549 / 3.717 / 1.311 / 445 | 5.236 / 2.957 / 200 / 284 | 5.408 / 2.168 / 593 / 272 | 5.311 / 2.994 / 216 / 285 |
| 19/11 | cảnh báo / đợt / ALERT / mã | 6.417 / 3.654 / 1.222 / 436 | 5.147 / 2.871 / 178 / 271 | 5.444 / 2.075 / 722 / 258 | 5.240 / 2.906 / 182 / 271 |
| 20/11 | cảnh báo / đợt / ALERT / mã | 3.810 / 2.223 / 732 / 416 | 2.813 / 1.603 / 109 / 233 | 2.799 / 1.164 / 323 / 223 | 2.839 / 1.602 / 124 / 233 |
| 23/11 | cảnh báo / đợt / ALERT / mã | 6.047 / 3.516 / 1.186 / 406 | 4.789 / 2.770 / 210 / 261 | 4.933 / 1.948 / 662 / 251 | 4.952 / 2.809 / 234 / 260 |

|z| lớn nhất và số bar có |z| > 50 trong phiên 23/11, theo chỉ số:

| Chỉ số | Cũ = (a) | (b) | (c) |
|---|---|---|---|
| obi3 | 71,2 / 1 | 137,2 / 38 | **18,6 / 0** |
| spread_bps | 49,8 / 0 | 187,7 / 31 | 49,8 / 0 |
| volume | 251,1 / 14 | 2.400 / 140 | 251,1 / 8 |

Ngưỡng p95 / p99 hiệu chỉnh trên 18/11: obi3 cũ và (a) 2,62 / 4,27, (b) 5,58 / 13,13, (c) 2,51 / 3,97; spread_bps cũ, (a), (c) 2,17 / 5,30, (b) 10,01 / 20,09; volume cũ và (a) 2,68 / 8,52, (b) 9,45 / 30,02, (c) 2,51 / 7,84.

ACV (23/11): OBI3 lúc 09:16, 09:17, 09:18, 09:19, 09:20 có z = 25,9, 5,7, 3,3, 1,7, 1,6 ở cũ và (a) (ALERT, ALERT, WATCH, rồi không cảnh báo); (b) 137,2, 134,4, 109,8, 65,9, 52,3 (cả 5 phút ALERT); (c) 12,9, 5,7, 3,3, 1,7, 1,6 (ALERT, ALERT, WATCH, rồi không cảnh báo). 14:59: volume z = 69,4 (cũ, (a), (c)) hoặc 143,7 ((b)); spread z = 39,6 ở cả bốn; cũ là ALERT, ba phương án còn lại là WATCH vì đó là phút cuối của buổi và phút 14:58 không vượt p99.

**Vì sao z vững nổ trên chuỗi thưa.** MAD là trung vị của |giá trị − trung vị| trong cửa sổ. Khi hơn một nửa số giá trị của cửa sổ bằng nhau hoặc gần bằng nhau (volume nhiều phút bằng 0 hoặc vài trăm cổ phiếu; spread đứng yên nhiều phút; OBI3 gần hằng lúc mở cửa) thì MAD bằng 0 hoặc rất nhỏ, và 1,4826 × MAD nhỏ hơn nhiều so với σ, vốn bị chính các đột biến trong cửa sổ kéo lên. Mẫu số nhỏ làm z của mọi thay đổi lớn, trong khi độ lệch chuẩn tự "nới" khi cửa sổ có đột biến. Số liệu 23/11: số bar có |z| > 50 tăng từ 1 lên 38 (obi3), 0 lên 31 (spread_bps), 14 lên 140 (volume); |z| lớn nhất của volume từ 251 lên 2.400. Sàn mẫu số chặn được phần nào (bảng nhạy: sàn abs 100 → 2.000 cho bar |z| > 50 từ 2.012 xuống 148 ở z vững) nhưng sàn càng cao càng phải đặt tùy ý. Số cảnh báo giảm ở (b) là do ngưỡng được hiệu chỉnh lại theo z lớn hơn, không phải do z nhỏ đi.

**Vì sao chọn (c).** (1) z chuẩn có sàn giữ thang z quen thuộc (ngưỡng p95/p99 cỡ 2,5 / 4 đến 8), nên p95/p99 của chỉ số khác nhau vẫn so sánh được. (2) Sàn mới chỉ cắt đúng chỗ z nổ vì σ nhỏ: |z| lớn nhất của OBI3 giảm từ 71,2 xuống 18,6 và số bar |z| > 50 của OBI3 và volume từ 1 xuống 0 và từ 14 xuống 8; các chỉ số khác không đổi (sàn spread_bps không cắt vì thấp hơn sàn tương đối). (3) Số cảnh báo, đợt và mã có cảnh báo của (c) gần (a) (23/11: 4.952 / 2.809 / 260 so với 4.789 / 2.770 / 261), nên sàn không làm mất cảnh báo có nghĩa. (4) Các trường hợp như ACV (OBI3 lúc mở cửa) đã ra z hợp lý, trong khi (b) cho ACV 5 phút ALERT liên tiếp với z từ 137 xuống 52. Ba phương án đều không làm nhỏ đi volume z cực đoan của chính các phiên đột biến thật (HUT 13:33: 251): đó là giá trị của z chuẩn, không phải lỗi.

**Phương pháp chính thức (chủ dự án, 24/11/2026): variant c với sàn bước giá** (z chuẩn; σ_eff của spread_bps = max(σ, 10% × |trung bình|, k × tick_bps) với k = 1; sàn OBI3 0,05829; sàn volume 10% + 1.000 cp; N = 8; ALERT cần 2 phút liên tiếp; không cảnh báo khi GTGD lũy kế dưới 0,5 tỷ). Đây là trạng thái của `metrics_1m` và `alerts` trong DB chính (ghi lần cuối 23/11 23:24-23:28, log `reports/spread_tickfloor_materialize_main_*`; bản sao lưu trước đó `metrics_alerts_before_spread_tickfloor_20261123.db`). Số liệu hiện tại, tính từ bảng `alerts` (đợt = cảnh báo cùng mã và cùng chỉ số cách nhau tối đa 5 phút), đặt cạnh báo cáo cuối ngày 23/11 chạy trên phương pháp cũ ("Cũ" = trạng thái trước Task 3, lấy từ `liquidity_lens_20261123_before_task2.db`); số thanh phút `metrics_1m` không đổi:

| Phiên | Cảnh báo cũ (ALERT / WATCH) | Cảnh báo nay (ALERT / WATCH) | Đợt cũ → nay | Mã có cảnh báo nay | Thanh phút |
|---|---|---|---|---|---|
| 18/11 | 6.549 (1.311 / 5.238) | 4.863 (278 / 4.585) | 3.717 → 2.650 | 286 | 68.502 |
| 19/11 | 6.417 (1.222 / 5.195) | 4.897 (305 / 4.592) | 3.654 → 2.584 | 274 | 67.717 |
| 20/11 | 3.810 (732 / 3.078) | 2.648 (179 / 2.469) | 2.223 → 1.414 | 235 | 47.417 |
| 23/11 | 6.047 (1.186 / 4.861) | **4.848 (360 / 4.488)** | 3.516 → **2.558** | 262 | 65.060 |

Ngưỡng hiện hành (chính thức từ 25/11/2026; tính lúc chạy từ |z| lưu trong `metrics_1m` của `config.CALIBRATION_DATES` = 18, 19, 23 và 25/11; 176.661 quan sát cho OBI3 và spread_bps, 151.834 cho volume): OBI3 2,5127 / 3,9878; spread_bps 1,4848 / 2,4823; volume 2,4567 / 7,6052 (WATCH = p95 / ALERT = p99). Bảng trên tính với ngưỡng tạm thời 18/11 (2,5105 / 3,9647; 1,4429 / 2,4558; 2,5060 / 7,8358). Số liệu với ngưỡng chính thức (điều kiện 2 phút và 0,5 tỷ; materialize lại ngày 25/11/2026, mỗi ngày kiểm "khớp"):

| Phiên | Cảnh báo (ALERT / WATCH) | Đợt | Mã có cảnh báo | Thanh phút | Mẫu |
|---|---|---|---|---|---|
| 18/11 | 4.820 (277 / 4.543) | 2.646 | 286 | 68.502 | trong mẫu |
| 19/11 | 4.834 (297 / 4.537) | 2.573 | 274 | 67.717 | trong mẫu |
| 20/11 | 2.612 (173 / 2.439) | 1.416 | 235 | 47.417 | ngoài mẫu (phiên một phần) |
| 23/11 | **4.760 (347 / 4.413)** | **2.547** | 262 | 65.060 | trong mẫu |
| 25/11 | 4.568 (278 / 4.290) | 2.390 | 271 | 64.000 | trong mẫu |

**Dòng lịch sử:** variant c với sàn spread p10 (trước khi đổi sang sàn bước giá, bảng trên) cho 23/11 là 4.952 cảnh báo / 2.809 đợt / 260 mã, ALERT 234. Số 4.848 / 2.558 ở trên (ngưỡng tạm thời 18/11) thay cho số đó; với ngưỡng chính thức 25/11/2026, 23/11 là 4.760 cảnh báo / 2.547 đợt / 262 mã, ALERT 347.

**Hạn chế.**
- Điều kiện ≥ 2 phút liên tiếp nghĩa là một đột biến chỉ xảy ra ở phút cuối của buổi (11:29, 14:59) hoặc chỉ kéo dài một phút luôn là WATCH, không bao giờ là ALERT: phút cuối chỉ có thể là ALERT khi phút liền trước nó cũng vượt p99. Cảnh báo ALERT cũng ít hơn nhiều so với trước (23/11: 360 so với 1.186 của báo cáo cũ; 234 với sàn spread p10), một phần vì điều kiện này và một phần vì điều kiện thanh khoản.
- Ngưỡng p95/p99 hiệu chỉnh và đánh giá trong mẫu (4 phiên 18, 19, 23 và 25/11): tỷ lệ cảnh báo trong mẫu theo cấu trúc, chưa phải kết quả kiểm định ngoài mẫu; kiểm định ngoài mẫu bắt đầu từ 26/11.
- Sàn σ của OBI3 lấy từ một phiên (18/11) và chưa được tính lại trên 4 phiên khi áp dụng hiệu chỉnh chính thức (25/11/2026; sàn spread_bps theo bước giá nên không phụ thuộc phiên nào).
- Ngày lễ không được biết: được coi là ngày giao dịch ở trạng thái kết nối.

## 3. Quy tắc nghiệp vụ

- Một phía sổ trống (trần/sàn) → spread, OBI = `None`, không phải 0.
- Sổ chéo (bid1 ≥ ask1), giá ngoài [sàn, trần], thứ tự mức sai, khối lượng ≤ 0 → gắn cờ, loại khỏi chỉ số.
- Chỉ dùng snapshot trong phiên khớp liên tục; loại ATO/ATC/nghỉ trưa khỏi cửa sổ z-score.
- Bỏ snapshot trùng hệt snapshot liền trước của cùng mã (`t` chỉ chính xác đến giây, không dùng làm khóa duy nhất; luôn lưu `received_at` mili-giây). Cài đặt ở `collector/pipeline.py::_quote`: so khớp `(bids, asks)` với khung trước của cùng mã, giữ trong bộ nhớ.
  - **Hệ quả:** quote là snapshot đầy đủ (mỗi khung mang đủ trạng thái các mức), nên khung trùng hệt khung trước **không mang thông tin mới về sổ lệnh** và bỏ nó không làm mất trạng thái sổ. Ngày 18/11: 853.426 khung quote, 656.562 snapshot lưu (thiếu 196.864 = 23,1%); mô phỏng quy tắc trùng trên `raw_message` cho 197.233 khung trùng, 0 `PARSE_ERROR`, không có khung không-trùng nào mà không được lưu; sổ rỗng và cờ chất lượng không bị loại mà chỉ gắn cờ (`EMPTY_BID` 4.444, `EMPTY_ASK` 3.474, `CROSSED` 0). `raw_message` lưu đủ mọi khung quote/trade/market_flag (số dòng trade khớp `trade_tick` 383.238) nên dựng lại được.
  - **Cái bị mất:** thời điểm các khung trùng đến (chỉ còn trong `raw_message`) và dấu "sổ vẫn không đổi trong phút này" (xem quy tắc thanh phút bên dưới).
  - **369 khung chênh:** mô phỏng ra 197.233 khung trùng nhưng chỉ 196.864 khung thực sự không được lưu (chênh 369). Nguyên nhân khả dĩ: chữ ký `_last_sig` nằm trong bộ nhớ và mất khi collector khởi động lại; ngày 18/11 có 3 `COLLECTOR_START` và 1 `DISCONNECT`, nên khung đầu sau mỗi lần vẫn được lưu dù trùng. Đề tài không phân tích từng khung.
- **Gộp snapshot thành thanh phút** (`analytics/bars.py::to_minute_bars`): mỗi (mã, phút) lấy **snapshot dùng được cuối cùng trong phiên khớp liên tục** (cờ hiệu lực `LO`, không dính `CROSSED`, `BID_ORDER`, `ASK_ORDER`, `OUT_OF_BAND`, `BAD_QTY`). **Không** lấy trung bình, **không** trọng số theo thời gian, **không** điền tiếp (forward fill). Hệ quả: (1) giá trị thanh là trạng thái sổ ở cuối phút, nhạy với biến động giây cuối; (2) vì snapshot trùng không được lưu, một phút mà sổ không đổi và không có snapshot mới thì **không có thanh** (không phải thanh bằng thanh trước), nên số thanh mỗi mã phản ánh tần suất đổi sổ chứ không phải số phút giao dịch; (3) `volume` của phút có thể bằng 0 (44% thanh ngày 18/11) vì khối lượng lấy từ `trade_tick`, độc lập với việc phút đó có snapshot.
- Giao dịch thỏa thuận (`put`) không trộn vào chỉ số sổ lệnh.
- Cảnh báo gọi là "bất thường thống kê". Không kết luận thao túng, không dự báo giá, không khuyến nghị mua/bán.

## 4. Schema SQLite (`data/liquidity_lens.db`, WAL, timestamp ISO-8601 +07:00)

| Bảng | Cột |
|---|---|
| `raw_message` | id, received_at, kind, payload |
| `market_ref` | trading_date, symbol, board, ceiling, floor, ref (PK trading_date+symbol) |
| `session_flag` | board, ts, flag |
| `trade_tick` | symbol, ts, price, qty, side, total_vol, received_at |
| `book_snapshot` | symbol, ts, received_at, bid_p1..3, bid_q1..3, ask_p1..3, ask_q1..3, n_bids, n_asks, session_flag, flags |
| `metrics_1m` | symbol, minute, spread_abs, spread_bps, spread_ticks, obi1, obi3, depth_bid3, depth_ask3, depth_val_bid3, depth_val_ask3, volume, z_obi3, z_spread_bps, z_volume, n_obs (PK symbol+minute) |
| `alerts` | id, symbol, minute, metric, value, z, severity, message |
| `collector_events` | id, ts, event, detail |
| `symbol_board` | symbol (PK), board; ánh xạ mã sang sàn do `scripts/load_symbol_board.py` nạp (không phải collector; bảng thêm sau bằng `CREATE TABLE IF NOT EXISTS`) |
| `daily_summary` | kind (`symbol`/`index`), code, trading_date (ISO), total_match, total_match_value, total_deal, total_deal_value, open, high, low, close, fetched_at (+07:00), raw (JSON nguyên bản ghi `securitiesSummary`); PK (kind, code, trading_date). Do `analytics/reconcile.py` tạo bằng `CREATE TABLE IF NOT EXISTS` khi lưu kết quả đối chiếu (bảng thêm, không sửa bảng cũ, ghi lại cùng khóa thì thay thế nên chạy lại không nhân đôi) |

## 5. Kiến trúc

Hai tiến trình: **collector** (WebSocket → raw → chuẩn hóa → SQLite, tự kết nối lại, chạy suốt phiên) và **dashboard Streamlit** (chỉ đọc SQLite). Không nhúng WebSocket vào Streamlit.

**Giao diện Streamlit (Việc 4b, theo bản dựng thử giao diện, chỉ lớp `app/`):** `.streamlit/config.toml` (primaryColor `#0E8F7E`: 4,0:1 trên nền trắng, 4,7:1 trên nền tối `#0E1117`, chữ trắng trên nền primary 4,0:1, tức đạt 3:1 cho thành phần UI nhưng dưới 4,5:1 cho chữ nhỏ; `font = "sans serif"`, `toolbarMode = "minimal"`, tắt gửi thống kê dùng), `app/static/style.css` nạp cục bộ qua `st.markdown` (không CDN, không web font, không gọi mạng; không ghi đè `font-family` để không làm vỡ icon Material; chữ số `tabular-nums`; thẻ KPI bo góc, đổ bóng nhẹ, fade in, nhấc thẻ khi rê chuột; bo góc `st.dialog`; khối `prefers-reduced-motion` tắt chuyển động). **Biến CSS của Streamlit bản 1.67 [đã đo bằng trình duyệt]:** `--primary-color`, `--secondary-background-color`, `--background-color`, `--text-color`, `--font` đều **không có**; stylesheet chỉ khai báo `--st-step-connector-bottom` (nội bộ) và canvas của `st.dataframe` dùng `--gdg-*`. Vì vậy thẻ dùng `color-mix(in srgb, currentColor ...)` và rgba trung tính để đọc được trên cả nền sáng và tối. `data-testid` không phải API ổn định nên `pyproject.toml` ghim `streamlit>=1.67,<1.68` và có ảnh chụp 5 trang trên DB mẫu để đối chiếu (`docs/ui-screenshots/`). Bộ lọc nhanh dùng `st.segmented_control` (sàn) và `st.pills` (preset); deep link `?ma=FPT` mở `st.dialog` chi tiết mã (chỉ nhận mã có trong dữ liệu); bảng xếp hạng là `st.dataframe` với cột tiến độ, cột đường, cột cột (vẽ bằng canvas nên không nháy từng ô); phát lại phiên bằng `st.fragment(run_every)` chỉ khi bật, thẻ KPI vẽ bằng HTML và chỉ thẻ đổi giá trị so với bước trước mới có class nháy; thẻ cảnh báo nháy khi bộ lọc đổi số đếm. Không làm: sắp xếp lại bố cục có animation, ngăn kéo trượt từ phải.

## 6. Phạm vi

- **Must:** collector có lưu trữ + reconnect + log; Spread/OBI/Depth; Rolling Z; cảnh báo có ngưỡng giải thích được; dashboard (trạng thái dữ liệu, ≥3 chỉ số, ≥2 biểu đồ, bộ lọc, phần phương pháp/giới hạn); pytest; README, `.env.example`, báo cáo.
- **Should:** đối chiếu tổng khối lượng với `securitiesSummary`; xếp hạng nhiều mã; trượt giá theo Q; báo cáo chất lượng dữ liệu; robust z (median/MAD).
- **Could:** cảnh báo ngoài dashboard; phân cụm; phái sinh.

## 7. Yêu cầu của đề cần chứng minh

NEO/SSI là lõi dữ liệu; có lớp logic tài chính; sản phẩm chạy được; có kiểm chứng; ≥1 luồng WebSocket có lưu trữ; ≥3 trường dữ liệu; **≥5 phiên (ưu tiên 10)**; múi giờ Asia/Ho_Chi_Minh; không lộ khóa; không gửi lệnh thật; báo cáo 8–12 trang; tên tệp nộp theo mẫu của đề `MSSV_HoTen_NEOAPI_FinTech.zip` (đã đổi thành `K244141644_LeTranKimThanh_SSI_FinTech.zip` ngày 22/11 vì nguồn dữ liệu là SSI, và thành `K244141644_LeTranKimThanh_SSIAPI_FinTech.zip` ngày 01/12).

## 8. Quy trình chạy collector

Mục này mô tả cách chạy cho một phiên giao dịch.

1. **Chuẩn bị một lần:** `python -m venv .venv`, kích hoạt, `pip install -e ".[dev,app]"`. Tạo tệp `.env` ở thư mục gốc dự án với hai dòng `SSI_API_KEY=...` và `SSI_API_SECRET=...` (tệp đã bị `.gitignore`; `.env.example` chỉ chứa tên biến, không có giá trị).
2. **Nạp khóa:** collector và `scripts/smoke_test.py` **tự đọc `.env`** ở thư mục gốc bằng `liquidity_lens.envfile` (thư viện chuẩn, không dùng python-dotenv). Trên PowerShell không cần `$env:...` hay nạp thủ công. Biến đã đặt sẵn trong shell có giá trị thì được giữ nguyên, `.env` không ghi đè; giá trị không bao giờ được in ra.
3. **Giờ bắt đầu khuyến nghị: 08:45.** Cờ phiên chỉ được gửi khi đổi trạng thái, nên cần kết nối trước giờ mở cửa để bắt cờ ATO (09:00) và `LO` (09:15); lần smoke test ngày 2026-11-17 bắt đầu 09:05 nên không thấy ATO.
4. **Chạy (PowerShell, từ thư mục gốc dự án):**
   ```
   .\.venv\Scripts\python.exe -m liquidity_lens.collector.main
   ```
   Watchlist mặc định là `config.DEFAULT_WATCHLIST` = **VIC, HPG, FPT** (HOSE). Đổi bằng `--symbols FILE`: tệp `.txt` mỗi dòng một mã (`#` là chú thích). Collector không xác định sàn của mã; để phân tích theo sàn hãy chạy `python scripts/load_symbol_board.py` rồi `python scripts/materialize.py` sau phiên. CSDL mặc định `data/liquidity_lens.db`, đổi bằng `--db`.
5. **Một phiên mỗi apiKey:** chỉ collector giữ token. Không chạy `scripts/smoke_test.py`, không xin token thủ công và không mở collector thứ hai khi collector đang chạy; dashboard chỉ đọc SQLite.
6. **Dừng:** Ctrl+C, collector ghi nốt dữ liệu và `SESSION_SUMMARY` rồi thoát gọn. Collector chưa tự dừng sau giờ đóng cửa: dừng thủ công sau khi phiên kết thúc (HOSE thường 14:45). Giữ máy không ngủ trong lúc chạy.
7. **Kiểm tra sau phiên:** đếm dòng `book_snapshot`, `trade_tick`; trong `collector_events` xem `SESSION_SUMMARY`, số `UNKNOWN_FRAME`, `PARSE_ERROR`, `SILENCE_WARNING` và các cặp `DISCONNECT`/`CONNECT`. Tính chỉ số cho CSDL thật bằng `python scripts/materialize.py [--date YYYY-MM-DD] [--db PATH] [--symbols A,B]` (mặc định hôm nay theo Asia/Ho_Chi_Minh); script in báo cáo chất lượng dữ liệu dạng bảng và có thể chạy lại nhiều lần. Với tệp ghi thô từ smoke test dùng `scripts/replay_capture.py`.

## 9. Việc còn lại

- **z của volume: ĐÃ làm (N = 8, mục 13).** Còn lại: z của log(1 + volume) là hướng phát triển, chưa làm.
- **Sàn theo tick cho spread**: bảng bước giá đã xác minh (mục 16); chưa dùng làm sàn σ.
- **Ngưỡng cuối** trên 4 phiên (18, 19, 23 và 25/11; 24/11 là ngày nghỉ lễ): **đã áp dụng 25/11/2026** (mục 2.1, mục 18); còn lại: đánh giá ngoài mẫu từ 26/11.
- **Watchdog im lặng và quy tắc cờ BREAK kẹt: đã làm.** Nhánh `collector-watchdog` đã hợp nhất vào `main` (21/11); `materialize` 20/11 đã chạy lại trên DB chính (mục 12).

## 10. Đối chiếu khối lượng với `securitiesSummary` (Task 15, mới có hàm và test, CHƯA gọi API thật)

`analytics/reconcile.py` đối chiếu tổng khối lượng khớp trong `trade_tick` (mọi tick của ngày, gồm khớp định kỳ) với `totalMatch` của REST `securitiesSummary`, theo mã và theo chỉ số. Chỉ dùng các tên trường có trong `docs/ssi/06` (`totalMatch`, `totalMatchValue`, `totalDeal`, `totalDealValue`, `tradingDate`, `open`/`high`/`low`/`close`, `symbol`; 25 trường được giữ nguyên trong cột `raw`). Từ phản hồi thật 16/11: `tradingDate` dạng `YYYY/MM/DD`, `totalMatch` là cổ phiếu, `totalMatchValue` là VND, giao dịch thỏa thuận ở trường `totalDeal*` riêng.

- **Hàm:** `reconcile_volume(ws_total, rest_total, tolerance)` (so hai tổng; hiệu = websocket trừ REST, tương đối theo REST), `fetch_summary` (một GET cho một mã hoặc chỉ số cho cả kỳ `from`/`to`, `pageSize` đủ cho mọi ngày của kỳ, tự sắp xếp theo ngày vì API không sắp xếp, không gọi trang thứ hai mà chỉ cờ `truncated`), `collect_summaries` (gọi tuần tự, **dừng khi `X-RateLimit-Remaining` <= 2**, khi thiếu header, hoặc khi HTTP khác 200/400; 400 được ghi lại rồi chạy tiếp; tối đa **3 chỉ số + 15 mã**, vượt thì lỗi trước khi gọi), `select_symbols` (15 mã khối lượng lớn nhất, mỗi sàn có đại diện), `save_summary` (ghi `daily_summary`), `reconcile_day`, `summarize_by_board`, `format_reconciliation` (độ lệch theo mã và theo sàn).
- **Khối lượng mở cửa HOSE:** vẫn nằm trong `trade_tick` nên nằm trong tổng đối chiếu; báo cáo có cột khớp mở cửa HOSE (`config.OPENING_MATCH_WINDOW`) để giải thích phần chênh với khối lượng theo phút (đã loại).
- **Chỉ số:** VNINDEX, HNXINDEX, UPCOMINDEX so với tổng theo sàn của các mã collector theo dõi (`stockType == Stock`). Câu hỏi đặt ra trước khi chạy: (1) API có chấp nhận `index` = HNXINDEX và UPCOMINDEX không (tài liệu chỉ nêu VNINDEX, VN30, VN100); nếu 400 thì kết quả ghi lỗi, không đoán mã khác; (2) `totalMatch` của chỉ số có gồm chứng quyền, ETF, quỹ không (collector không theo dõi) nên tổng chỉ số có thể lớn hơn tổng các mã đã thu; (3) `totalMatch` có gồm khớp ATO/ATC không (với mã: nhất quán với có, xem kết quả bên dưới).
- **An toàn:** module không đọc khóa và không mở kết nối: `http` và `authorization` do người gọi truyền vào (test dùng hàm giả với dữ liệu mẫu có nhãn `tests/fixtures/summary_samples.py`). Việc gọi thật chạy **sau 15:00 khi collector đã dừng** (mỗi apiKey một phiên: xin token lúc đang thu làm đứt collector). Giới hạn `X-RateLimit-Limit` = 20 và server không gửi chu kỳ hồi, nên 3 + 15 = 18 lần gọi/ngày, mỗi mã đúng một lần.
- **Script chạy thật (`scripts/reconcile_run.py`, logic ở `analytics/reconcile_run.py`; test bằng hàm HTTP giả; kết quả chạy thật ở các mục dưới):** `--db`, `--date`, `--dry-run`. Kế hoạch: 3 chỉ số (VNINDEX gọi đầu tiên, in tên trường nhận được, chỉ tên) + 15 mã (5 mã giá trị khớp `price × qty` cao nhất mỗi sàn, theo `trade_tick`, mã không có trong `symbol_board` bị loại), tối đa 18 lần gọi, mỗi mã đúng một lần. `--dry-run` chỉ in kế hoạch: không đọc khóa, không xin token, không gọi mạng, không tạo bảng, DB mở chỉ-đọc (kiểm tra bằng băm byte). Chạy thật: token chỉ bằng `SSI_API_KEY` và `SSI_API_SECRET` (biến môi trường hoặc `.env`), mọi dòng in ra qua `redact.mask`, chỉ gọi `auth/token` và `data/securitiesSummary`; HNXINDEX hoặc UPCOMINDEX trả 400 thì ghi rõ vào báo cáo, chạy tiếp, không thử mã khác; dừng khi `X-RateLimit-Remaining` <= 2; lưu vào `daily_summary`, chạy lại không nhân đôi dòng. Báo cáo gồm tổng khối lượng và giá trị theo mã và chỉ số so với `trade_tick`, chênh tuyệt đối và phần trăm, và mục giải thích: chỉ nêu khi chênh trùng **đúng** số học với khớp mở cửa HOSE, khớp ATC (tick từ 14:45:00 của HOSE và HNX, theo dấu giờ quan sát được), `totalDeal` hoặc tổng của chúng, kèm ghi chú đó chỉ là trùng số học; chênh nào không trùng thì ghi "Nguyên nhân chưa giải thích được".
- **Kết quả chạy thật 2026-11-18 (tối 18/11, collector đã dừng; log chạy `reconcile_2026-11-18.txt`):** 18 dòng trong `daily_summary` (3 chỉ số + 15 mã, 5 mã giá trị khớp cao nhất mỗi sàn). **15/15 mã trùng tuyệt đối** `totalMatch` (chênh 0 cổ phiếu và 0 đồng giá trị), gồm FPT, HPG, VIC, VCB, VIX (HOSE), PVS, SHS, CEO, MBS, IDC (HNX), MSR, PHP, VGI, ACV, VCP (UPCOM). Vì `trade_tick` chứa khớp mở cửa và ATC và không chứa giao dịch thỏa thuận, kết quả nhất quán với: `totalMatch` gồm khớp ATO/ATC và không gồm thỏa thuận (`totalDeal`); đó là suy luận từ 15 mã trùng, không phải khẳng định của tài liệu. Chỉ số (tổng các mã collector theo dõi so với `totalMatch` của chỉ số): VNINDEX chênh -651.668 cp (-0,12%; giá trị -0,17%), HNXINDEX -16.255 cp (-0,03%; giá trị +0,27%), UPCOMINDEX +923.677 cp (+5,70%; giá trị +12,52%): **chưa giải thích được** (UPCOM: tổng các mã thu được lớn hơn `totalMatch` của chỉ số, nên `totalMatch` của chỉ số không đơn giản là tổng cả sàn; tài liệu chưa nói rõ phạm vi). HNXINDEX và UPCOMINDEX **được API chấp nhận** (HTTP 200). Trường nhận được đúng 25 tên của tài liệu; `open/high/low/close` của chỉ số là số thập phân (ví dụ '1722.17'), của mã là đồng. Giới hạn `X-RateLimit-Limit` 20 và `Remaining` luôn về 18-19 sau mỗi lần gọi (cửa sổ hồi rất ngắn); kết nối tới `api.ssi.com.vn` chập chờn (SSL EOF, RemoteDisconnected ở 3 trong 22 yêu cầu), nên script có `--resume` để chỉ gọi phần còn thiếu.
- **Kết quả chạy thật 2026-11-19 (chiều 19/11, log chạy `reconcile_2026-11-19.txt`):** 18 dòng mới trong `daily_summary` (tổng 36 dòng cho hai ngày). **15/15 mã trùng tuyệt đối** `totalMatch` (FPT, VIC, VIX, VPB, HPG; SHS, HUT, PVS, CEO, MBS; MSR, ACV, PHP, VGI, HNG): không mất khối lượng khớp nào. Chỉ số: VNINDEX -535.173 cp (-0,12%; giá trị -0,17%), HNXINDEX -127.107 cp (-0,27%; giá trị +0,20%), UPCOMINDEX +750.702 cp (+4,70%; giá trị +15,21%), cùng chiều và cùng cỡ với ngày 18/11 (-0,12%, -0,03%, +5,70%): VNINDEX lệch -0,12% ở cả hai ngày, gợi ý một phần khối lượng của chỉ số nằm ngoài các mã collector theo dõi. Lưu ý: tài liệu SDK ghi dữ liệu ngày hôm nay có thể được cache phía server tới 1 giờ; lần chạy này sau đóng cửa gần một giờ và 15/15 mã vẫn khớp.
- **Báo cáo gián đoạn (`scripts/gap_report.py`, ngày 19/11):** chỉ có 2 sự kiện `COLLECTOR_START` (08:45:50 và 12:50:28), không có `DISCONNECT`, `CONNECT_FAILED`, `RECONNECT_WAIT`; collector tắt 11:46:11 và kết nối lại 12:50:34, tức trong nghỉ trưa. 0 giây mất kết nối trong giờ giao dịch (09:00-11:30 và 13:00-15:00). So số frame quote và trade mỗi phút với trung vị của cùng pha (mở cửa 09:00-09:15, sáng liên tục, chiều liên tục, ATC 14:30-14:45, sau 14:45 chỉ UPCOM; ngưỡng 25% chọn khi thiết kế) không có phút nào thiếu, nên 0 thanh `metrics_1m` thiếu do mất dữ liệu. Bài học: so với trung vị cả buổi thì ATO và ATC bị gắn cờ nhầm (ít lệnh khớp hơn khớp liên tục), nên mỗi pha có đường cơ sở riêng.
- **Cảnh báo (ghi chú vận hành 19/11):** bảng `alerts` ngày 18/11 trong DB chính được phát hiện ở trạng thái "lượt ghi đầu" của `materialize` (10.902 dòng = đúng số cảnh báo với ngưỡng cố định 2,0/3,0: WATCH 6.055 + ALERT 4.847), thay vì 6.916 sau khi thay bằng ngưỡng p95/p99; nguyên nhân chưa rõ (một lần chạy `materialize` bị ngắt trước bước thay ngưỡng là khả năng phù hợp nhất). Bảng 5 của `export_report_tables.py` đã có cột "bảng alerts khớp ngưỡng hiện hành" để bắt trường hợp này.
- **Sau Task 15:** bảng xếp hạng có cột slippage khi mua 100 triệu / 1 tỷ và xu hướng spread, khối lượng theo khung 30 phút của phiên đang chọn; đồ án không làm hồ sơ gộp nhiều phiên.

## 11. Bảng số liệu cho báo cáo (`scripts/export_report_tables.py`)

Một lệnh sinh 12 bảng CSV (UTF-8 có BOM, tiêu đề tiếng Việt) và `report_tables.md` từ CSDL, chỉ đọc (`mode=ro`, kiểm tra bằng băm byte), chạy lại được khi có thêm phiên: `python scripts/export_report_tables.py --db data/liquidity_lens.db [--dates ...] [--out reports/tables]`. Mặc định lấy mọi ngày có dữ liệu trừ phiên dượt 17/11 (`config.REHEARSAL_DATES`). Bảng: (1) tổng quan thu thập theo ngày, (2) cờ phiên theo sàn, (3) chất lượng dữ liệu, (4) khớp định kỳ ATO/ATC theo sàn, (5) cảnh báo theo ngày và chỉ số (ghi ngưỡng đang dùng, ngày hiệu chỉnh, trong mẫu hay ngoài mẫu, và bảng `alerts` có khớp ngưỡng hiện hành không), (6) độ nhạy sàn σ của spread, (7) bề rộng cửa sổ 30 thanh theo phút thực, (8) đối chiếu `securitiesSummary` (bỏ qua và ghi "chưa có" nếu chưa có `daily_summary`), (9) top 10 theo giá trị khớp và theo spread trung vị mỗi sàn, (10) độ nhạy z volume theo N, (11) phân phối slippage theo sàn, theo snapshot (bảng phụ), (12) phân phối slippage theo mã (số chính) (chỉ mã có >= `TOP_MIN_BARS` = 30 thanh). Mỗi bảng ghi nguồn và đơn vị; ô không tính được để trống kèm ghi chú. Khoảng gián đoạn chỉ đếm trong giờ giao dịch 09:00-11:30 và 13:00-15:00 (nghỉ trưa không tính). Chạy trên bản sao DB 18/11: 0 khoảng gián đoạn trong giờ giao dịch (collector tắt 11:41 và bật lại 12:27, tức trong nghỉ trưa).

## 12. Sự cố 2026-11-20: mất dữ liệu 13:00-14:18

**Bằng chứng (đo từ CSDL, chỉ đọc; log chạy `gaps_2026-11-20.md`, log chạy `reconcile_2026-11-20.txt`).**
- `raw_message` **không có frame quote hay trade nào từ 13:00 đến 14:17 (78 phút)**; frame trở lại lúc 14:18. Sự kiện `collector_events`: `CONNECT` 12:37:03, một `SILENCE_WARNING` lúc 13:00:29 ("no frame for 30s during trading hours; connection kept"), `DISCONNECT` 13:35:32, rồi 42 lần nối lại thất bại (`CONNECT_FAILED`, kèm 43 `RECONNECT_WAIT`; `URLError` "getaddrinfo failed", tức lỗi phân giải tên miền) cách nhau khoảng 65-70 giây, đến `CONNECT` 14:18:01. Khoảng đứt theo sự kiện là 13:35:32-14:18:01 (2.549 giây), **ngắn hơn khoảng mất dữ liệu thật** vì 35 phút đầu (13:00-13:35) kết nối trông còn sống mà không có frame nào.
- Đối chiếu `securitiesSummary` ngày 20/11 (15 mã): websocket thiếu 32.315.400 cổ phiếu trên tổng 121.087.900 (-26,69%) và 821.859.895.000 đồng trên 2.946.945.305.000 (-27,89%); từng mã từ -21,27% (HDB) đến -43,41% (CLI). Chênh này phù hợp với khối lượng khớp trong khoảng mất, nhưng chưa tách được phần do khớp định kỳ hay thỏa thuận. Chỉ số (VNINDEX -30,47%, HNXINDEX -36,64%, UPCOMINDEX -21,19% theo khối lượng) chỉ được ghi lại, không dùng làm bằng chứng mất dữ liệu.
- **Đo lại bằng `total_vol` (25/11/2026, `scripts/total_vol_gaps.py`, mục 18):** im lặng của cả thị trường trong giờ giao dịch từ 13:00:00 đến 14:18:04 (4.684 giây). Khoảng hụt `total_vol` của 15 mã đối chiếu là **đúng 32.315.400 cổ phiếu**, bằng đúng ước lượng cũ (-26,69% của REST), và 15/15 mã có phần dư 0; giá trị ước tính của khoảng hụt (khối lượng hụt nhân giá của tick lộ ra) là 821.312.275.000 đồng, so với 821.859.895.000 đồng của ước lượng cũ (-27,89%): lệch 0,07%. Toàn thị trường (mọi mã): 555 mã có khoảng hụt, tổng 183.285.100 cổ phiếu (HOSE 158.341.400, HNX 18.844.800, UPCOM 6.098.900), giá trị ước tính 3.695.195.352.000 đồng; 437 trong 555 khoảng hụt lộ ra ở tick đầu tiên sau 14:15 (tức sau khi nối lại 14:18). Khoảng hụt HOSE 158.341.400 so với chênh VNINDEX -159.028.519: phần dư -687.119, cùng cỡ phần dư của các ngày sạch.
- Sau 14:18 số mã có frame mỗi khoảng 5 phút ngang hoặc cao hơn 19/11: không thấy dấu hiệu chỉ nhận một phần số mã sau khi nối lại. Frame ATC có mặt.
- Dữ liệu mất không thể khôi phục: **không điền, không nội suy, không forward-fill**.

**Nguyên nhân khả dĩ.** Mạng hoặc DNS của máy chạy collector gián đoạn; phía collector kết nối không báo đóng nên không có ngoại lệ nào cho đến 13:35:32. Chưa có dữ liệu nào cho biết vì sao 35 phút đầu không có frame (máy chủ SSI ngừng đẩy, kết nối nửa chết, hay máy mất mạng); không suy đoán thêm.

**Điểm yếu: chỉ cảnh báo im lặng.** `SILENCE_WARNING` (sau `silence_warn_s` = 30 giây, trong giờ giao dịch theo `collector.main.is_trading_time`: 09:15-11:30 và 13:00-14:30 các ngày trong tuần) chỉ ghi một sự kiện "connection kept" rồi không làm gì: một kết nối im lặng nhưng chưa đóng không bao giờ được nối lại. **Khắc phục (nhánh `collector-watchdog`, đã hợp nhất vào `main` ngày 21/11/2026, merge `f673d94`):** thêm `config.SILENCE_RECONNECT_SECONDS` = 90; nếu trong khung giờ của watchdog (`config.WATCHDOG_WINDOWS`, các ngày trong tuần: 09:00-11:30 và 13:00-14:45, gồm ATO và ATC) quá ngưỡng đó không có frame dữ liệu nào (heartbeat không tính) thì ghi `SILENCE_RECONNECT`, đóng kết nối và đi qua đường nối lại có sẵn (`RECONNECT_WAIT`, nối lại, gửi lại toàn bộ SUBSCRIBE). Không đổi parse, store, dedupe, pipeline; không kích hoạt ngoài khung đó. Test bằng đồng hồ giả và kết nối giả (`tests/test_stream.py`). Giới hạn đã biết: im lặng trong giờ nghỉ trưa và sau 14:45 không được canh; `SILENCE_WARNING` vẫn theo `is_trading_time` như trên; khi mất mạng thật, watchdog chỉ giúp nối lại khi mạng có lại. Đã thấy `SILENCE_RECONNECT` khi chạy thật ngày 25/11 (mục 18).

**Cờ phiên bị kẹt ở BREAK.** Cờ `LO` lúc 13:00 của cả ba sàn không bao giờ được nhận (cờ chỉ gửi khi đổi trạng thái). Vì các sàn đã có cờ trong ngày nên lịch dự phòng không được dùng, cờ hiệu lực giữ `BREAK` đến ATC (14:29:57 HOSE/HNX) và đến 15:00 (UPCOM): 58.264 snapshot 14:18-14:30 bị loại khỏi `metrics_1m`. **Quy tắc (`sessions.stale_break_phase`, `materialize.effective_flag(..., flag_ts=)`):** nếu cờ hiệu lực là `BREAK`, lịch niêm yết của sàn (`config.CONTINUOUS_WINDOWS_BY_BOARD`) đã vào khớp liên tục quá 60 giây (`STALE_BREAK_GRACE_S`) và cờ `BREAK` cũ hơn mốc đầu cửa sổ đó, thì dùng cờ của lịch cho snapshot ấy. Đây là **phân loại lại snapshot thật**, không tạo thanh hay số liệu: không có snapshot thì không có thanh (`tests/test_stale_break.py`). Áp dụng ở `materialize_metrics` và `app/queries.py`; `data/report.py` (báo cáo chất lượng) vẫn đếm cờ nhận được, không đổi.
- *Thử trên bản sao DB (sau đó đã chạy trên DB chính: log chạy `materialize_2026-11-20_stale_break_main_db.txt`, 47.417 thanh phút và 4.084 cảnh báo; số cảnh báo hiện hành khác vì phương pháp và ngưỡng đã đổi sau đó, mục 2.3):* ngày 18 và 19/11 không đổi (băm nội dung `metrics_1m` và `alerts` trùng khớp; 68.502 thanh/6.916 cảnh báo và 67.717 thanh/6.764 cảnh báo). Ngày 20/11 từ 42.003 thanh/3.996 cảnh báo thành 47.417 thanh/4.084 cảnh báo: thêm 3.921 thanh trong 14:18-14:29 (694 mã; HOSE 2.490, HNX 671, UPCOM 760) với **0 cảnh báo và 0 z** (cửa sổ z cần 15 thanh mà chỉ có 12 phút), và thêm 1.493 thanh trong 14:30-15:00 (UPCOM) với 88 cảnh báo (lịch UPCOM là khớp liên tục đến 15:00 (lấy theo lịch, không thấy cờ UPCOM nào xác nhận)). Không cửa sổ z nào bắc qua khoảng mất, vì cửa sổ z tính riêng theo mã, ngày và buổi sáng/chiều, và buổi chiều không có thanh nào trước 14:18.

**20/11 là phiên một phần.** Có thanh buổi sáng đầy đủ nhưng buổi chiều chỉ từ 14:18. Không dùng 20/11 để so sánh giữa các ngày (khối lượng, số thanh, tỷ lệ cảnh báo theo giờ); bảng báo cáo có 20/11 phải ghi chú "phiên có gián đoạn 13:00-14:18 (sự kiện kết nối: 13:35-14:18)".

**Giới hạn tần suất của `securitiesSummary`.** Chạy đối chiếu 20/11 gặp HTTP 429 ("Too many requests") sau khoảng 5 lần gọi dù `X-RateLimit-Remaining` còn 19. Giới hạn "5 yêu cầu mỗi giây" là của NEO API theo đề thi; với SSI, tài liệu (`docs/ssi`) chỉ có `X-RateLimit-Limit` = 20. Một giới hạn theo giây ở phía SSI sẽ giải thích được lỗi 429 đã gặp. `scripts/reconcile_run.py` nay nghỉ tối thiểu `config.RECONCILE_MIN_INTERVAL_S` = 1,5 giây giữa hai lượt gọi (`--min-interval`) và thử lại khi gặp 429 sau 2, 4, 8 giây (`config.RECONCILE_429_WAITS_S`); hết lượt thử thì dừng như trước.

**Hiệu chỉnh ngưỡng chính thức (đã thực hiện 25/11/2026; kế hoạch cập nhật 24/11/2026 vì 24/11 nghỉ lễ).** Dùng các phiên **18, 19, 23 và 25/11** (đủ `THRESHOLD_FINAL_MIN_SESSIONS` = 4); **20/11 không dùng** vì là phiên một phần. `config.CALIBRATION_DATES` nay là bốn ngày đó; đánh giá ngoài mẫu từ 26/11. 25/11 vào hiệu chỉnh dù đối chiếu cấp mã 0/15 khớp (nới lỏng điều kiện, mục 2.1 và mục 18).

**Gói nộp và `data_sample/`.** `scripts/make_submission.py` tạo `K244141644_LeTranKimThanh_SSIAPI_FinTech.zip` ngoài thư mục dự án và quét khóa; `data_sample/` là DB trích từ dữ liệu thu thật 18-19/11/2026 (40 mã, `scripts/build_data_sample.py`). Giới hạn kích thước mặc định của mẫu là 200 MB (chọn khi thiết kế; đề thi không nêu giới hạn dung lượng nộp bài; bản hiện tại 114,9 MB giải nén, zip khoảng 18 MB). DB mẫu có thêm bảng `data_sample_info` (chỉ trong DB mẫu, schema dự án không đổi) để dashboard hiện dòng nhãn "Đang xem dữ liệu mẫu trích ..." và ghi "DB mẫu: không có luồng trực tiếp" thay cho trạng thái kết nối.

**Ghi chú gián đoạn trên dashboard.** `app/queries.data_gaps` (chỉ đọc, không gọi mạng) lấy từ `collector_events` các khoảng mất kết nối, `SILENCE_RECONNECT`, `SILENCE_WARNING` trong giờ giao dịch và các phút (trong khoảng giữa snapshot đầu và cuối của ngày) mà cả thị trường không có snapshot; `view_logic.gap_notice` ghi thành một dòng cảnh báo trên trang kèm câu "Dữ liệu trong khoảng này không có, không được điền bù.". Một `SILENCE_WARNING` đơn lẻ (kết nối được giữ) không bị coi là mất dữ liệu. Ghi chú ngày 20/11 được kiểm lại trên trình duyệt với DB đầy đủ (`docs/ui_requirements_check.md` mục 2); ảnh chụp của giao diện cũ đã được gỡ.

## 13. z của volume: chỉ tính khi cửa sổ đủ thanh có giao dịch (N = 8)

**Vấn đề.** Chuỗi volume thưa (44% thanh có volume = 0 ngày 18/11). Khi cửa sổ 30 thanh gần như toàn số 0, σ nhỏ vì chuỗi thưa chứ không vì μ lớn, nên sàn σ theo μ (mục 2.2) không giúp, và một lần khớp lẻ cho z rất lớn (18/11: max |z| 1.269,9, 22 thanh có |z| > 100; 19/11: max |z| 3.002,0, 21 thanh > 100).

**Quy tắc (đã cài, `finance.zscore.rolling_zscore(..., min_nonzero=)`, nối vào `materialize_metrics(volume_min_nonzero=config.VOLUME_MIN_NONZERO_BARS)`):** z của volume chỉ được tính khi trong cửa sổ 30 thanh trước có ít nhất **N = 8** thanh có volume > 0; nếu không, z để trống và không có cảnh báo volume. Công thức z không đổi, quy tắc chỉ chặn không cho tính; OBI3 và spread_bps không bị ảnh hưởng (băm `z_obi3`, `z_spread_bps` và cảnh báo của hai chỉ số đó trùng khớp trước và sau ở cả ba ngày). **N = 8** được chọn từ bảng độ nhạy bên dưới và theo ý nghĩa: mã có ít hơn 8 thanh giao dịch trong 30 thanh gần nhất thì chuỗi quá thưa để nói bất thường khối lượng. Mặc định của hàm z vẫn là 0 (không điều kiện); `config.CALIBRATION_DATES` không đổi.

**Bảng độ nhạy** (`scripts/volume_sensitivity.py`, log chạy `volume_z_sensitivity_2026-11-21.md`; ngưỡng p95/p99 hiệu chỉnh lại cho từng N trên 18/11, nên 18/11 là trong mẫu và 19/11 là ngoài mẫu; nay cũng là bảng 10 của `export_report_tables.py`):

| N | ngày | mẫu | WATCH | ALERT | thanh có z | cảnh báo | trong đó ALERT | đợt | max abs z | cảnh báo / thanh có z |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 (cũ) | 18/11 | trong mẫu | 2,811 | 10,010 | 46.234 | 2.312 | 463 | 1.775 | 1.269,9 | 5,00% |
| 0 (cũ) | 19/11 | ngoài mẫu | 2,811 | 10,010 | 45.702 | 2.288 | 457 | 1.728 | 3.002,0 | 5,01% |
| 3 | 18/11 | trong mẫu | 2,764 | 9,377 | 44.591 | 2.230 | 446 | 1.703 | 443,5 | 5,00% |
| 3 | 19/11 | ngoài mẫu | 2,764 | 9,377 | 44.447 | 2.213 | 450 | 1.654 | 1.074,7 | 4,98% |
| 5 | 18/11 | trong mẫu | 2,711 | 8,950 | 42.573 | 2.129 | 426 | 1.596 | 443,5 | 5,00% |
| 5 | 19/11 | ngoài mẫu | 2,711 | 8,950 | 42.852 | 2.131 | 446 | 1.578 | 1.074,7 | 4,97% |
| **8** | 18/11 | trong mẫu | 2,681 | 8,521 | 38.885 | 1.945 | 389 | 1.443 | 360,4 | 5,00% |
| **8** | 19/11 | ngoài mẫu | 2,681 | 8,521 | 39.599 | 1.941 | 389 | 1.424 | 250,3 | 4,90% |

Số thanh có |z| > 100 (18/11 và 19/11): N = 0: 22 và 21; N = 3: 10 và 9; N = 5: 5 và 8; N = 8: 2 và 4.

**Kết quả trên DB chính sau khi chạy `materialize` (volume):**

| ngày | thanh có z (trước → sau) | cảnh báo ALERT/WATCH (trước → sau) | đợt | max abs z |
| --- | --- | --- | --- | --- |
| 18/11 | 46.234 → 38.885 | 463/1.849 → 389/1.556 | 1.775 → 1.443 | 1.269,9 → 360,4 |
| 19/11 | 45.702 → 39.599 | 457/1.831 → 389/1.552 | 1.728 → 1.424 | 3.002,0 → 250,3 |
| 20/11 | 29.735 → 24.887 | 315/1.124 → 253/912 | 1.115 → 886 | 824,0 → 106,4 |

Tổng cảnh báo mỗi ngày: 6.916 → 6.549 (18/11), 6.764 → 6.417 (19/11), 4.084 → 3.810 (20/11); mọi dòng `metrics_1m` giữ nguyên (68.502, 67.717, 47.417 thanh). Chạy lại hai lần không nhân đôi dòng.

**Cái giá.** Mã có ít hơn 8 thanh giao dịch trong 30 thanh gần nhất (chuỗi quá thưa, thường là mã kém thanh khoản) không có z và không có cảnh báo volume; vì vậy volume không "báo bất thường" ở những mã này dù một lần khớp lớn có thể xảy ra. Đây là đánh đổi có chủ ý, không phải lỗi.

**Đuôi dày của khối lượng.** Khối lượng khớp có phân phối đuôi dày: |z| lớn không tự nó là lỗi, và ngay với N = 8 vẫn còn thanh |z| vài trăm. Quy tắc N chỉ loại các cửa sổ quá thưa, không nén đuôi. Dùng z của log(1 + volume) là hướng phát triển, chưa làm và chưa đo.

**Ngưỡng.** Hiệu chỉnh chính thức trên các ngày 18, 19, 23 và 25/11 (24/11 nghỉ lễ; mục 2.1), đánh giá ngoài mẫu từ 26/11, dùng quy tắc N = 8.

**Bảng báo cáo.** `export_report_tables.py` thêm bảng 10 (độ nhạy z volume) và ghi chú "phiên có gián đoạn ... không được điền bù; không dùng để so sánh giữa các ngày" vào các bảng của ngày có gián đoạn (mất kết nối trong giờ giao dịch hoặc phút cả thị trường không có snapshot), trừ bảng 2 (cờ phiên).

## 14. Slippage: mua hoặc bán một lượng tiền cố định qua sổ 3 mức (tùy chọn)

Chỉ số mô tả chi phí ước lượng khi đi qua sổ nhìn thấy, **không phải giá khớp thực tế và không phải dự báo**. Mã nguồn: `analytics/slippage.py`; nối vào `app/queries.py` (`slippage_at`, `slippage_ranking`), dashboard và bảng 11 của `export_report_tables.py`. Không có bảng SQLite mới, không đổi `schema.py` hay `store.py`.

**Đơn vị khối lượng của sổ giá (đã kiểm tra bằng dữ liệu, 19/11, 40 mã của `data_sample`).** `docs/ssi/05` ghi `bids`/`asks` là `[price, quantity]` nhưng **không nêu đơn vị của quantity** (chỉ nêu đơn vị đồng cho giá khớp). Đối chiếu với dữ liệu: (1) 100% khối lượng ở mức bid 1 và 100% khối lượng khớp của `trade_tick` là bội số của 100 trên cả ba sàn; (2) cùng thang với khối lượng khớp (trung vị bid 1: HOSE 142.300, HNX 73.700, UPCOM 5.100 so với trung vị khớp 400, 500, 200 cổ phiếu); (3) trong 38.826 lần khớp có mức giá trùng với một mức của snapshot ngay trước đó, 96,7% có khối lượng mức đó >= khối lượng khớp (trung vị tỉ lệ 94,9 lần). Nếu sổ tính theo lô 100 cổ phiếu thì (1) và (3) không thể xảy ra. **Kết luận: cổ phiếu**, giá là đồng (số nguyên). Tài liệu SSI không nêu đơn vị; mọi khối lượng khớp và khối lượng ở giá tốt nhất đều là bội số của lô 100, phù hợp với kết luận này. Nếu SSI công bố đơn vị khác, đổi một chỗ (`analytics/slippage.py`).

**Công thức** (lượng tiền `Q` là VND, `Q` = 100 triệu và 1 tỷ, `config.SLIPPAGE_NOTIONALS_VND`):
- Phía **mua** đi dần qua các mức giá **bán** từ tốt nhất (thấp nhất) lên, lấy ở mỗi mức `x = min(khối lượng mức, floor(tiền còn lại / giá mức))` cổ phiếu, tối đa 3 mức, cho đến khi hết tiền. Phía **bán** đối xứng qua các mức giá **mua** từ cao nhất xuống, `Q` là giá trị cần bán.
- `VWAP = Σ(giá × x) / Σ(x)` (giá bình quân của phần lấy được).
- `mid = (giá mua tốt nhất + giá bán tốt nhất) / 2`.
- `slippage_bps = (VWAP − mid) / mid × 10.000` khi mua; `(mid − VWAP) / mid × 10.000` khi bán, nên chi phí dương ở cả hai phía. Một mức đủ `Q` cho đúng nửa spread tính theo bps.
- Nếu tổng giá trị 3 mức (`Σ giá × khối lượng`) nhỏ hơn `Q` thì kết quả **rỗng** kèm lý do "không đủ độ sâu 3 mức"; không điền số. Lấy `floor` nên số tiền thực dùng có thể thấp hơn `Q` dưới một giá cổ phiếu; `Q` nhỏ hơn giá một cổ phiếu thì rỗng ("Q nhỏ hơn giá của một cổ phiếu").
- Bỏ qua (rỗng, kèm lý do) snapshot có cờ `EMPTY_BID`, `EMPTY_ASK`, `CROSSED`, snapshot thiếu một phía (không có mid) và sổ có giá mua tốt nhất cao hơn giá bán tốt nhất.

**Dashboard.** Chi tiết mã (cả trang và hộp thoại) có bảng slippage mua và bán cho cả hai mức `Q` tại thời điểm đang chọn (cùng snapshot với sổ 3 mức), kèm nhãn "Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo."; ô không có số liệu hiện "—" kèm lý do (ví dụ "không đủ độ sâu 3 mức") ở cột ghi chú Bảng xếp hạng có cột "Slippage mua 100 triệu (bps)" lấy ở snapshot cuối cùng trong giờ khớp liên tục theo lịch của sàn (`config.CONTINUOUS_WINDOWS_BY_BOARD`). Thời gian đo cho cả bảng xếp hạng (1.289 mã, 19/11, DB thật): khoảng 0,1 giây (0,09-0,10 giây; một lần đầu đọc đĩa lạnh 0,69 giây), dưới ngưỡng 0,5 giây nên cột được đưa vào. Trong 1.289 mã chỉ 416 mã có số liệu (đủ độ sâu 3 mức cho 100 triệu); trung vị 60,3 bps.

**Bảng 11 và 12 của báo cáo.** Bảng 11 (`11_slippage_theo_san`, bảng phụ) tính **theo snapshot**: theo ngày, sàn, phía và `Q`: số snapshot đã đánh giá (trong giờ khớp liên tục, cờ hiệu lực `LO` của chính sàn), số bị bỏ qua, trung vị, p90 và tỷ lệ "không đủ độ sâu 3 mức". Vì mã sôi động có nhiều snapshot hơn (mỗi snapshot là một lần thay đổi của sổ), trọng số nghiêng về mã sôi động: trung vị thấp hơn và tỷ lệ không đủ độ sâu trông nhẹ hơn thực tế theo mã (cuối phiên 19/11 chỉ 416 trên 1.289 mã đủ độ sâu cho 100 triệu). Bảng 12 (`12_slippage_theo_ma`) tính **theo mã, mỗi mã một trọng số**: với mỗi mã lấy trung vị slippage trên các snapshot đủ độ sâu của mã đó trong giờ khớp liên tục, rồi theo ngày, sàn, phía và `Q`: số mã đã đánh giá, số mã có số liệu, tỷ lệ mã "không đủ độ sâu 3 mức" (mã không có snapshot nào đủ độ sâu), trung vị và p90 của trung vị theo mã. **Lựa chọn: số theo mã (bảng 12) là số chính dùng trong báo cáo**, vì câu hỏi của người đọc là "một mã bất kỳ có mua được 100 triệu hay 1 tỷ với chi phí bao nhiêu", không phải "một snapshot bất kỳ"; bảng 11 giữ làm bảng phụ. Cả hai có ghi chú nêu khác biệt này và ghi chú "phiên có gián đoạn" như các bảng khác.

**Giới hạn.** Snapshot là một lần thay đổi của sổ nên mã sôi động có nhiều snapshot hơn; trung vị theo snapshot không phải theo thời gian. Slippage chỉ nhìn 3 mức: mã có sổ mỏng không đủ độ sâu cho 1 tỷ, và đó là thông tin, không phải lỗi. Slippage không tính phí, thuế, khớp một phần hay thay đổi sổ trong lúc đặt lệnh.

## 15. Giao diện dashboard: Dark Terminal (22-23/11/2026)

Dashboard dùng chủ đề tối (`.streamlit/config.toml`: nền `#0B0A12`, thẻ `#151324`, chữ `#F8FAFC`, nhãn `#94A3B8`, màu chính tím `#A855F7`), CSS cục bộ ở `app/static/style.css`, biểu đồ Plotly dùng `plotly_dark` nền trong suốt. Logic truy vấn và công thức không đổi; chỉ thêm tham số `window` (mặc định None = cả ngày) cho `liquidity_ranking` và `slippage_ranking`, và truy vấn mới `symbol_window_stats`, `day_bars`. Bố cục: thanh đầu một dòng (tên, câu mô tả, huy hiệu trạng thái kết nối và mốc cập nhật gần nhất); phần "Mục tiêu, Đối tượng" nằm trong expander "Phương pháp tính và giới hạn" ở cuối trang; bốn thẻ KPI có đường xu hướng (số mã, spread trung vị, khối lượng tích lũy, cảnh báo tích lũy); trang xếp hạng chia hai cột [2,3 : 1], cột phải là thẻ "Cảnh báo nổi bật mới nhất" (8 đợt mới nhất, theo phút đang phát lại khi bật phát lại) kèm nút sang trang Cảnh báo. Ba bộ lọc thêm: hướng OBI3 (trung vị OBI3 của mã trong khung giờ, ngưỡng ±0,3), slippage mua 100 triệu (< 10 hoặc < 25 bps; mã không đủ độ sâu 3 mức bị loại), khung giờ (phiên sáng 09:00-11:29, phiên chiều 13:00-14:59, cuối phiên 14:00-14:29); khung giờ tính lại thứ hạng, OBI3 và slippage trong khung đó (slippage lấy snapshot cuối cùng trong khung). Phát lại phiên và thẻ phát lại vẫn theo cả ngày, không theo bộ lọc OBI3/slippage. Lọc theo giá trị giao dịch hoặc rổ chỉ số (VN30, HNX30) chưa làm: `symbol_board` không có thông tin rổ chỉ số.

## 16. Bước giá, spread theo bước giá, độ sâu theo VND, cách xếp hạng (Task 2, 23/11/2026)

**Bảng bước giá của cổ phiếu (đã xác minh từ nguồn chính thức; cài ở `finance.metrics.tick_size(price, exchange, symbol)`).** Nguồn: (1) HDBS, "Hướng dẫn giao dịch chứng khoán cơ sở" (11/2025); (2) DNSE, "Cập nhật quy định giao dịch sau KRX". Cần đối chiếu lại khi quy chế đổi.

| Sàn | Loại | Giá | Bước giá |
|---|---|---|---|
| HOSE | cổ phiếu, chứng chỉ quỹ đóng | < 10.000 | 10 đ |
| HOSE | cổ phiếu, chứng chỉ quỹ đóng | 10.000 đến 49.950 | 50 đ |
| HOSE | cổ phiếu, chứng chỉ quỹ đóng | ≥ 50.000 | 100 đ |
| HOSE | ETF và chứng quyền | mọi mức giá | 10 đ |
| HNX, UPCOM | cổ phiếu, khớp lệnh | mọi mức giá | 100 đ |

`spread_ticks = ticks_between(bid1, ask1, sàn)`: số bước giá giữa bid1 và ask1 **đếm trên lưới giá**, tính theo từng thanh phút từ snapshot cuối của phút. Nếu hai giá nằm hai bên mốc đổi bước giá (10.000 hoặc 50.000 trên HOSE) thì cộng số bước của từng đoạn (ví dụ bid 49.550, ask 52.900: 450/50 + 2.900/100 = 9 + 29 = 38; bid 9.920, ask 10.600: 80/10 + 600/50 = 8 + 12 = 20); trong cùng một vùng thì bằng `(ask1 − bid1) / bước giá`. (Bản đầu của Task 2 chia cho bước giá tại mid, cho 72 thanh không nguyên vì quote vắt qua mốc đổi bước giá; đã thay.) Khi board hoặc giá không xác định thì `spread_ticks` để trống, không đoán (9.538 trên 248.696 thanh chưa có số vì thiếu một phía của sổ). Độ sâu theo VND: `depth_vnd3 = Σ(giá × KL)` của 3 mức mua cộng 3 mức bán (`finance.metrics.depth_vnd_3`; bảng lưu `depth_val_bid3 + depth_val_ask3`); cột bảng xếp hạng là trung vị theo mã.

**Phân loại chứng khoán và giới hạn.**
- Mọi mã hiện có đều đúng 3 ký tự (1.517 mã trong `symbol_board`; các mã có thanh, tick và snapshot cũng vậy). Quy tắc "cổ phiếu VN có đúng 3 ký tự" chỉ để phòng ngừa: mã khác 3 ký tự trên HOSE dùng bước 10 đ nếu vẫn được giữ lại.
- Mã 3 ký tự vẫn có thể là loại khác (ví dụ chứng chỉ quỹ); dữ liệu không có cột để phân biệt.
- ETF và chứng quyền trên HOSE có bước giá 10 đ ở mọi mức giá. Nếu lẫn vào, `spread_ticks` sẽ sai, và kiểm tra tính nguyên dưới đây sẽ phát hiện.

**Kiểm tra tính nguyên (`scripts/check_spread_ticks.py`, `analytics/tick_check.py`; chạy trên bản sao DB đã tính lại, `docs/validation/spread_ticks_quality.csv`).** Dung sai 1e-6. Hai phép kiểm tra: (a) trên giá trị đã lưu của 239.158 thanh có `spread_ticks` (4 phiên 18, 19, 20 và 23/11); (b) tính lại từ **bid1 và ask1 gốc trong `book_snapshot`** (snapshot cuối của phút có ask1 − bid1 bằng `spread_abs` của thanh, không suy ngược từ spread): cả 239.158 thanh đều tìm được snapshot, giá trị đã lưu trùng giá trị tính lại ở mọi thanh. Kết quả: tỷ lệ không nguyên 0% ở HNX (0/40.360), UPCOM (0/51.043) và HOSE (0/147.755), ở mọi phiên; tỷ lệ `spread_ticks` < 1 là 0%. Phân phối trên HOSE: 1 tick 59–64%, 2 tick 13–15%, 3 tick 5–7%, từ 4 tick trở lên 18–21%. Mọi cột khác của `metrics_1m` và toàn bộ `alerts` giống hệt trước khi tính lại (so từng dòng). Giới hạn: kiểm tra này chứng minh giá nằm trên lưới bước giá của bảng đã chọn, không chứng minh mã nào là cổ phiếu; ETF hay chứng quyền lẫn vào sẽ hiện dưới dạng bước giá sai (tỷ lệ không nguyên tăng).

**Xếp hạng trên dashboard.** Bảng và biểu đồ top 20 dùng cùng bộ lọc và cùng thứ tự. Mặc định xếp theo slippage mua 100 triệu tăng dần (mã không có số xếp cuối); các cách khác: spread bps, spread theo bước giá, GTGD. Bộ lọc "GTGD tối thiểu" mặc định 1 tỷ đồng (giá trị khớp cả ngày, gồm ATO/ATC). Lý do: các mã đứng đầu theo spread bps chỉ có spread bằng 1 bước giá, và bps nhỏ một cách cơ học khi giá nằm sát dưới mốc đổi bước giá; độ sâu tính bằng cổ phiếu không so sánh được giữa các mã khác giá. So sánh 23/11 (`docs/validation/top20_2026-11-23_cu_vs_moi.csv`): 9 trong 20 mã trùng nhau; cách cũ có 1 mã dưới 1 tỷ (VIP, 0,18 tỷ), cách mới còn 249 trong 1.291 mã sau bộ lọc. Cách xếp mới vẫn không phải thước đo thanh khoản duy nhất: slippage chỉ nhìn 3 mức tại một snapshot, mô tả chứ không dự báo.

**Xếp hạng theo slippage trung vị (Task 2, phần B, 23/11/2026).** Phần lớn các mã thanh khoản cao bị chặn ở spread đúng 1 bước giá (19 trong 20 mã đầu bảng 23/11), nên chi phí tính theo bps phụ thuộc vào mức giá của mã (bước giá 10, 50 hay 100 đồng chia cho giá) chứ không phải vào độ sâu. Vì vậy xếp hạng mặc định dùng slippage mua ở quy mô 1 tỷ đồng, thước đo phản ánh độ sâu của 3 mức giá. Cách tính: ở **mỗi thanh phút**, từ snapshot dùng cho thanh đó, tính slippage mua và bán cho 100 triệu và 1 tỷ qua 3 mức giá (`analytics/slippage.py`, không ngoại suy); lưu trong `metrics_1m` ở 4 cột `slip_buy_100m`, `slip_sell_100m`, `slip_buy_1b`, `slip_sell_1b` (bảng dẫn xuất, thêm cột bằng `ALTER TABLE` ở `materialize.ensure_metrics_columns`, tính lại được từ `book_snapshot`). Bảng xếp hạng lấy **trung vị theo mã trong khung giờ đang chọn, chỉ trên các phút có số** (đủ độ sâu 3 mức) và thêm "% phút đủ độ sâu" cho từng mức. Mã có dưới `SLIPPAGE_MIN_DEPTH_SHARE_PCT` = 50% số phút đủ độ sâu 1 tỷ xếp cuối và ghi "không đủ độ sâu" (vẫn hiện % phút): trung vị của vài phút may mắn đủ sâu sẽ làm sổ mỏng trông tốt, thiên lệch lạc quan. Trên 23/11 với GTGD ≥ 1 tỷ: 249 mã, trong đó 170 mã có dưới 50% số phút đủ độ sâu 1 tỷ. Các cách sắp xếp khác vẫn có: slippage mua 100tr (trung vị, cùng quy tắc 50% theo % phút đủ độ sâu 100tr), spread bps, spread bước giá, GTGD. Slippage là ước lượng từ sổ lệnh nhìn thấy, không phải giá khớp thực tế và không dự báo giá.

## 17. Trạng thái kết nối của dashboard (Task 4, 23/11/2026)

**Không cần bảng heartbeat và không cần sửa collector.** Trạng thái được suy ra ở tầng ứng dụng (`app/view_logic.py::connection_status`, `market_phase`; giờ giao dịch và ngưỡng ở `config.STATUS_SESSIONS`, `config.STATUS_STALE_SECONDS`) từ hai thứ đã có trong DB: thời điểm khung mới nhất trong `raw_message` (`queries.data_status`) và sự kiện collector mới nhất trong `collector_events`. Bốn trạng thái: **Đang nhận dữ liệu** (trong phiên, khung mới nhất cách đây ≤ 60 giây), **Mất kết nối / collector dừng** (trong phiên, quá 60 giây; chi tiết nêu sự kiện cuối: DISCONNECT, CONNECT_FAILED hoặc RECONNECT_WAIT thì "đang mất kết nối hoặc thử kết nối lại", còn lại thì "có thể đã dừng"), **Nghỉ trưa** (11:30 đến trước 13:00) và **Ngoài giờ giao dịch / phiên đã đóng** (trước 09:00, từ 15:00, cuối tuần). Phiên: 09:00–11:30 và 13:00–15:00, thứ Hai đến thứ Sáu.

**Bằng chứng đủ dữ liệu (đo trên 4 phiên đã thu).** `raw_message` chỉ chứa khung `quote`, `trade`, `market_flag` (tin heartbeat/PING không được lưu), nên khung mới nhất là dấu hiệu dữ liệu thật đang về. Ở 18/11, 19/11 và 23/11 không có phút nào trong 09:00–11:30 và 13:00–14:45 thiếu khung; phút ít khung nhất là 14:37 ngày 23/11 với 733 khung (giai đoạn đóng cửa), nên ngưỡng 60 giây không báo nhầm khi thị trường vắng (watchlist 1.500 mã). Ở 20/11 có đúng 78 phút trong giờ giao dịch không có khung (13:00–14:17), khớp sự cố ở mục 12; `collector_events` hôm đó có 42 CONNECT_FAILED và 43 RECONNECT_WAIT.

**Hạn chế.** Đây là trạng thái SUY RA từ dữ liệu, không kiểm tra tiến trình collector trực tiếp: một collector sống nhưng không nhận được khung nào (ví dụ SSI im lặng) cũng báo "mất kết nối". Với watchlist rất nhỏ (như 3 mã ngày 17/11) một phút vắng khung có thể báo nhầm. Ngày lễ không được biết (coi là ngày giao dịch). Ngay sau 09:00, nếu collector chưa kịp khởi động thì dashboard báo "Mất kết nối / collector dừng" cho đến khi có khung mới (không có thời gian ân hạn). Trạng thái mô tả luồng dữ liệu hiện tại, không phải ngày đang xem. Nếu sau này cần phân biệt "collector sống nhưng không có dữ liệu" với "collector dừng", cần bảng heartbeat (thay đổi collector và schema), chưa làm.

**Ngày nghỉ lễ (24/11/2026).** Ngày 24/11/2026 (Ngày Văn hóa Việt Nam, theo chủ dự án) thị trường không giao dịch: DB chỉ có sự kiện collector (COLLECTOR_START 2, CONNECT 14, RECONNECT_WAIT 12, SILENCE_WARNING 4, SILENCE_RECONNECT 12, SESSION_SUMMARY 2), không có khung dữ liệu, tick, snapshot hay thanh phút. Ngày này không có trong danh sách ngày của dashboard (danh sách lấy từ `metrics_1m`) và trước khi sửa, dải trạng thái báo nhầm "Mất kết nối / collector dừng" trong giờ giao dịch. Nay `config.MARKET_HOLIDAYS` liệt kê các ngày nghỉ và trạng thái là "Ngày nghỉ lễ, thị trường không giao dịch" (`view_logic.market_phase` trả "holiday"). Chưa có lịch nghỉ lễ chính thức trong repo: ngày lễ nào chưa có trong danh sách vẫn bị coi là ngày giao dịch.

## 18. Sự cố 2026-11-25: kết nối nhàn rỗi qua giờ nghỉ trưa, mất 13:00:00-13:01:42

**Bằng chứng (đo từ CSDL, chỉ đọc; log chạy `gaps_2026-11-25.md`, log chạy `materialize_2026-11-25.txt`, log chạy `reconcile_2026-11-25_*.txt`).**
- Hai lần chạy collector: 08:51:38 đến 11:36:49 và 12:39:25 đến 15:19:12 (`SESSION_SUMMARY`: `dropped` = 0 cả hai). Kết nối thứ hai mở lúc 12:39:33 và **không nhận frame nào (cả quote lẫn trade lẫn cờ phiên) trong suốt giờ nghỉ trưa**; frame đầu tiên của nó chỉ đến lúc 13:01:43 sau khi nối lại. `SILENCE_WARNING` lúc 13:00:29, **watchdog nối lại sau 90 giây** (`SILENCE_RECONNECT` 13:01:30, `RECONNECT_WAIT` 1,1 giây, `CONNECT` 13:01:42). Khoảng dữ liệu mất: **13:00:00 đến 13:01:42** (khoảng 1,7 phút trong 330 phút giao dịch). Phút 13:00 không có snapshot và không có trade nào; phút 13:01 có 426 snapshot và 220 trade (trung vị buổi chiều khoảng 2.100 snapshot mỗi phút). Không điền, không nội suy.
- **Cờ LO của 13:00 thiếu ở cả 4 sàn** (không có hàng `session_flag` nào sau 12:00; cờ chỉ được gửi khi đổi trạng thái). Cờ hiệu lực được **suy ra theo lịch ở tầng phân tích** (quy tắc BREAK cũ của mục 12, `sessions.stale_break_phase`), **không ghi vào bảng `session_flag`**. Kiểm: trong 13:00-14:30 có 215.499 snapshot với cờ lưu BREAK (HOSE 183.616, HNX 19.028, UPCOM 12.855); sau quy tắc là 100% LO, **0 snapshot bị gán BREAK**.
- **Khoảng hụt `total_vol` theo sàn (khối lượng lũy kế do sàn gửi nhảy giữa hai tick liên tiếp của một mã mà mã đó không có tick):** HOSE 5.505.100 cổ phiếu (200 mã), HNX 456.700 (49 mã), UPCOM 328.900 (70 mã); trong đó 5.477.000, 422.600 và 308.600 nằm ở tick đầu tiên của mã trong 13:00-13:15, tức sau khoảng đứt. Ngày 23/11 không có khoảng hụt nào. Cả 15 mã đối chiếu có chênh lệch đúng bằng khoảng hụt của mình (SSI 486.700 lúc 13:01:46, FPT 464.400 lúc 13:01:49). Với mã ít giao dịch (HUT, VCP, VGI), tick đầu sau khoảng đứt đến muộn (13:03, 13:14) nên chỉ biết khối lượng mất nằm giữa 13:00 và tick đó, tức thời điểm mất của chúng không chốt được. 58 tick ngoài 13:00-13:15 có khoảng hụt, tổng 82.500 cổ phiếu, đều thuộc mã ít giao dịch; trong 14:03-14:16 chỉ có 5 tick (1.000 cổ phiếu).
- **Đối chiếu `securitiesSummary` ngày 25/11: 0/15 mã khớp.** Lần gọi lúc 15:34 và 15:38 trả 0 bản ghi cho cả 15 mã (HTTP 200); lần gọi lúc 19:04-19:05 trả đủ. Chênh từ -0,10% (HUT) đến -4,99% (FPT; SSI -3,26%). Chỉ số: VNINDEX websocket 404.417.100 so với REST 410.637.498 (-6.220.398, -1,51%); HNXINDEX -452.576 (-0,99%); UPCOMINDEX +308.672 (+1,10%, websocket lớn hơn REST nên không thể do mất dữ liệu: khả năng khác tập mã của chỉ số). Khoảng hụt HOSE 5,5 triệu cộng khoảng 0,65 triệu (mức nền -0,12% đến -0,16% ở các ngày 18, 19, 23) xấp xỉ -6,22 triệu. Chênh lệch chỉ số chỉ ghi lại, không dùng làm bằng chứng mất dữ liệu.
- **Độ lệch đồng hồ máy thu.** `received_at` nhỏ hơn thời điểm sàn gán `ts` khoảng 2,8 giây với trade và 2,3 giây với snapshot (trung vị 13:10-14:00; 23/11 gần 0). Mọi con số về độ trễ dưới đây đã trừ mức nền này.
- **Tin đến muộn 14:03-14:07 (`SILENCE_WARNING` 14:04:42) và 14:11-14:15 (14:12:54).** Trade: 1.121 tick chậm quá 5 giây, 309 tick chậm quá 30 giây ở 14:03-14:07 (p95 30,6 giây, tối đa 44,6 giây); 567 tick chậm quá 5 giây, không tick nào quá 30 giây ở 14:11-14:15 (tối đa 28,4 giây). Snapshot tương tự (tối đa 45 giây). **Thanh phút gán theo `ts` của sàn, không theo `received_at`** (`bars._minute(book.ts)`; materialize đọc `WHERE ts LIKE` và sắp theo `ts`), nên tin đến muộn vẫn vào đúng phút của nó: **không làm lệch thanh phút**. Số thanh mỗi phút trong 14:03-14:07 là 284, 274, 258, 271, 282 (trung vị 13:10-14:30: 268) và số cảnh báo 26, 22, 26, 32, 34 (trung vị 26). Nếu một hệ thống trực tiếp gán theo `received_at` thì 18,2% trade và 14,5% snapshot của cụm 14:03-14:07 sẽ rơi sang phút kế tiếp; điểm này chỉ cần để ý khi có dữ liệu trực tiếp.

**Nguyên nhân khả dĩ.** Kết nối nhàn rỗi qua giờ nghỉ trưa không nhận được frame khi phiên chiều mở, giống 20/11 (mục 12: socket trông như còn mở nhưng không có frame). Đề tài không xác định được là do đâu (máy chủ SSI ngừng đẩy trên kết nối đã nhàn rỗi, hay kết nối nửa chết). Watchdog (90 giây) đã phát hiện và nối lại đúng như thiết kế; mất khoảng 1,7 phút dữ liệu.

**Quyết định.** 25/11 vào hiệu chỉnh ngưỡng chính thức như một nới lỏng điều kiện "đối chiếu khớp" (0/15 khớp, chênh được giải thích hoàn toàn bằng khoảng đứt này; mục 2.1). Kiểm tra độ nhạy: loại 13:00-13:05 đổi ngưỡng 0,000%, loại 13:00-13:35 đổi tối đa 0,58%.

**Công cụ đo khoảng hụt `total_vol` (`scripts/total_vol_gaps.py`, `analytics/total_vol_gaps.py`; chỉ đọc, DB mở `mode=ro`, không ghi vào DB).** Mỗi tick của `trade_tick` mang `total_vol`: khối lượng khớp **lũy kế do sàn gửi** của mã trong ngày. Tài liệu SSI (`docs/ssi/05-websocket-sub-unsub-market-data.md`, trường `totalVol` của bản tin trade) chỉ ghi "Tổng khối lượng khớp trong ngày": **không nói rõ** đó là con số lũy kế tại thời điểm của tick, cũng không nói có gồm khớp định kỳ ATO/ATC hay không. Điều đã quan sát: `total_vol` của tick cuối ngày bằng đúng `totalMatch` của `securitiesSummary` ở 18, 19, 23 và 25/11 cho mọi mã đã đối chiếu, nên nó gồm cả khớp định kỳ; và ở mọi ngày không có gián đoạn, `total_vol` mỗi tick bằng `total_vol` tick trước cộng `qty` (không có khoảng hụt nào). Khoảng hụt = `total_vol` của tick sau trừ `total_vol` của tick trước (của cùng mã) trừ `qty` của tick sau; tick đầu của mã trong ngày so với 0. Khoảng hụt chỉ đặt được vào khoảng giữa tick trước và tick lộ ra nó; mã ít giao dịch lộ muộn. `total_vol` lùi so với tick trước (không gặp ở ngày nào) được báo riêng là bất thường; tick không có `total_vol` bị bỏ qua, không đoán. Giá trị ước tính = khối lượng hụt nhân giá của tick lộ ra. Kiểm thêm: ở 18, 19 và 23/11, `total_vol` lớn nhất trong ngày bằng đúng tổng khối lượng các tick trên cả 2.568 cặp mã-ngày, và ở 15 mã đối chiếu mỗi ngày tổng này trùng `totalMatch`, kể cả khối lượng ATO và ATC.

Kết quả (log chạy `total_vol_gaps_2026-11-25.md`, `docs/validation/total_vol_gaps_by_board.csv`, `docs/validation/total_vol_gaps_reconcile.csv`):

| Ngày | Im lặng cả thị trường trong giờ giao dịch | Khoảng hụt (cổ phiếu; mã) | HOSE / HNX / UPCOM (cổ phiếu) | 15 mã đối chiếu: phần dư 0 |
|---|---|---|---|---|
| 18/11 | không | 0 | 0 / 0 / 0 | 15/15 |
| 19/11 | không | 0 | 0 / 0 / 0 | 15/15 |
| 20/11 | 13:00:00-14:18:04 | 183.285.100; 555 mã | 158.341.400 / 18.844.800 / 6.098.900 | 15/15 (khoảng hụt 32.315.400) |
| 23/11 | không | 0 | 0 / 0 / 0 | 15/15 |
| 25/11 | 13:00:00-13:01:45 | 6.290.700; 319 mã | 5.505.100 / 456.700 / 328.900 | 15/15 (khoảng hụt 1.588.600) |

Phần dư của chỉ số VNINDEX (chênh websocket - REST cộng khoảng hụt HOSE) là -0,69 đến -0,72 triệu cổ phiếu ở 20/11 và 25/11 và -0,54 đến -0,69 triệu ở các ngày không có khoảng hụt: một mức nền ổn định, cùng cỡ, là chênh của tập chứng khoán mà chỉ số tính so với tập mã collector theo dõi (cách đọc khả dĩ). Cách đọc này giải thích vì sao chênh VNINDEX 25/11 (-6,22 triệu) lớn hơn nền (-0,65 triệu) đúng bằng khoảng hụt HOSE (5,51 triệu).
