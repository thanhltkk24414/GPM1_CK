# Bảng số liệu cho báo cáo Liquidity Lens

- Cơ sở dữ liệu: `liquidity_lens_copy.db` (mở chỉ đọc). Giờ trong bảng theo Asia/Ho_Chi_Minh.
- Ngày đưa vào bảng: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.
- Ngày loại mặc định (phiên dượt, collector khởi động muộn): 2026-11-17.
- Mọi số lấy từ cơ sở dữ liệu, không điền tay; ô không tính được để trống kèm ghi chú.
- OBI và z-score là chỉ báo mô tả, không dự báo giá. Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.

## 1. Tổng quan thu thập theo ngày

Nguồn: Bảng DB: raw_message, book_snapshot, metrics_1m, collector_events, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: frame, snapshot, thanh phút và số mã là số đếm; gián đoạn tính bằng giây, giờ Asia/Ho_Chi_Minh

| Ngày | Frame quote | Frame trade | Frame market_flag | Snapshot sổ lệnh | Số mã có snapshot HOSE | Số mã có snapshot HNX | Số mã có snapshot UPCOM | Số mã có snapshot ngoài symbol_board | Thanh phút (metrics_1m) | Frame quote không thành snapshot (trùng khung trước) | Gián đoạn kết nối trong giờ giao dịch (số khoảng) | Gián đoạn kết nối trong giờ giao dịch (giây) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | 853.426 | 383.238 | 35 | 656.562 | 407 | 280 | 612 | 0 | 68.502 | 196.864 | 0 | 0 |
| 2026-11-19 | 810.485 | 342.172 | 35 | 615.499 | 407 | 277 | 608 | 0 | 67.717 | 194.986 | 0 | 0 |
| 2026-11-20 | 595.491 | 249.813 | 27 | 447.620 | 407 | 283 | 700 | 0 | 47.417 | 147.871 | 1 | 2.549 |
| 2026-11-23 | 737.403 | 302.864 | 35 | 548.139 | 407 | 276 | 608 | 0 | 65.060 | 189.264 | 0 | 0 |
| 2026-11-25 | 664.391 | 285.523 | 27 | 499.603 | 407 | 276 | 608 | 0 | 64.000 | 164.788 | 0 | 0 |
| 2026-11-26 | 965.206 | 470.234 | 35 | 746.895 | 407 | 275 | 603 | 0 | 71.011 | 218.311 | 0 | 0 |

- Frame quote không thành snapshot = frame quote nhận được trừ snapshot lưu; quote là snapshot đầy đủ nên khung trùng khung trước không mang thông tin mới và bị bỏ (docs/design.md mục 3). Collector khởi động lại có thể làm lệch một ít khung (chưa chứng minh).
- Gián đoạn = khoảng không có kết nối WebSocket dựng lại từ collector_events; chỉ phần nằm trong giờ giao dịch (09:00-11:30 và 13:00-15:00, không tính nghỉ trưa) được đếm. Khoảng đang mở tính đến 15:00.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 2. Cờ phiên quan sát theo sàn

Nguồn: Bảng DB: session_flag. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: giờ:phút:giây, Asia/Ho_Chi_Minh

| Ngày | Sàn | Thứ tự đổi cờ | Cờ | Giờ đổi cờ (giờ VN) |
| --- | --- | --- | --- | --- |
| 2026-11-18 | HOSE | 1 | ATO | 09:00:02 |
| 2026-11-18 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-18 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-18 | HOSE | 4 | LO | 13:00:00 |
| 2026-11-18 | HOSE | 5 | ATC | 14:30:00 |
| 2026-11-18 | HOSE | 6 | C | 14:45:03 |
| 2026-11-18 | HNX | 1 | LO | 09:00:00 |
| 2026-11-18 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-18 | HNX | 3 | LO | 13:00:00 |
| 2026-11-18 | HNX | 4 | ATC | 14:30:00 |
| 2026-11-18 | HNX | 5 | C | 14:45:00 |
| 2026-11-18 | UPCOM | 1 | LO | 09:00:05 |
| 2026-11-18 | UPCOM | 2 | BREAK | 11:30:01 |
| 2026-11-18 | UPCOM | 3 | LO | 13:00:01 |
| 2026-11-18 | UPCOM | 4 | C | 15:00:06 |
| 2026-11-19 | HOSE | 1 | ATO | 09:00:01 |
| 2026-11-19 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-19 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-19 | HOSE | 4 | LO | 13:00:00 |
| 2026-11-19 | HOSE | 5 | ATC | 14:30:00 |
| 2026-11-19 | HOSE | 6 | C | 14:45:01 |
| 2026-11-19 | HNX | 1 | LO | 09:00:00 |
| 2026-11-19 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-19 | HNX | 3 | LO | 13:00:00 |
| 2026-11-19 | HNX | 4 | ATC | 14:30:00 |
| 2026-11-19 | HNX | 5 | C | 14:45:00 |
| 2026-11-19 | UPCOM | 1 | LO | 09:00:03 |
| 2026-11-19 | UPCOM | 2 | BREAK | 11:30:00 |
| 2026-11-19 | UPCOM | 3 | LO | 13:00:00 |
| 2026-11-19 | UPCOM | 4 | C | 15:00:07 |
| 2026-11-20 | HOSE | 1 | ATO | 09:00:01 |
| 2026-11-20 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-20 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-20 | HOSE | 4 | ATC | 14:30:00 |
| 2026-11-20 | HOSE | 5 | C | 14:45:01 |
| 2026-11-20 | HNX | 1 | LO | 09:00:00 |
| 2026-11-20 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-20 | HNX | 3 | ATC | 14:30:00 |
| 2026-11-20 | HNX | 4 | C | 14:45:00 |
| 2026-11-20 | UPCOM | 1 | LO | 09:00:04 |
| 2026-11-20 | UPCOM | 2 | BREAK | 11:30:00 |
| 2026-11-20 | UPCOM | 3 | C | 15:00:06 |
| 2026-11-23 | HOSE | 1 | ATO | 09:00:00 |
| 2026-11-23 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-23 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-23 | HOSE | 4 | LO | 13:00:00 |
| 2026-11-23 | HOSE | 5 | ATC | 14:30:00 |
| 2026-11-23 | HOSE | 6 | C | 14:45:00 |
| 2026-11-23 | HNX | 1 | LO | 09:00:04 |
| 2026-11-23 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-23 | HNX | 3 | LO | 13:00:00 |
| 2026-11-23 | HNX | 4 | ATC | 14:30:00 |
| 2026-11-23 | HNX | 5 | C | 14:45:02 |
| 2026-11-23 | UPCOM | 1 | LO | 09:00:04 |
| 2026-11-23 | UPCOM | 2 | BREAK | 11:30:00 |
| 2026-11-23 | UPCOM | 3 | LO | 13:00:00 |
| 2026-11-23 | UPCOM | 4 | C | 15:00:05 |
| 2026-11-25 | HOSE | 1 | ATO | 09:00:02 |
| 2026-11-25 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-25 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-25 | HOSE | 4 | ATC | 14:30:01 |
| 2026-11-25 | HOSE | 5 | C | 14:45:04 |
| 2026-11-25 | HNX | 1 | LO | 09:00:05 |
| 2026-11-25 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-25 | HNX | 3 | ATC | 14:30:00 |
| 2026-11-25 | HNX | 4 | C | 14:45:02 |
| 2026-11-25 | UPCOM | 1 | LO | 09:00:00 |
| 2026-11-25 | UPCOM | 2 | BREAK | 11:30:00 |
| 2026-11-25 | UPCOM | 3 | C | 15:00:00 |
| 2026-11-26 | HOSE | 1 | ATO | 09:00:02 |
| 2026-11-26 | HOSE | 2 | LO | 09:15:00 |
| 2026-11-26 | HOSE | 3 | BREAK | 11:30:00 |
| 2026-11-26 | HOSE | 4 | LO | 13:00:00 |
| 2026-11-26 | HOSE | 5 | ATC | 14:30:00 |
| 2026-11-26 | HOSE | 6 | C | 14:45:03 |
| 2026-11-26 | HNX | 1 | LO | 09:00:02 |
| 2026-11-26 | HNX | 2 | BREAK | 11:30:00 |
| 2026-11-26 | HNX | 3 | LO | 13:00:00 |
| 2026-11-26 | HNX | 4 | ATC | 14:30:00 |
| 2026-11-26 | HNX | 5 | C | 14:45:00 |
| 2026-11-26 | UPCOM | 1 | LO | 09:00:07 |
| 2026-11-26 | UPCOM | 2 | BREAK | 11:30:00 |
| 2026-11-26 | UPCOM | 3 | LO | 13:00:00 |
| 2026-11-26 | UPCOM | 4 | C | 15:00:06 |

- Giờ là thời điểm t của thông điệp cờ (giờ Việt Nam). Cờ chỉ được gửi khi đổi trạng thái; cờ lặp lại liên tiếp được tính một lần.
- Tên cờ quan sát: ATO, LO (khớp liên tục), BREAK (nghỉ trưa), ATC, C (đóng cửa); HNX không có ATO, UPCOM không có ATC (quan sát 17-18/11). Cờ DER không nằm trong phạm vi.

## 3. Chất lượng dữ liệu

Nguồn: Bảng DB: book_snapshot (cột flags), market_ref, symbol_board, raw_message. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: số snapshot; tỉ lệ trong [0, 1] (markdown hiển thị phần trăm); số mã

| Ngày | Snapshot | EMPTY_BID | EMPTY_ASK | CROSSED | BID_ORDER | ASK_ORDER | OUT_OF_BAND | OFF_TICK | BAD_QTY | Tỉ lệ snapshot không có market_ref | Frame quote trùng bị bỏ | Số mã không có snapshot HOSE | Số mã không có snapshot HNX | Số mã không có snapshot UPCOM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | 656.562 | 4.444 | 3.474 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 196.864 | 3 | 19 | 196 |
| 2026-11-19 | 615.499 | 7.108 | 2.888 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 194.986 | 3 | 22 | 200 |
| 2026-11-20 | 447.620 | 5.903 | 2.658 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 147.871 | 3 | 16 | 108 |
| 2026-11-23 | 548.139 | 4.657 | 3.392 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 189.264 | 3 | 23 | 200 |
| 2026-11-25 | 499.603 | 6.061 | 3.913 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 164.788 | 3 | 23 | 200 |
| 2026-11-26 | 746.895 | 9.457 | 3.237 | 0 | 0 | 0 | 0 | 0 | 0 | 100,00% | 218.311 | 3 | 24 | 205 |

- Cờ chất lượng là cột flags của book_snapshot (EMPTY_BID, EMPTY_ASK: một phía sổ trống; CROSSED: bid1 >= ask1). Snapshot có CROSSED, BID_ORDER, ASK_ORDER, OUT_OF_BAND hoặc BAD_QTY bị loại khỏi thanh phút.
- market_ref không được điền (server không gửi trần/sàn/tham chiếu qua WebSocket), nên tỉ lệ snapshot không có market_ref gần 100% và kiểm tra OUT_OF_BAND không chạy (docs/design.md mục 1).
- Số mã không có snapshot = số mã trong symbol_board của sàn đó trừ số mã có ít nhất một snapshot trong ngày.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 4. Khớp định kỳ ATO/ATC theo sàn

Nguồn: Bảng DB: trade_tick, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: tick, cổ phiếu, VND (price × qty); tỉ lệ trong [0, 1]

| Ngày | Sàn | Phiên | Số tick | Khối lượng (cp) | Giá trị (VND) | Tỉ lệ so với khối lượng cả ngày của sàn | Tỉ lệ so với giá trị cả ngày của sàn | Có trong volume thanh phút? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | HOSE | ATO | 3.852 | 4.755.800 | 98.562.818.000 | 0,90% | 0,88% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-18 | HOSE | ATC | 18.889 | 60.004.600 | 1.327.408.259.000 | 11,33% | 11,92% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-18 | HNX | ATC | 1.688 | 4.063.500 | 58.460.840.000 | 8,50% | 9,90% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-19 | HOSE | ATO | 3.979 | 4.779.600 | 105.331.858.000 | 1,07% | 1,13% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-19 | HOSE | ATC | 12.567 | 41.241.100 | 873.621.790.000 | 9,25% | 9,38% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-19 | HNX | ATC | 1.246 | 2.840.400 | 38.647.330.000 | 6,01% | 6,60% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-20 | HOSE | ATO | 6.577 | 9.388.700 | 182.015.084.000 | 2,59% | 2,51% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-20 | HOSE | ATC | 17.172 | 59.787.200 | 1.139.470.016.000 | 16,47% | 15,69% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-20 | HNX | ATC | 1.562 | 4.084.200 | 52.567.820.000 | 12,50% | 11,83% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-23 | HOSE | ATO | 4.712 | 5.394.000 | 109.924.104.000 | 1,29% | 1,27% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-23 | HOSE | ATC | 12.144 | 39.209.500 | 739.550.991.000 | 9,38% | 8,57% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-23 | HNX | ATC | 1.051 | 2.831.200 | 34.077.200.000 | 7,96% | 7,93% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-25 | HOSE | ATO | 5.364 | 6.773.500 | 151.700.053.000 | 1,67% | 1,83% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-25 | HOSE | ATC | 21.113 | 64.355.200 | 1.215.881.539.000 | 15,91% | 14,64% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-25 | HNX | ATC | 2.260 | 5.438.100 | 68.132.150.000 | 12,04% | 11,55% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-26 | HOSE | ATO | 7.379 | 9.867.700 | 186.745.460.000 | 1,43% | 1,39% | không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE) |
| 2026-11-26 | HOSE | ATC | 27.499 | 74.294.200 | 1.572.360.794.000 | 10,76% | 11,69% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |
| 2026-11-26 | HNX | ATC | 2.659 | 6.067.700 | 80.210.910.000 | 9,49% | 9,64% | không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào) |

- ATO của HOSE: tick đóng dấu trong cửa sổ 09:15:00-09:15:01 (config.OPENING_MATCH_WINDOW). ATC: tick đóng dấu từ 14:45:00 của HOSE và HNX [Giả định, theo quan sát 17-18/11; rc.ATC_PRINT_FROM].
- Tỉ lệ = khớp định kỳ chia tổng khối lượng (hoặc giá trị) cả ngày của cùng sàn, tính trên các mã trong symbol_board và trade_tick, gồm cả khớp định kỳ.
- UPCOM không có ATO và ATC, HNX không có ATO (quan sát 17-18/11): các dòng đó không được tạo ra.
- Khối lượng ATO và ATC vẫn nằm trong trade_tick (và trong totalMatch của securitiesSummary, xem bảng 8) nhưng không nằm trong volume thanh.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 5. Cảnh báo theo ngày và theo chỉ số

Nguồn: Bảng DB: alerts, metrics_1m (z-score đã lưu). Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: số cảnh báo, số đợt, số thanh; z không có đơn vị; tỉ lệ trong [0, 1]

| Ngày | Chỉ số | Số cảnh báo WATCH | Số cảnh báo ALERT | Số đợt (gộp <= 5 phút) | Số thanh có z | Ngưỡng WATCH (p95 của \|z\|) | Ngưỡng ALERT (p99 của \|z\|) | Ngày hiệu chỉnh ngưỡng | Trong mẫu / ngoài mẫu | Ngưỡng | Bảng alerts khớp ngưỡng hiện hành | Tổng số thanh phút | Số thanh có ít nhất một cảnh báo | Tỉ lệ thanh có ít nhất một cảnh báo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | obi3 | 1.690 | 129 | 870 | 46.034 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-18 | spread_bps | 1.069 | 126 | 478 | 46.034 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-18 | volume | 1.784 | 22 | 1.298 | 38.885 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-18 | tất cả | 4.543 | 277 | 2.646 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có | 68.502 | 4.369 | 6,38% |
| 2026-11-19 | obi3 | 1.659 | 117 | 837 | 45.057 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-19 | spread_bps | 1.122 | 157 | 473 | 45.057 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-19 | volume | 1.756 | 23 | 1.263 | 39.599 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-19 | tất cả | 4.537 | 297 | 2.573 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có | 67.717 | 4.350 | 6,42% |
| 2026-11-20 | obi3 | 818 | 74 | 431 | 29.472 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-20 | spread_bps | 631 | 81 | 258 | 29.472 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-20 | volume | 990 | 18 | 727 | 24.887 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-20 | tất cả | 2.439 | 173 | 1.416 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có | 47.417 | 2.363 | 4,98% |
| 2026-11-23 | obi3 | 1.558 | 157 | 831 | 43.249 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-23 | spread_bps | 1.261 | 174 | 516 | 43.249 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-23 | volume | 1.594 | 16 | 1.200 | 37.336 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-23 | tất cả | 4.413 | 347 | 2.547 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có | 65.060 | 4.310 | 6,62% |
| 2026-11-25 | obi3 | 1.525 | 110 | 773 | 42.321 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-25 | spread_bps | 1.173 | 152 | 479 | 42.321 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-25 | volume | 1.592 | 16 | 1.138 | 36.014 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có |  |  |  |
| 2026-11-25 | tất cả | 4.290 | 278 | 2.390 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | trong mẫu | chính thức | có | 64.000 | 4.098 | 6,40% |
| 2026-11-26 | obi3 | 1.708 | 101 | 870 | 48.437 | 2,5127 | 3,9878 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-26 | spread_bps | 1.832 | 238 | 754 | 48.437 | 1,4848 | 2,4823 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-26 | volume | 1.974 | 14 | 1.359 | 43.136 | 2,4567 | 7,6052 | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có |  |  |  |
| 2026-11-26 | tất cả | 5.514 | 353 | 2.983 |  |  |  | 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 | ngoài mẫu | chính thức | có | 71.011 | 5.312 | 7,48% |

- Ngưỡng hiện hành: WATCH = p95, ALERT = p99 của |z| từng chỉ số, hiệu chỉnh trên 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25 (ngưỡng chính thức: cần 4 phiên).
- 'trong mẫu': ngày nằm trong các ngày hiệu chỉnh, nên tỉ lệ vượt ngưỡng xấp xỉ 5% (WATCH trở lên) và 1% (ALERT) theo cấu trúc, chưa phải kiểm định; 'ngoài mẫu': ngày không dùng để hiệu chỉnh, mới cho biết ngưỡng có ổn định không.
- Cảnh báo là bất thường thống kê của chỉ báo mô tả (OBI3, spread_bps, volume) so với 30 thanh gần nhất của chính mã đó; không dự báo giá, không kết luận về hành vi nhà đầu tư. Đợt = cảnh báo cùng mã và chỉ số cách nhau tối đa 5 phút.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 6. Độ nhạy sàn σ của spread_bps (không sàn, 5%, 10%)

Nguồn: Bảng DB: metrics_1m (spread_bps, z_*). Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: z không có đơn vị; sàn là tỉ lệ so với |μ| (markdown hiển thị phần trăm)

| Ngày | Sàn σ (phần trăm của \|μ\|) | Đang áp dụng | Ngưỡng WATCH | Ngưỡng ALERT | Số z-score (ngày hiệu chỉnh) | Cảnh báo spread (WATCH + ALERT) | Trong đó ALERT | Số đợt | Thanh gắn cờ (mọi chỉ số) | max \|z\| | Trong mẫu / ngoài mẫu |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 2.172 | 443 | 1.148 | 5.585 | 3.132,0016 | trong mẫu |
| 2026-11-18 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 2.289 | 495 | 1.145 | 5.896 | 157,1709 | trong mẫu |
| 2026-11-18 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 2.284 | 492 | 1.132 | 5.890 | 78,5855 | trong mẫu |
| 2026-11-19 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 2.096 | 405 | 1.083 | 5.499 | 14.290,883 | trong mẫu |
| 2026-11-19 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 2.172 | 409 | 1.099 | 5.796 | 352,5164 | trong mẫu |
| 2026-11-19 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 2.182 | 412 | 1.099 | 5.806 | 176,2582 | trong mẫu |
| 2026-11-20 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 1.168 | 219 | 634 | 3.169 | 5.134,7135 | ngoài mẫu |
| 2026-11-20 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 1.339 | 245 | 673 | 3.415 | 81,1781 | ngoài mẫu |
| 2026-11-20 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 1.335 | 243 | 671 | 3.411 | 40,5891 | ngoài mẫu |
| 2026-11-23 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 1.926 | 383 | 994 | 5.123 | 9.827,8155 | trong mẫu |
| 2026-11-23 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 2.147 | 410 | 1.050 | 5.503 | 99,68 | trong mẫu |
| 2026-11-23 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 2.141 | 410 | 1.043 | 5.496 | 49,84 | trong mẫu |
| 2026-11-25 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 1.970 | 410 | 1.041 | 5.031 | 4.232,4926 | trong mẫu |
| 2026-11-25 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 2.226 | 453 | 1.115 | 5.401 | 142,6842 | trong mẫu |
| 2026-11-25 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 2.227 | 453 | 1.114 | 5.400 | 71,3421 | trong mẫu |
| 2026-11-26 | 0,00% |  | 2,6971 | 5,2947 | 163.261 | 2.397 | 501 | 1.270 | 6.040 | 3.513,8118 | ngoài mẫu |
| 2026-11-26 | 5,00% |  | 2,1909 | 5,2943 | 176.661 | 2.633 | 507 | 1.340 | 6.441 | 60,1368 | ngoài mẫu |
| 2026-11-26 | 10,00% | * | 2,1824 | 5,2942 | 176.661 | 2.630 | 515 | 1.338 | 6.433 | 35,9982 | ngoài mẫu |

- Cùng nội dung với bảng 'Độ nhạy sàn σ của spread_bps' của scripts/materialize.py; z tính lại từ spread_bps đã lưu (cửa sổ 30 thanh, tối thiểu 15), ngưỡng hiệu chỉnh lại theo từng mức sàn trên 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25.
- Sàn σ: σ_eff = max(σ, sàn × |μ|). Dòng có dấu * là mức đang áp dụng (config.SPREAD_SIGMA_FLOOR_REL). Số cảnh báo luôn xấp xỉ 5% và 1% số z theo cách hiệu chỉnh trong mẫu; điều thay đổi thật là bar nào bị gắn cờ và thang của z.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-18 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           2172          443      1148                       5585    3132.0
  5%              2.19    5.29      176661           2289          495      1145                       5896     157.2
  10% *           2.18    5.29      176661           2284          492      1132                       5890      78.6
```

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-19 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           2096          405      1083                       5499   14290.9
  5%              2.19    5.29      176661           2172          409      1099                       5796     352.5
  10% *           2.18    5.29      176661           2182          412      1099                       5806     176.3
```

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-20 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           1168          219       634                       3169    5134.7
  5%              2.19    5.29      176661           1339          245       673                       3415      81.2
  10% *           2.18    5.29      176661           1335          243       671                       3411      40.6
```

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-23 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           1926          383       994                       5123    9827.8
  5%              2.19    5.29      176661           2147          410      1050                       5503      99.7
  10% *           2.18    5.29      176661           2141          410      1043                       5496      49.8
```

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-25 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           1970          410      1041                       5031    4232.5
  5%              2.19    5.29      176661           2226          453      1115                       5401     142.7
  10% *           2.18    5.29      176661           2227          453      1114                       5400      71.3
```

```
Độ nhạy sàn σ của spread_bps, đánh giá trên 2026-11-26 (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; đang áp dụng: 10%; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)
  floor          WATCH   ALERT  n z-scores  spread alerts  ALERT-level  episodes  bars flagged (any metric)   max |z|
  no floor        2.70    5.29      163261           2397          501      1270                       6040    3513.8
  5%              2.19    5.29      176661           2633          507      1340                       6441      60.1
  10% *           2.18    5.29      176661           2630          515      1338                       6433      36.0
```

## 7. Bề rộng cửa sổ 30 thanh theo số phút thực

Nguồn: Bảng DB: metrics_1m (spread_bps). Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: phút

| Ngày | Số cửa sổ | Trung vị (phút) | p90 (phút) | p99 (phút) |
| --- | --- | --- | --- | --- |
| 2026-11-18 | 46.034 | 31 | 67 | 118 |
| 2026-11-19 | 45.057 | 31 | 66 | 118 |
| 2026-11-20 | 29.472 | 31 | 72 | 128 |
| 2026-11-23 | 43.249 | 31 | 67 | 119 |
| 2026-11-25 | 42.321 | 32 | 67 | 118 |
| 2026-11-26 | 48.437 | 31 | 67 | 119 |

- Cửa sổ z-score là 30 thanh (không phải 30 phút): phút không có thanh (sổ không đổi) bị bỏ qua. Bề rộng = số phút từ thanh cũ nhất trong cửa sổ đến thanh hiện tại, tính cho mỗi thanh spread có đủ lịch sử, theo nhóm (mã, buổi sáng hoặc chiều).
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 8. Đối chiếu tổng khối lượng với securitiesSummary

Nguồn: Bảng DB: daily_summary, trade_tick, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: cổ phiếu, VND; chênh = trade_tick trừ totalMatch

| Ngày | Loại | Mã / chỉ số | Sàn | Tổng trade_tick (cp) | totalMatch (cp) | Chênh (cp) | Chênh tương đối | Giá trị trade_tick (VND) | totalMatchValue (VND) | Chênh giá trị tương đối | Giải thích | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | index | HNXINDEX | HNX | 47.830.400 | 47.846.655 | -16.255 | -0,03% | 590.250.010.000 | 588.686.385.300 | 0,27% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-18 | index | UPCOMINDEX | UPCOM | 17.115.200 | 16.191.523 | 923.677 | 5,70% | 396.528.260.000 | 352.391.608.600 | 12,52% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-18 | index | VNINDEX | HOSE | 529.830.900 | 530.482.568 | -651.668 | -0,12% | 11.137.101.964.000 | 11.156.590.211.590 | -0,17% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-18 | symbol | ACV | UPCOM | 482.100 | 482.100 | 0 | 0,00% | 18.280.620.000 | 18.280.620.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | CEO | HNX | 5.725.200 | 5.725.200 | 0 | 0,00% | 68.872.510.000 | 68.872.510.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | FPT | HOSE | 16.204.800 | 16.204.800 | 0 | 0,00% | 764.594.000.000 | 764.594.000.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | HPG | HOSE | 21.967.200 | 21.967.200 | 0 | 0,00% | 454.061.075.000 | 454.061.075.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | IDC | HNX | 914.600 | 914.600 | 0 | 0,00% | 30.970.400.000 | 30.970.400.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | MBS | HNX | 3.754.000 | 3.754.000 | 0 | 0,00% | 58.610.030.000 | 58.610.030.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | MSR | UPCOM | 2.596.000 | 2.596.000 | 0 | 0,00% | 134.496.460.000 | 134.496.460.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | PHP | UPCOM | 533.900 | 533.900 | 0 | 0,00% | 23.860.640.000 | 23.860.640.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | PVS | HNX | 4.019.900 | 4.019.900 | 0 | 0,00% | 108.890.900.000 | 108.890.900.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | SHS | HNX | 7.991.500 | 7.991.500 | 0 | 0,00% | 104.283.260.000 | 104.283.260.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | VCB | HOSE | 8.194.000 | 8.194.000 | 0 | 0,00% | 419.116.720.000 | 419.116.720.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | VCP | UPCOM | 407.800 | 407.800 | 0 | 0,00% | 15.940.290.000 | 15.940.290.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | VGI | UPCOM | 293.000 | 293.000 | 0 | 0,00% | 20.383.700.000 | 20.383.700.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | VIC | HOSE | 1.799.100 | 1.799.100 | 0 | 0,00% | 443.048.170.000 | 443.048.170.000 | 0,00% | khớp |  |
| 2026-11-18 | symbol | VIX | HOSE | 29.169.100 | 29.169.100 | 0 | 0,00% | 370.484.750.000 | 370.484.750.000 | 0,00% | khớp |  |
| 2026-11-19 | index | HNXINDEX | HNX | 47.233.500 | 47.360.607 | -127.107 | -0,27% | 585.159.930.000 | 584.002.928.200 | 0,20% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-19 | index | UPCOMINDEX | UPCOM | 16.728.200 | 15.977.498 | 750.702 | 4,70% | 260.625.060.000 | 226.222.396.600 | 15,21% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-19 | index | VNINDEX | HOSE | 445.788.000 | 446.323.173 | -535.173 | -0,12% | 9.311.850.444.000 | 9.327.875.795.490 | -0,17% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-19 | symbol | ACV | UPCOM | 436.400 | 436.400 | 0 | 0,00% | 16.460.310.000 | 16.460.310.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | CEO | HNX | 5.234.600 | 5.234.600 | 0 | 0,00% | 61.954.100.000 | 61.954.100.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | FPT | HOSE | 18.437.700 | 18.437.700 | 0 | 0,00% | 852.509.975.000 | 852.509.975.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | HNG | UPCOM | 2.429.300 | 2.429.300 | 0 | 0,00% | 13.770.900.000 | 13.770.900.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | HPG | HOSE | 15.354.200 | 15.354.200 | 0 | 0,00% | 313.837.170.000 | 313.837.170.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | HUT | HNX | 8.110.400 | 8.110.400 | 0 | 0,00% | 99.621.650.000 | 99.621.650.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | MBS | HNX | 2.543.700 | 2.543.700 | 0 | 0,00% | 39.558.620.000 | 39.558.620.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | MSR | UPCOM | 844.400 | 844.400 | 0 | 0,00% | 43.340.350.000 | 43.340.350.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | PHP | UPCOM | 351.500 | 351.500 | 0 | 0,00% | 15.716.630.000 | 15.716.630.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | PVS | HNX | 2.403.900 | 2.403.900 | 0 | 0,00% | 64.200.960.000 | 64.200.960.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | SHS | HNX | 7.903.600 | 7.903.600 | 0 | 0,00% | 103.895.880.000 | 103.895.880.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | VGI | UPCOM | 223.100 | 223.100 | 0 | 0,00% | 15.203.690.000 | 15.203.690.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | VIC | HOSE | 1.778.600 | 1.778.600 | 0 | 0,00% | 428.411.800.000 | 428.411.800.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | VIX | HOSE | 30.610.400 | 30.610.400 | 0 | 0,00% | 391.182.250.000 | 391.182.250.000 | 0,00% | khớp |  |
| 2026-11-19 | symbol | VPB | HOSE | 16.907.300 | 16.907.300 | 0 | 0,00% | 350.454.200.000 | 350.454.200.000 | 0,00% | khớp |  |
| 2026-11-20 | index | HNXINDEX | HNX | 32.667.700 | 51.562.644 | -18.894.944 | -36,64% | 444.382.640.000 | 650.588.885.000 | -31,70% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-20 | index | UPCOMINDEX | UPCOM | 20.027.100 | 25.411.081 | -5.383.981 | -21,19% | 210.891.860.000 | 257.807.708.300 | -18,20% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-20 | index | VNINDEX | HOSE | 362.970.300 | 521.998.819 | -159.028.519 | -30,47% | 7.264.130.165.000 | 10.681.119.636.030 | -31,99% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-20 | symbol | ACV | UPCOM | 547.100 | 845.900 | -298.800 | -35,32% | 20.117.900.000 | 30.999.910.000 | -35,10% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | CEO | HNX | 8.604.200 | 11.887.400 | -3.283.200 | -27,62% | 99.113.410.000 | 136.666.750.000 | -27,48% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | CLI | UPCOM | 293.800 | 519.200 | -225.400 | -43,41% | 8.457.150.000 | 15.006.040.000 | -43,64% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | FPT | HOSE | 10.509.900 | 15.670.800 | -5.160.900 | -32,93% | 475.725.870.000 | 707.159.915.000 | -32,73% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | HDB | HOSE | 15.785.000 | 20.050.300 | -4.265.300 | -21,27% | 342.149.505.000 | 434.497.225.000 | -21,25% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | HUT | HNX | 3.959.800 | 5.609.800 | -1.650.000 | -29,41% | 48.400.350.000 | 68.530.410.000 | -29,37% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | MBS | HNX | 2.492.500 | 3.483.100 | -990.600 | -28,44% | 38.262.350.000 | 53.414.450.000 | -28,37% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | MSR | UPCOM | 841.900 | 1.189.100 | -347.200 | -29,20% | 41.763.600.000 | 58.891.910.000 | -29,08% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | OIL | UPCOM | 1.108.500 | 1.518.400 | -409.900 | -27,00% | 13.175.610.000 | 18.054.960.000 | -27,02% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | PHP | UPCOM | 228.800 | 400.000 | -171.200 | -42,80% | 10.337.940.000 | 18.094.330.000 | -42,87% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | PVS | HNX | 2.189.100 | 2.850.700 | -661.600 | -23,21% | 58.894.280.000 | 76.684.420.000 | -23,20% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | SHS | HNX | 5.400.600 | 7.815.100 | -2.414.500 | -30,90% | 70.888.600.000 | 102.488.460.000 | -30,83% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | SSI | HOSE | 19.805.400 | 25.745.000 | -5.939.600 | -23,07% | 387.592.045.000 | 502.464.795.000 | -22,86% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | VHM | HOSE | 4.154.100 | 6.228.300 | -2.074.200 | -33,30% | 247.581.840.000 | 371.012.320.000 | -33,27% | Nguyên nhân chưa giải thích được |  |
| 2026-11-20 | symbol | VPB | HOSE | 12.851.800 | 17.274.800 | -4.423.000 | -25,60% | 262.624.960.000 | 352.979.410.000 | -25,60% | Nguyên nhân chưa giải thích được |  |
| 2026-11-23 | index | HNXINDEX | HNX | 35.570.400 | 35.696.543 | -126.143 | -0,35% | 429.852.100.000 | 429.642.800.700 | 0,05% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-23 | index | UPCOMINDEX | UPCOM | 12.696.000 | 11.342.861 | 1.353.139 | 11,93% | 265.086.010.000 | 206.641.223.100 | 28,28% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-23 | index | VNINDEX | HOSE | 418.159.700 | 418.845.688 | -685.988 | -0,16% | 8.633.324.601.000 | 8.651.174.619.860 | -0,21% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-23 | symbol | ABB | UPCOM | 780.300 | 780.300 | 0 | 0,00% | 13.324.550.000 | 13.324.550.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | ACV | UPCOM | 978.200 | 978.200 | 0 | 0,00% | 35.703.010.000 | 35.703.010.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | CEO | HNX | 3.897.200 | 3.897.200 | 0 | 0,00% | 44.735.030.000 | 44.735.030.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | FPT | HOSE | 16.985.400 | 16.985.400 | 0 | 0,00% | 778.255.745.000 | 778.255.745.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | HDB | HOSE | 17.912.100 | 17.912.100 | 0 | 0,00% | 385.448.375.000 | 385.448.375.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | HUT | HNX | 2.794.500 | 2.794.500 | 0 | 0,00% | 34.388.410.000 | 34.388.410.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | MSR | UPCOM | 1.060.500 | 1.060.500 | 0 | 0,00% | 51.159.160.000 | 51.159.160.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | PVS | HNX | 1.647.600 | 1.647.600 | 0 | 0,00% | 43.984.730.000 | 43.984.730.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | SHB | HOSE | 29.552.900 | 29.552.900 | 0 | 0,00% | 307.046.685.000 | 307.046.685.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | SHS | HNX | 6.590.500 | 6.590.500 | 0 | 0,00% | 87.253.780.000 | 87.253.780.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | VC3 | HNX | 1.182.300 | 1.182.300 | 0 | 0,00% | 27.502.570.000 | 27.502.570.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | VCP | UPCOM | 314.100 | 314.100 | 0 | 0,00% | 12.554.070.000 | 12.554.070.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | VGI | UPCOM | 255.400 | 255.400 | 0 | 0,00% | 17.755.540.000 | 17.755.540.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | VIC | HOSE | 1.333.700 | 1.333.700 | 0 | 0,00% | 324.260.780.000 | 324.260.780.000 | 0,00% | khớp |  |
| 2026-11-23 | symbol | VIX | HOSE | 24.800.100 | 24.800.100 | 0 | 0,00% | 313.674.625.000 | 313.674.625.000 | 0,00% | khớp |  |
| 2026-11-25 | index | HNXINDEX | HNX | 45.151.400 | 45.603.976 | -452.576 | -0,99% | 589.680.430.000 | 588.319.102.900 | 0,23% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-25 | index | UPCOMINDEX | UPCOM | 28.394.900 | 28.086.228 | 308.672 | 1,10% | 417.152.630.000 | 394.961.901.400 | 5,62% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-25 | index | VNINDEX | HOSE | 404.417.100 | 410.637.498 | -6.220.398 | -1,51% | 8.304.519.788.000 | 8.446.320.976.650 | -1,68% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-25 | symbol | AAV | UPCOM | 14.300.900 | 14.436.100 | -135.200 | -0,94% | 41.677.730.000 | 42.069.810.000 | -0,93% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | CEO | HNX | 6.271.700 | 6.282.000 | -10.300 | -0,16% | 70.926.770.000 | 71.044.700.000 | -0,17% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | FPT | HOSE | 8.840.300 | 9.304.700 | -464.400 | -4,99% | 412.577.130.000 | 434.321.760.000 | -5,01% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | HUT | HNX | 5.513.700 | 5.519.200 | -5.500 | -0,10% | 67.856.980.000 | 67.925.180.000 | -0,10% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | IDC | HNX | 1.079.100 | 1.096.300 | -17.200 | -1,57% | 37.747.230.000 | 38.347.610.000 | -1,57% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | MSN | HOSE | 4.573.400 | 4.598.800 | -25.400 | -0,55% | 314.487.780.000 | 316.224.190.000 | -0,55% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | MSR | UPCOM | 3.170.900 | 3.255.200 | -84.300 | -2,59% | 170.187.720.000 | 174.559.890.000 | -2,50% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | PVS | HNX | 2.660.000 | 2.675.300 | -15.300 | -0,57% | 70.221.070.000 | 70.627.970.000 | -0,58% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | SHS | HNX | 10.888.800 | 11.046.200 | -157.400 | -1,42% | 143.460.870.000 | 145.543.130.000 | -1,43% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | SSI | HOSE | 14.431.600 | 14.918.300 | -486.700 | -3,26% | 282.041.175.000 | 291.605.325.000 | -3,28% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | VCP | UPCOM | 474.200 | 476.900 | -2.700 | -0,57% | 17.317.250.000 | 17.424.140.000 | -0,61% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | VEA | UPCOM | 406.900 | 415.900 | -9.000 | -2,16% | 12.487.300.000 | 12.761.940.000 | -2,15% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | VGI | UPCOM | 172.000 | 173.500 | -1.500 | -0,86% | 12.089.790.000 | 12.194.720.000 | -0,86% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | VIC | HOSE | 1.331.700 | 1.355.900 | -24.200 | -1,78% | 327.459.600.000 | 333.429.260.000 | -1,79% | Nguyên nhân chưa giải thích được |  |
| 2026-11-25 | symbol | VIX | HOSE | 32.187.900 | 32.337.400 | -149.500 | -0,46% | 404.003.745.000 | 405.901.440.000 | -0,47% | Nguyên nhân chưa giải thích được |  |
| 2026-11-26 | index | HNXINDEX | HNX | 63.965.800 | 64.004.734 | -38.934 | -0,06% | 832.395.770.000 | 830.320.216.000 | 0,25% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-26 | index | UPCOMINDEX | UPCOM | 18.876.900 | 17.772.231 | 1.104.669 | 6,22% | 365.748.330.000 | 322.053.962.300 | 13,57% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-26 | index | VNINDEX | HOSE | 690.731.600 | 691.586.402 | -854.802 | -0,12% | 13.453.428.200.000 | 13.479.036.090.070 | -0,19% | Nguyên nhân chưa giải thích được | Chưa xác minh: tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là tổng các mã đang theo dõi của sàn |
| 2026-11-26 | symbol | ACV | UPCOM | 787.900 | 787.900 | 0 | 0,00% | 28.028.590.000 | 28.028.590.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | CEO | HNX | 12.213.100 | 12.213.100 | 0 | 0,00% | 130.264.320.000 | 130.264.320.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | FPT | HOSE | 13.984.600 | 13.993.100 | -8.500 | -0,06% | 637.013.500.000 | 637.401.100.000 | -0,06% | Nguyên nhân chưa giải thích được |  |
| 2026-11-26 | symbol | HPG | HOSE | 24.564.700 | 24.564.700 | 0 | 0,00% | 488.156.055.000 | 488.156.055.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | HUT | HNX | 7.974.200 | 7.974.200 | 0 | 0,00% | 96.427.640.000 | 96.427.640.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | MBS | HNX | 4.865.100 | 4.865.100 | 0 | 0,00% | 71.728.990.000 | 71.728.990.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | MSR | UPCOM | 1.518.700 | 1.518.700 | 0 | 0,00% | 84.783.810.000 | 84.783.810.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | OIL | UPCOM | 1.409.700 | 1.409.700 | 0 | 0,00% | 15.930.440.000 | 15.930.440.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | PHP | UPCOM | 711.000 | 711.000 | 0 | 0,00% | 30.281.990.000 | 30.281.990.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | PVS | HNX | 3.166.200 | 3.166.200 | 0 | 0,00% | 81.807.310.000 | 81.807.310.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | SHS | HNX | 14.354.900 | 14.354.900 | 0 | 0,00% | 180.288.150.000 | 180.288.150.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | SSI | HOSE | 27.800.700 | 27.800.700 | 0 | 0,00% | 528.013.485.000 | 528.013.485.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | VCP | UPCOM | 1.005.100 | 1.005.100 | 0 | 0,00% | 32.296.150.000 | 32.296.150.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | VIC | HOSE | 2.106.200 | 2.106.200 | 0 | 0,00% | 498.307.450.000 | 498.307.450.000 | 0,00% | khớp |  |
| 2026-11-26 | symbol | VIX | HOSE | 56.072.400 | 56.072.400 | 0 | 0,00% | 674.839.025.000 | 674.839.025.000 | 0,00% | khớp |  |

- Mã: tổng trade_tick (mọi tick của ngày, gồm khớp mở cửa và ATC, không gồm thỏa thuận) so với totalMatch. Chỉ số: tổng các mã collector theo dõi của sàn đó so với totalMatch của chỉ số; phạm vi của totalMatch chỉ số chưa rõ.
- Giải thích chỉ nêu khi chênh trùng đúng số học với khớp mở cửa, ATC, totalDeal hoặc tổng của chúng; nguyên nhân chưa được xác minh.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 9. Top 10 mã theo giá trị khớp và theo spread trung vị, mỗi sàn

Nguồn: Bảng DB: trade_tick, metrics_1m, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: VND; spread tính bằng điểm cơ bản (bps)

| Ngày | Sàn | Xếp hạng theo | Hạng | Mã | Giá trị khớp (VND) | spread_bps trung vị | Số thanh phút |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | HOSE | giá trị khớp | 1 | FPT | 764.594.000.000 | 10,6213 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 2 | HPG | 454.061.075.000 | 23,9521 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 3 | VIC | 443.048.170.000 | 8,0613 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 4 | VCB | 419.116.720.000 | 19,5122 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 5 | VIX | 370.484.750.000 | 39,2927 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 6 | SHB | 327.380.660.000 | 47,0588 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 7 | VPB | 319.180.410.000 | 23,3372 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 8 | KDH | 313.132.240.000 | 31,7965 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 9 | VHM | 305.823.290.000 | 16,3532 | 225 |
| 2026-11-18 | HOSE | giá trị khớp | 10 | TCB | 292.480.895.000 | 23,8949 | 225 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | FRT | 63.390.500.000 | 6,8517 | 207 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | MCH | 61.797.830.000 | 7,5273 | 205 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | VIC | 443.048.170.000 | 8,0613 | 225 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | SIP | 5.915.800.000 | 10,0959 | 183 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | ELC | 9.692.691.000 | 10,2407 | 205 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | HHS | 8.163.931.000 | 10,3252 | 207 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | NAF | 10.987.525.000 | 10,4439 | 61 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | REE | 30.034.475.000 | 10,4987 | 215 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | HHV | 25.932.728.000 | 10,6101 | 223 |
| 2026-11-18 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | FPT | 764.594.000.000 | 10,6213 | 225 |
| 2026-11-18 | HNX | giá trị khớp | 1 | PVS | 108.890.900.000 | 36,6972 | 240 |
| 2026-11-18 | HNX | giá trị khớp | 2 | SHS | 104.283.260.000 | 76,0456 | 240 |
| 2026-11-18 | HNX | giá trị khớp | 3 | CEO | 68.872.510.000 | 82,9876 | 240 |
| 2026-11-18 | HNX | giá trị khớp | 4 | MBS | 58.610.030.000 | 63,4921 | 239 |
| 2026-11-18 | HNX | giá trị khớp | 5 | IDC | 30.970.400.000 | 29,6296 | 239 |
| 2026-11-18 | HNX | giá trị khớp | 6 | VC3 | 28.716.390.000 | 43,3839 | 172 |
| 2026-11-18 | HNX | giá trị khớp | 7 | TIG | 24.245.650.000 | 392,1569 | 238 |
| 2026-11-18 | HNX | giá trị khớp | 8 | BVS | 15.303.380.000 | 38,0952 | 221 |
| 2026-11-18 | HNX | giá trị khớp | 9 | VTZ | 13.274.470.000 | 49,3827 | 177 |
| 2026-11-18 | HNX | giá trị khớp | 10 | TNG | 11.484.200.000 | 60,0601 | 236 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | NTP | 8.048.850.000 | 18,8857 | 191 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | IDC | 30.970.400.000 | 29,6296 | 239 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | PVS | 108.890.900.000 | 36,6972 | 240 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 15.303.380.000 | 38,0952 | 221 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | VC3 | 28.716.390.000 | 43,3839 | 172 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | SZB | 543.870.000 | 43,4783 | 84 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | VTZ | 13.274.470.000 | 49,3827 | 177 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | DP3 | 275.850.000 | 49,9584 | 39 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | PLC | 2.998.480.000 | 52,2193 | 153 |
| 2026-11-18 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | VGS | 10.123.350.000 | 53,3333 | 223 |
| 2026-11-18 | UPCOM | giá trị khớp | 1 | MSR | 134.496.460.000 | 19,2493 | 270 |
| 2026-11-18 | UPCOM | giá trị khớp | 2 | PHP | 23.860.640.000 | 22,4972 | 264 |
| 2026-11-18 | UPCOM | giá trị khớp | 3 | VGI | 20.383.700.000 | 14,4196 | 256 |
| 2026-11-18 | UPCOM | giá trị khớp | 4 | ACV | 18.280.620.000 | 26,4201 | 268 |
| 2026-11-18 | UPCOM | giá trị khớp | 5 | VCP | 15.940.290.000 | 92,5926 | 224 |
| 2026-11-18 | UPCOM | giá trị khớp | 6 | DRI | 14.726.360.000 | 77,821 | 261 |
| 2026-11-18 | UPCOM | giá trị khớp | 7 | OIL | 13.369.170.000 | 83,682 | 267 |
| 2026-11-18 | UPCOM | giá trị khớp | 8 | CLI | 11.961.480.000 | 36,1664 | 77 |
| 2026-11-18 | UPCOM | giá trị khớp | 9 | AMS | 11.773.010.000 | 103,6269 | 225 |
| 2026-11-18 | UPCOM | giá trị khớp | 10 | TV1 | 10.737.980.000 | 38,9864 | 247 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | VGI | 20.383.700.000 | 14,4196 | 256 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | MSR | 134.496.460.000 | 19,2493 | 270 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | F88 | 7.750.510.000 | 20,3046 | 234 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | QNS | 1.498.010.000 | 20,7684 | 135 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | PHP | 23.860.640.000 | 22,4972 | 264 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | ACV | 18.280.620.000 | 26,4201 | 268 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | SAS | 3.576.530.000 | 33,389 | 155 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | VEA | 10.661.450.000 | 33,389 | 268 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | CLI | 11.961.480.000 | 36,1664 | 77 |
| 2026-11-18 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | VLB | 1.168.580.000 | 37,8072 | 156 |
| 2026-11-19 | HOSE | giá trị khớp | 1 | FPT | 852.509.975.000 | 10,805 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 2 | VIC | 428.411.800.000 | 8,261 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 3 | VIX | 391.182.250.000 | 39,1389 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 4 | VPB | 350.454.200.000 | 24,1255 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 5 | HPG | 313.837.170.000 | 24,42 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 6 | SSI | 264.208.930.000 | 25,5428 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 7 | SHB | 258.822.450.000 | 47,7327 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 8 | VCB | 216.013.250.000 | 19,6271 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 9 | VHM | 211.780.450.000 | 16,5975 | 225 |
| 2026-11-19 | HOSE | giá trị khớp | 10 | HDB | 199.426.160.000 | 22,7531 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | VJC | 117.056.800.000 | 7,3073 | 218 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | VIC | 428.411.800.000 | 8,261 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | DIG | 57.924.516.000 | 10,0452 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | NAF | 14.231.165.000 | 10,4221 | 74 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | REE | 37.559.705.000 | 10,5876 | 224 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | VPL | 21.809.740.000 | 10,5988 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | VDS | 3.939.256.000 | 10,6326 | 204 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | HHV | 18.392.637.000 | 10,7585 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | FPT | 852.509.975.000 | 10,805 | 225 |
| 2026-11-19 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | SIP | 10.907.710.000 | 11,422 | 219 |
| 2026-11-19 | HNX | giá trị khớp | 1 | SHS | 103.895.880.000 | 76,6284 | 240 |
| 2026-11-19 | HNX | giá trị khớp | 2 | HUT | 99.621.650.000 | 81,6327 | 240 |
| 2026-11-19 | HNX | giá trị khớp | 3 | PVS | 64.200.960.000 | 37,3832 | 240 |
| 2026-11-19 | HNX | giá trị khớp | 4 | CEO | 61.954.100.000 | 84,3882 | 240 |
| 2026-11-19 | HNX | giá trị khớp | 5 | MBS | 39.558.620.000 | 64,3087 | 240 |
| 2026-11-19 | HNX | giá trị khớp | 6 | IDC | 25.798.230.000 | 29,7177 | 239 |
| 2026-11-19 | HNX | giá trị khớp | 7 | VC3 | 17.355.070.000 | 42,8266 | 152 |
| 2026-11-19 | HNX | giá trị khớp | 8 | TIG | 15.133.990.000 | 392,1569 | 235 |
| 2026-11-19 | HNX | giá trị khớp | 9 | BVS | 14.294.510.000 | 38,5356 | 232 |
| 2026-11-19 | HNX | giá trị khớp | 10 | MST | 14.281.300.000 | 118,3432 | 144 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | IDC | 25.798.230.000 | 29,7177 | 239 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | PVS | 64.200.960.000 | 37,3832 | 240 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | NTP | 5.416.070.000 | 37,9507 | 181 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 14.294.510.000 | 38,5356 | 232 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | VC3 | 17.355.070.000 | 42,8266 | 152 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | KSF | 5.278.960.000 | 44,6098 | 58 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | VTZ | 14.023.590.000 | 49,14 | 161 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | TMB | 2.821.610.000 | 53,1915 | 141 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | PLC | 3.192.600.000 | 53,3333 | 187 |
| 2026-11-19 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | VGS | 7.605.930.000 | 53,9084 | 227 |
| 2026-11-19 | UPCOM | giá trị khớp | 1 | MSR | 43.340.350.000 | 19,4742 | 270 |
| 2026-11-19 | UPCOM | giá trị khớp | 2 | ACV | 16.460.310.000 | 26,4901 | 264 |
| 2026-11-19 | UPCOM | giá trị khớp | 3 | PHP | 15.716.630.000 | 22,805 | 255 |
| 2026-11-19 | UPCOM | giá trị khớp | 4 | VGI | 15.203.690.000 | 14,7167 | 255 |
| 2026-11-19 | UPCOM | giá trị khớp | 5 | HNG | 13.770.900.000 | 176,9912 | 227 |
| 2026-11-19 | UPCOM | giá trị khớp | 6 | VCP | 12.619.650.000 | 85,3485 | 245 |
| 2026-11-19 | UPCOM | giá trị khớp | 7 | VEA | 11.607.150.000 | 33,2779 | 263 |
| 2026-11-19 | UPCOM | giá trị khớp | 8 | CLI | 11.482.260.000 | 35,3982 | 98 |
| 2026-11-19 | UPCOM | giá trị khớp | 9 | OIL | 8.184.280.000 | 84,3882 | 265 |
| 2026-11-19 | UPCOM | giá trị khớp | 10 | DDV | 6.288.430.000 | 67,7966 | 237 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | VGR | 753.670.000 | 7,7012 | 42 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | VGI | 15.203.690.000 | 14,7167 | 255 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | MSR | 43.340.350.000 | 19,4742 | 270 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | QNS | 1.820.040.000 | 20,7684 | 145 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | PHP | 15.716.630.000 | 22,805 | 255 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | ACV | 16.460.310.000 | 26,4901 | 264 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | VEA | 11.607.150.000 | 33,2779 | 263 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | FOC | 266.960.000 | 35,1494 | 52 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | CLI | 11.482.260.000 | 35,3982 | 98 |
| 2026-11-19 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | FOX | 1.231.110.000 | 37,4532 | 154 |
| 2026-11-20 | HOSE | giá trị khớp | 1 | FPT | 475.725.870.000 | 11,0558 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 2 | SSI | 387.592.045.000 | 25,8065 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 3 | HDB | 342.149.505.000 | 23,1214 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 4 | VPB | 262.624.960.000 | 24,5399 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 5 | VHM | 247.581.840.000 | 16,9062 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 6 | VIX | 225.864.895.000 | 39,4477 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 7 | TCB | 192.441.685.000 | 24,6002 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 8 | SHB | 189.080.990.000 | 48,4262 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 9 | HPG | 185.773.505.000 | 24,6609 | 147 |
| 2026-11-20 | HOSE | giá trị khớp | 10 | MSN | 185.233.130.000 | 14,4613 | 147 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | VIC | 166.507.240.000 | 8,4353 | 147 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | DIG | 47.932.360.000 | 10,0756 | 147 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | NAF | 6.378.370.000 | 10,4221 | 41 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | VIP | 251.703.000 | 10,4221 | 43 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | VPL | 25.369.590.000 | 10,5876 | 132 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | REE | 16.392.650.000 | 10,6667 | 147 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | HHV | 14.953.114.000 | 10,8992 | 146 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | HAH | 5.708.485.000 | 10,9111 | 116 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | FPT | 475.725.870.000 | 11,0558 | 147 |
| 2026-11-20 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | SAB | 8.890.680.000 | 11,7578 | 142 |
| 2026-11-20 | HNX | giá trị khớp | 1 | CEO | 99.113.410.000 | 85,8369 | 162 |
| 2026-11-20 | HNX | giá trị khớp | 2 | SHS | 70.888.600.000 | 76,0456 | 162 |
| 2026-11-20 | HNX | giá trị khớp | 3 | PVS | 58.894.280.000 | 37,0372 | 162 |
| 2026-11-20 | HNX | giá trị khớp | 4 | HUT | 48.400.350.000 | 81,6327 | 121 |
| 2026-11-20 | HNX | giá trị khớp | 5 | MBS | 38.262.350.000 | 65,1466 | 162 |
| 2026-11-20 | HNX | giá trị khớp | 6 | IDC | 24.638.220.000 | 59,3472 | 157 |
| 2026-11-20 | HNX | giá trị khớp | 7 | VC3 | 12.633.190.000 | 43,1965 | 115 |
| 2026-11-20 | HNX | giá trị khớp | 8 | VTZ | 11.130.100.000 | 49,14 | 95 |
| 2026-11-20 | HNX | giá trị khớp | 9 | BVS | 7.398.540.000 | 38,835 | 145 |
| 2026-11-20 | HNX | giá trị khớp | 10 | VFS | 6.384.980.000 | 112,9944 | 156 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | NTP | 1.590.760.000 | 19,1022 | 97 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | VCS | 251.710.000 | 34,5423 | 77 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | PVS | 58.894.280.000 | 37,0372 | 162 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 7.398.540.000 | 38,835 | 145 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | KSV | 2.735.230.000 | 41,7537 | 104 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | VC3 | 12.633.190.000 | 43,1965 | 115 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | VTZ | 11.130.100.000 | 49,14 | 95 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | VGS | 3.237.860.000 | 53,3333 | 138 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | PLC | 1.992.910.000 | 54,2005 | 104 |
| 2026-11-20 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | IDC | 24.638.220.000 | 59,3472 | 157 |
| 2026-11-20 | UPCOM | giá trị khớp | 1 | MSR | 41.763.600.000 | 20,141 | 191 |
| 2026-11-20 | UPCOM | giá trị khớp | 2 | ACV | 20.117.900.000 | 27,137 | 191 |
| 2026-11-20 | UPCOM | giá trị khớp | 3 | OIL | 13.175.610.000 | 84,3882 | 190 |
| 2026-11-20 | UPCOM | giá trị khớp | 4 | PHP | 10.337.940.000 | 22,1976 | 186 |
| 2026-11-20 | UPCOM | giá trị khớp | 5 | CLI | 8.457.150.000 | 34,904 | 71 |
| 2026-11-20 | UPCOM | giá trị khớp | 6 | VEA | 7.879.790.000 | 32,9489 | 190 |
| 2026-11-20 | UPCOM | giá trị khớp | 7 | VGI | 6.685.760.000 | 15,0716 | 179 |
| 2026-11-20 | UPCOM | giá trị khớp | 8 | VCP | 6.624.760.000 | 82,3045 | 140 |
| 2026-11-20 | UPCOM | giá trị khớp | 9 | VTD | 5.793.840.000 | 338,9831 | 128 |
| 2026-11-20 | UPCOM | giá trị khớp | 10 | AAS | 5.774.790.000 | 102,5641 | 176 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | VGI | 6.685.760.000 | 15,0716 | 179 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | VGR | 858.120.000 | 15,3965 | 34 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | MSR | 41.763.600.000 | 20,141 | 191 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | QNS | 4.017.960.000 | 20,8551 | 125 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | PHP | 10.337.940.000 | 22,1976 | 186 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | ACV | 20.117.900.000 | 27,137 | 191 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | VEA | 7.879.790.000 | 32,9489 | 190 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | CLI | 8.457.150.000 | 34,904 | 71 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | FOX | 1.618.690.000 | 37,594 | 132 |
| 2026-11-20 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | F88 | 2.474.770.000 | 42,1941 | 133 |
| 2026-11-23 | HOSE | giá trị khớp | 1 | FPT | 778.255.745.000 | 10,9469 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 2 | HDB | 385.448.375.000 | 23,4467 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 3 | VIC | 324.260.780.000 | 12,3077 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 4 | VIX | 313.674.625.000 | 39,604 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 5 | SHB | 307.046.685.000 | 48,4262 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 6 | SSI | 301.858.185.000 | 25,3485 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 7 | VHM | 245.378.060.000 | 16,5975 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 8 | HPG | 244.412.580.000 | 24,5399 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 9 | VPB | 243.003.180.000 | 24,5399 | 225 |
| 2026-11-23 | HOSE | giá trị khớp | 10 | TCB | 225.994.075.000 | 24,1255 | 225 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | DIG | 30.023.746.000 | 10,0959 | 225 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | NVL | 93.198.464.000 | 10,1989 | 225 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | NAF | 16.553.635.000 | 10,4112 | 86 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | VIP | 183.452.000 | 10,4221 | 55 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | VPL | 50.559.520.000 | 10,4221 | 222 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | REE | 48.622.380.000 | 10,8284 | 225 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | HHV | 21.026.845.000 | 10,923 | 222 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | FPT | 778.255.745.000 | 10,9469 | 225 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | VAB | 3.262.684.000 | 11,1545 | 137 |
| 2026-11-23 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | SAB | 18.676.385.000 | 11,7716 | 222 |
| 2026-11-23 | HNX | giá trị khớp | 1 | SHS | 87.253.780.000 | 76,0456 | 240 |
| 2026-11-23 | HNX | giá trị khớp | 2 | CEO | 44.735.030.000 | 87,3362 | 240 |
| 2026-11-23 | HNX | giá trị khớp | 3 | PVS | 43.984.730.000 | 37,5235 | 240 |
| 2026-11-23 | HNX | giá trị khớp | 4 | HUT | 34.388.410.000 | 81,6327 | 234 |
| 2026-11-23 | HNX | giá trị khớp | 5 | VC3 | 27.502.570.000 | 43,0108 | 180 |
| 2026-11-23 | HNX | giá trị khớp | 6 | MBS | 26.680.090.000 | 65,1466 | 240 |
| 2026-11-23 | HNX | giá trị khớp | 7 | IDC | 26.648.810.000 | 29,1971 | 239 |
| 2026-11-23 | HNX | giá trị khớp | 8 | TIG | 13.720.120.000 | 377,3585 | 225 |
| 2026-11-23 | HNX | giá trị khớp | 9 | VTZ | 11.783.630.000 | 48,8998 | 143 |
| 2026-11-23 | HNX | giá trị khớp | 10 | NVB | 7.233.260.000 | 68,7285 | 220 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | NTP | 4.477.950.000 | 19,1388 | 159 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | IDC | 26.648.810.000 | 29,1971 | 239 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | PVS | 43.984.730.000 | 37,5235 | 240 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 6.238.650.000 | 38,835 | 213 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | VC3 | 27.502.570.000 | 43,0108 | 180 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | VTZ | 11.783.630.000 | 48,8998 | 143 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | VGS | 6.285.810.000 | 52,2193 | 209 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | PLC | 1.306.070.000 | 54,4959 | 147 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | TNG | 3.808.400.000 | 60,423 | 203 |
| 2026-11-23 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | MBS | 26.680.090.000 | 65,1466 | 240 |
| 2026-11-23 | UPCOM | giá trị khớp | 1 | MSR | 51.159.160.000 | 20,7254 | 270 |
| 2026-11-23 | UPCOM | giá trị khớp | 2 | ACV | 35.703.010.000 | 27,4348 | 254 |
| 2026-11-23 | UPCOM | giá trị khớp | 3 | VGI | 17.755.540.000 | 28,3688 | 245 |
| 2026-11-23 | UPCOM | giá trị khớp | 4 | ABB | 13.324.550.000 | 58,651 | 212 |
| 2026-11-23 | UPCOM | giá trị khớp | 5 | VCP | 12.554.070.000 | 51,0207 | 234 |
| 2026-11-23 | UPCOM | giá trị khớp | 6 | PHP | 11.421.800.000 | 22,3464 | 237 |
| 2026-11-23 | UPCOM | giá trị khớp | 7 | CLI | 11.219.620.000 | 33,8409 | 80 |
| 2026-11-23 | UPCOM | giá trị khớp | 8 | OIL | 9.508.780.000 | 83,682 | 262 |
| 2026-11-23 | UPCOM | giá trị khớp | 9 | VEA | 8.017.050.000 | 33,0579 | 244 |
| 2026-11-23 | UPCOM | giá trị khớp | 10 | AAS | 7.881.360.000 | 104,712 | 201 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | MSR | 51.159.160.000 | 20,7254 | 270 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | QNS | 6.072.770.000 | 21,0305 | 194 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | PHP | 11.421.800.000 | 22,3464 | 237 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | ACV | 35.703.010.000 | 27,4348 | 254 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | VGI | 17.755.540.000 | 28,3688 | 245 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | VEA | 8.017.050.000 | 33,0579 | 244 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | CLI | 11.219.620.000 | 33,8409 | 80 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | FOX | 2.998.330.000 | 37,8072 | 169 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | PPH | 262.030.000 | 38,9864 | 32 |
| 2026-11-23 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | MML | 1.484.660.000 | 43,4785 | 106 |
| 2026-11-25 | HOSE | giá trị khớp | 1 | FPT | 412.577.130.000 | 10,6667 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 2 | VIX | 404.003.745.000 | 39,4477 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 3 | VIC | 327.459.600.000 | 4,0708 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 4 | MSN | 314.487.780.000 | 14,5985 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 5 | SSI | 282.041.175.000 | 25,413 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 6 | VPB | 281.682.715.000 | 24,4798 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 7 | TCB | 241.577.155.000 | 24,1255 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 8 | HPG | 226.982.065.000 | 24,4798 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 9 | VHM | 221.285.220.000 | 16,3265 | 224 |
| 2026-11-25 | HOSE | giá trị khớp | 10 | SHB | 209.533.395.000 | 47,7327 | 224 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | VIC | 327.459.600.000 | 4,0708 | 224 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | MCH | 61.341.000.000 | 7,533 | 194 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | NVL | 98.978.521.000 | 10,0959 | 223 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | DIG | 52.193.267.000 | 10,1368 | 224 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | NAF | 27.158.730.000 | 10,4004 | 130 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | FPT | 412.577.130.000 | 10,6667 | 224 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | REE | 34.588.810.000 | 10,7239 | 219 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | HHV | 16.241.828.000 | 10,8637 | 219 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | VAB | 3.987.476.000 | 11,1297 | 159 |
| 2026-11-25 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | SAB | 72.665.340.000 | 11,396 | 224 |
| 2026-11-25 | HNX | giá trị khớp | 1 | SHS | 143.460.870.000 | 75,4717 | 239 |
| 2026-11-25 | HNX | giá trị khớp | 2 | CEO | 70.926.770.000 | 87,3362 | 239 |
| 2026-11-25 | HNX | giá trị khớp | 3 | PVS | 70.221.070.000 | 37,5235 | 238 |
| 2026-11-25 | HNX | giá trị khớp | 4 | HUT | 67.856.980.000 | 80,9717 | 206 |
| 2026-11-25 | HNX | giá trị khớp | 5 | IDC | 37.747.230.000 | 28,6123 | 236 |
| 2026-11-25 | HNX | giá trị khớp | 6 | VC3 | 29.121.990.000 | 42,6439 | 180 |
| 2026-11-25 | HNX | giá trị khớp | 7 | MBS | 27.061.700.000 | 64,7249 | 237 |
| 2026-11-25 | HNX | giá trị khớp | 8 | TIG | 13.920.150.000 | 363,6364 | 233 |
| 2026-11-25 | HNX | giá trị khớp | 9 | BVS | 11.899.360.000 | 38,5356 | 195 |
| 2026-11-25 | HNX | giá trị khớp | 10 | VTZ | 10.408.800.000 | 97,561 | 128 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | NTP | 7.206.240.000 | 19,0658 | 170 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | IDC | 37.747.230.000 | 28,6123 | 236 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | PVS | 70.221.070.000 | 37,5235 | 238 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 11.899.360.000 | 38,5356 | 195 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | TMB | 925.950.000 | 40,4313 | 74 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | VC3 | 29.121.990.000 | 42,6439 | 180 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | SZB | 215.810.000 | 44,5434 | 47 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | PLC | 1.917.950.000 | 53,0504 | 138 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | VGS | 4.600.130.000 | 53,3333 | 187 |
| 2026-11-25 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | VNR | 51.060.000 | 58,9971 | 41 |
| 2026-11-25 | UPCOM | giá trị khớp | 1 | MSR | 170.187.720.000 | 19,3611 | 269 |
| 2026-11-25 | UPCOM | giá trị khớp | 2 | AAV | 41.677.730.000 | 327,8689 | 190 |
| 2026-11-25 | UPCOM | giá trị khớp | 3 | VCP | 17.317.250.000 | 100 | 209 |
| 2026-11-25 | UPCOM | giá trị khớp | 4 | VEA | 12.487.300.000 | 32,7332 | 253 |
| 2026-11-25 | UPCOM | giá trị khớp | 5 | VGI | 12.089.790.000 | 14,3369 | 243 |
| 2026-11-25 | UPCOM | giá trị khớp | 6 | ACV | 11.445.760.000 | 27,0636 | 248 |
| 2026-11-25 | UPCOM | giá trị khớp | 7 | CLI | 9.258.300.000 | 35,0263 | 60 |
| 2026-11-25 | UPCOM | giá trị khớp | 8 | F88 | 8.921.330.000 | 21,4362 | 211 |
| 2026-11-25 | UPCOM | giá trị khớp | 9 | PHP | 8.446.770.000 | 22,3964 | 242 |
| 2026-11-25 | UPCOM | giá trị khớp | 10 | QNS | 7.507.780.000 | 21,1193 | 163 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | VGI | 12.089.790.000 | 14,3369 | 243 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | FOX | 2.751.840.000 | 18,5014 | 152 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | MSR | 170.187.720.000 | 19,3611 | 269 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | QNS | 7.507.780.000 | 21,1193 | 163 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | F88 | 8.921.330.000 | 21,4362 | 211 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | PHP | 8.446.770.000 | 22,3964 | 242 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | ACV | 11.445.760.000 | 27,0636 | 248 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | VEA | 12.487.300.000 | 32,7332 | 253 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | CLI | 9.258.300.000 | 35,0263 | 60 |
| 2026-11-25 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | GCF | 1.413.270.000 | 49,8753 | 43 |
| 2026-11-26 | HOSE | giá trị khớp | 1 | VIX | 674.839.025.000 | 41,58 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 2 | FPT | 637.013.500.000 | 10,9349 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 3 | SSI | 528.013.485.000 | 26,2812 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 4 | VIC | 498.307.450.000 | 4,185 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 5 | HPG | 488.156.055.000 | 25,0941 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 6 | TCB | 455.720.695.000 | 24,7831 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 7 | MWG | 363.079.050.000 | 14,7601 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 8 | MSN | 360.442.340.000 | 14,6951 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 9 | GEX | 358.260.310.000 | 26,2123 | 225 |
| 2026-11-26 | HOSE | giá trị khớp | 10 | SHB | 357.040.025.000 | 49,14 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 1 | VIC | 498.307.450.000 | 4,185 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 2 | VJC | 124.664.590.000 | 7,3665 | 217 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 3 | BVB | 13.055.831.000 | 10,0351 | 207 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 4 | VCB | 227.312.300.000 | 10,0857 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 5 | HSG | 56.131.684.000 | 10,1061 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 6 | NAF | 30.255.570.000 | 10,2512 | 161 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 7 | DIG | 86.547.312.000 | 10,6101 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 8 | FPT | 637.013.500.000 | 10,9349 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 9 | REE | 54.614.325.000 | 11,0436 | 225 |
| 2026-11-26 | HOSE | spread trung vị (thấp = thanh khoản tốt) | 10 | NVL | 174.095.301.000 | 11,1049 | 225 |
| 2026-11-26 | HNX | giá trị khớp | 1 | SHS | 180.288.150.000 | 79,0514 | 240 |
| 2026-11-26 | HNX | giá trị khớp | 2 | CEO | 130.264.320.000 | 93,0233 | 240 |
| 2026-11-26 | HNX | giá trị khớp | 3 | HUT | 96.427.640.000 | 82,3045 | 211 |
| 2026-11-26 | HNX | giá trị khớp | 4 | PVS | 81.807.310.000 | 38,3877 | 240 |
| 2026-11-26 | HNX | giá trị khớp | 5 | MBS | 71.728.990.000 | 67,3401 | 240 |
| 2026-11-26 | HNX | giá trị khớp | 6 | IDC | 30.770.770.000 | 29,2826 | 240 |
| 2026-11-26 | HNX | giá trị khớp | 7 | VC3 | 29.045.000.000 | 42,8266 | 179 |
| 2026-11-26 | HNX | giá trị khớp | 8 | BVS | 23.711.560.000 | 40,0802 | 235 |
| 2026-11-26 | HNX | giá trị khớp | 9 | NVB | 23.486.350.000 | 67,7966 | 234 |
| 2026-11-26 | HNX | giá trị khớp | 10 | TNG | 23.389.160.000 | 61,9195 | 235 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 1 | IDC | 30.770.770.000 | 29,2826 | 240 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 2 | NTP | 4.974.150.000 | 38,0952 | 170 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 3 | PVS | 81.807.310.000 | 38,3877 | 240 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 4 | BVS | 23.711.560.000 | 40,0802 | 235 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 5 | VC3 | 29.045.000.000 | 42,8266 | 179 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 6 | SZB | 151.890.000 | 44,7427 | 47 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 7 | VTZ | 12.822.880.000 | 49,14 | 133 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 8 | PLC | 4.355.220.000 | 54,4959 | 171 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 9 | VGS | 10.335.400.000 | 55,0964 | 226 |
| 2026-11-26 | HNX | spread trung vị (thấp = thanh khoản tốt) | 10 | HVT | 645.380.000 | 56,338 | 73 |
| 2026-11-26 | UPCOM | giá trị khớp | 1 | MSR | 84.783.810.000 | 17,9051 | 270 |
| 2026-11-26 | UPCOM | giá trị khớp | 2 | VCP | 32.296.150.000 | 148,1481 | 246 |
| 2026-11-26 | UPCOM | giá trị khớp | 3 | PHP | 30.281.990.000 | 23,5571 | 266 |
| 2026-11-26 | UPCOM | giá trị khớp | 4 | ACV | 28.028.590.000 | 28,2087 | 270 |
| 2026-11-26 | UPCOM | giá trị khớp | 5 | OIL | 15.930.440.000 | 87,3362 | 269 |
| 2026-11-26 | UPCOM | giá trị khớp | 6 | VGI | 10.576.320.000 | 28,9645 | 256 |
| 2026-11-26 | UPCOM | giá trị khớp | 7 | VEA | 9.958.950.000 | 32,5203 | 261 |
| 2026-11-26 | UPCOM | giá trị khớp | 8 | VGT | 9.899.430.000 | 97,561 | 241 |
| 2026-11-26 | UPCOM | giá trị khớp | 9 | VLC | 9.488.170.000 | 96,6184 | 55 |
| 2026-11-26 | UPCOM | giá trị khớp | 10 | F88 | 9.251.130.000 | 43,0108 | 226 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 1 | MSR | 84.783.810.000 | 17,9051 | 270 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 2 | QNS | 7.940.940.000 | 21,0305 | 163 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 3 | PHP | 30.281.990.000 | 23,5571 | 266 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 4 | ACV | 28.028.590.000 | 28,2087 | 270 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 5 | VGI | 10.576.320.000 | 28,9645 | 256 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 6 | VEA | 9.958.950.000 | 32,5203 | 261 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 7 | FOX | 2.769.470.000 | 37,594 | 181 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 8 | PPH | 1.182.910.000 | 40,0802 | 111 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 9 | SCL | 1.584.880.000 | 40,2414 | 137 |
| 2026-11-26 | UPCOM | spread trung vị (thấp = thanh khoản tốt) | 10 | VLB | 5.176.070.000 | 41,841 | 150 |

- Xếp hạng theo spread chỉ xét mã có ít nhất 30 thanh phút trong ngày (TOP_MIN_BARS = 30, [Giả định]); mã ít thanh có số liệu kém ổn định.
- Giá trị khớp = tổng price × qty của mọi tick trong ngày (gồm khớp định kỳ). Spread trung vị là trung vị spread_bps của các thanh phút; thấp hơn nghĩa là chênh lệch giá mua/bán nhìn thấy hẹp hơn. Đây là mô tả thanh khoản, không phải khuyến nghị.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 10. Độ nhạy của z volume theo số thanh có giao dịch tối thiểu N

Nguồn: Bảng DB: metrics_1m (volume). Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: z không có đơn vị; số cảnh báo, số đợt, số thanh; tỉ lệ trong [0, 1]

| N | Ngày | Đang áp dụng | Ngưỡng WATCH | Ngưỡng ALERT | Số thanh có z | Cảnh báo volume (WATCH + ALERT) | Trong đó ALERT | Số đợt | max \|z\| | Cảnh báo / thanh có z | Trong mẫu / ngoài mẫu |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 2026-11-18 |  | 2,8035 | 9,834 | 46.234 | 2.314 | 472 | 1.775 | 1.269,863 | 5,00% | trong mẫu |
| 0 | 2026-11-19 |  | 2,8035 | 9,834 | 45.702 | 2.294 | 471 | 1.731 | 3.001,982 | 5,02% | trong mẫu |
| 0 | 2026-11-20 |  | 2,8035 | 9,834 | 29.735 | 1.444 | 326 | 1.119 | 824,0146 | 4,86% | ngoài mẫu |
| 0 | 2026-11-23 |  | 2,8035 | 9,834 | 43.585 | 2.148 | 402 | 1.688 | 1.838,2095 | 4,93% | trong mẫu |
| 0 | 2026-11-25 |  | 2,8035 | 9,834 | 42.723 | 2.157 | 438 | 1.638 | 3.286,1528 | 5,05% | trong mẫu |
| 0 | 2026-11-26 |  | 2,8035 | 9,834 | 49.077 | 2.451 | 387 | 1.811 | 1.299,2477 | 4,99% | ngoài mẫu |
| 3 | 2026-11-18 |  | 2,7552 | 9,3331 | 44.591 | 2.237 | 449 | 1.707 | 443,4946 | 5,02% | trong mẫu |
| 3 | 2026-11-19 |  | 2,7552 | 9,3331 | 44.447 | 2.218 | 453 | 1.657 | 1.074,6836 | 4,99% | trong mẫu |
| 3 | 2026-11-20 |  | 2,7552 | 9,3331 | 28.714 | 1.381 | 301 | 1.066 | 306,3035 | 4,81% | ngoài mẫu |
| 3 | 2026-11-23 |  | 2,7552 | 9,3331 | 42.443 | 2.094 | 392 | 1.628 | 413,3057 | 4,93% | trong mẫu |
| 3 | 2026-11-25 |  | 2,7552 | 9,3331 | 41.546 | 2.103 | 437 | 1.583 | 303,0573 | 5,06% | trong mẫu |
| 3 | 2026-11-26 |  | 2,7552 | 9,3331 | 47.911 | 2.388 | 379 | 1.757 | 645,4157 | 4,98% | ngoài mẫu |
| 5 | 2026-11-18 |  | 2,7042 | 8,8837 | 42.573 | 2.132 | 431 | 1.596 | 443,4946 | 5,01% | trong mẫu |
| 5 | 2026-11-19 |  | 2,7042 | 8,8837 | 42.852 | 2.138 | 450 | 1.580 | 1.074,6836 | 4,99% | trong mẫu |
| 5 | 2026-11-20 |  | 2,7042 | 8,8837 | 27.400 | 1.308 | 284 | 1.010 | 285,1745 | 4,77% | ngoài mẫu |
| 5 | 2026-11-23 |  | 2,7042 | 8,8837 | 40.799 | 2.024 | 371 | 1.559 | 413,3057 | 4,96% | trong mẫu |
| 5 | 2026-11-25 |  | 2,7042 | 8,8837 | 39.695 | 2.002 | 408 | 1.500 | 213,4259 | 5,04% | trong mẫu |
| 5 | 2026-11-26 |  | 2,7042 | 8,8837 | 46.353 | 2.305 | 363 | 1.679 | 359,9686 | 4,97% | ngoài mẫu |
| 8 | 2026-11-18 | * | 2,6418 | 8,4417 | 38.885 | 1.976 | 395 | 1.458 | 360,4406 | 5,08% | trong mẫu |
| 8 | 2026-11-19 | * | 2,6418 | 8,4417 | 39.599 | 1.974 | 396 | 1.440 | 250,3184 | 4,98% | trong mẫu |
| 8 | 2026-11-20 | * | 2,6418 | 8,4417 | 24.887 | 1.178 | 257 | 895 | 106,3558 | 4,73% | ngoài mẫu |
| 8 | 2026-11-23 | * | 2,6418 | 8,4417 | 37.336 | 1.839 | 349 | 1.413 | 251,1462 | 4,93% | trong mẫu |
| 8 | 2026-11-25 | * | 2,6418 | 8,4417 | 36.014 | 1.803 | 379 | 1.330 | 213,4259 | 5,01% | trong mẫu |
| 8 | 2026-11-26 | * | 2,6418 | 8,4417 | 43.136 | 2.128 | 331 | 1.523 | 198,5737 | 4,93% | ngoài mẫu |

- N = số thanh có volume > 0 tối thiểu trong 30 thanh trước một thanh để volume của thanh đó có z (N = 0: không điều kiện, quy tắc cũ). N = 8 đang áp dụng (dòng có dấu *) là [Giả định], chọn từ bảng này; ngưỡng WATCH/ALERT (p95/p99 của |z|) hiệu chỉnh lại cho từng N trên 2026-11-18, 2026-11-19, 2026-11-23, 2026-11-25, nên ngày hiệu chỉnh luôn xấp xỉ 5% (trong mẫu) và chỉ các ngày ngoài mẫu kiểm tra được ngưỡng.
- Cái giá: mã có ít hơn N thanh giao dịch trong 30 thanh gần nhất (chuỗi quá thưa) không có z và không có cảnh báo volume.
- Khối lượng có đuôi dày: |z| lớn không tự nó là lỗi, vì một lần khớp lớn trên chuỗi thưa cho z rất lớn; quy tắc N chỉ loại các cửa sổ quá thưa. z của log(1 + volume) là hướng phát triển, chưa làm.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 11. Phân phối slippage theo sàn, tính theo snapshot (bảng phụ)

Nguồn: Bảng DB: book_snapshot, session_flag, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: bps (điểm cơ bản); lượng tiền bằng VND; tỉ lệ trong [0, 1]

| Ngày | Sàn | Phía | Lượng tiền (VND) | Snapshot đã đánh giá (giờ khớp liên tục) | Snapshot bị bỏ qua (cờ lỗi, thiếu một phía, bắt chéo) | Số snapshot có số liệu | Trung vị (bps) | p90 (bps) | Tỷ lệ không đủ độ sâu 3 mức |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | HOSE | buy | 100.000.000 | 501.056 | 850 | 479.916 | 14,3119 | 28,0147 | 4,22% |
| 2026-11-18 | HOSE | sell | 100.000.000 | 501.056 | 850 | 480.956 | 14,2017 | 26,5199 | 4,01% |
| 2026-11-18 | HOSE | buy | 1.000.000.000 | 501.056 | 850 | 381.666 | 18,4162 | 41,5374 | 23,83% |
| 2026-11-18 | HOSE | sell | 1.000.000.000 | 501.056 | 850 | 410.888 | 18,1488 | 38,5747 | 18,00% |
| 2026-11-18 | HNX | buy | 100.000.000 | 60.911 | 1.619 | 54.802 | 41,4938 | 196,0784 | 10,03% |
| 2026-11-18 | HNX | sell | 100.000.000 | 60.911 | 1.619 | 53.589 | 41,4938 | 196,0784 | 12,02% |
| 2026-11-18 | HNX | buy | 1.000.000.000 | 60.911 | 1.619 | 35.702 | 41,4938 | 196,0784 | 41,39% |
| 2026-11-18 | HNX | sell | 1.000.000.000 | 60.911 | 1.619 | 39.417 | 41,4938 | 182,4581 | 35,29% |
| 2026-11-18 | UPCOM | buy | 100.000.000 | 46.738 | 3.622 | 36.610 | 41,841 | 208,4322 | 21,67% |
| 2026-11-18 | UPCOM | sell | 100.000.000 | 46.738 | 3.622 | 35.603 | 41,841 | 175,4386 | 23,82% |
| 2026-11-18 | UPCOM | buy | 1.000.000.000 | 46.738 | 3.622 | 16.561 | 50,647 | 247,9453 | 64,57% |
| 2026-11-18 | UPCOM | sell | 1.000.000.000 | 46.738 | 3.622 | 17.828 | 41,841 | 141,5756 | 61,86% |
| 2026-11-19 | HOSE | buy | 100.000.000 | 472.837 | 1.680 | 452.199 | 14,9894 | 31,8859 | 4,36% |
| 2026-11-19 | HOSE | sell | 100.000.000 | 472.837 | 1.680 | 451.210 | 14,3266 | 30,2115 | 4,57% |
| 2026-11-19 | HOSE | buy | 1.000.000.000 | 472.837 | 1.680 | 340.185 | 19,1939 | 42,7477 | 28,05% |
| 2026-11-19 | HOSE | sell | 1.000.000.000 | 472.837 | 1.680 | 370.386 | 18,4843 | 40,8163 | 21,67% |
| 2026-11-19 | HNX | buy | 100.000.000 | 61.601 | 1.808 | 55.359 | 41,841 | 196,0784 | 10,13% |
| 2026-11-19 | HNX | sell | 100.000.000 | 61.601 | 1.808 | 53.702 | 41,841 | 196,0784 | 12,82% |
| 2026-11-19 | HNX | buy | 1.000.000.000 | 61.601 | 1.808 | 38.243 | 42,1941 | 160,9445 | 37,92% |
| 2026-11-19 | HNX | sell | 1.000.000.000 | 61.601 | 1.808 | 39.181 | 42,1941 | 123,6213 | 36,40% |
| 2026-11-19 | UPCOM | buy | 100.000.000 | 38.169 | 4.467 | 28.105 | 48,7805 | 278,6015 | 26,37% |
| 2026-11-19 | UPCOM | sell | 100.000.000 | 38.169 | 4.467 | 27.497 | 45,6621 | 232,5581 | 27,96% |
| 2026-11-19 | UPCOM | buy | 1.000.000.000 | 38.169 | 4.467 | 11.804 | 83,062 | 256,4103 | 69,07% |
| 2026-11-19 | UPCOM | sell | 1.000.000.000 | 38.169 | 4.467 | 12.686 | 67,4681 | 212,683 | 66,76% |
| 2026-11-20 | HOSE | buy | 100.000.000 | 317.866 | 1.260 | 302.118 | 15,1745 | 34,7603 | 4,95% |
| 2026-11-20 | HOSE | sell | 100.000.000 | 317.866 | 1.260 | 302.776 | 15,083 | 34,1297 | 4,75% |
| 2026-11-20 | HOSE | buy | 1.000.000.000 | 317.866 | 1.260 | 223.288 | 19,6464 | 44,7389 | 29,75% |
| 2026-11-20 | HOSE | sell | 1.000.000.000 | 317.866 | 1.260 | 240.230 | 19,0476 | 42,888 | 24,42% |
| 2026-11-20 | HNX | buy | 100.000.000 | 45.370 | 1.284 | 40.440 | 42,9185 | 196,0784 | 10,87% |
| 2026-11-20 | HNX | sell | 100.000.000 | 45.370 | 1.284 | 38.794 | 42,9185 | 196,0784 | 14,49% |
| 2026-11-20 | HNX | buy | 1.000.000.000 | 45.370 | 1.284 | 26.872 | 42,9185 | 149,5213 | 40,77% |
| 2026-11-20 | HNX | sell | 1.000.000.000 | 45.370 | 1.284 | 27.678 | 42,9185 | 120,2497 | 38,99% |
| 2026-11-20 | UPCOM | buy | 100.000.000 | 36.468 | 3.835 | 27.019 | 56,5176 | 544,999 | 25,91% |
| 2026-11-20 | UPCOM | sell | 100.000.000 | 36.468 | 3.835 | 26.548 | 57,1429 | 666,6667 | 27,20% |
| 2026-11-20 | UPCOM | buy | 1.000.000.000 | 36.468 | 3.835 | 10.118 | 102,5623 | 490,0669 | 72,26% |
| 2026-11-20 | UPCOM | sell | 1.000.000.000 | 36.468 | 3.835 | 10.658 | 59,8516 | 251,1168 | 70,77% |
| 2026-11-23 | HOSE | buy | 100.000.000 | 422.673 | 804 | 400.304 | 14,3885 | 32,3599 | 5,29% |
| 2026-11-23 | HOSE | sell | 100.000.000 | 422.673 | 804 | 399.808 | 14,3885 | 31,9691 | 5,41% |
| 2026-11-23 | HOSE | buy | 1.000.000.000 | 422.673 | 804 | 306.463 | 19,4932 | 43,654 | 27,49% |
| 2026-11-23 | HOSE | sell | 1.000.000.000 | 422.673 | 804 | 317.688 | 19,047 | 43,0563 | 24,84% |
| 2026-11-23 | HNX | buy | 100.000.000 | 50.026 | 1.618 | 43.647 | 42,9185 | 188,8818 | 12,75% |
| 2026-11-23 | HNX | sell | 100.000.000 | 50.026 | 1.618 | 42.900 | 42,9185 | 194,4784 | 14,24% |
| 2026-11-23 | HNX | buy | 1.000.000.000 | 50.026 | 1.618 | 29.440 | 43,29 | 167,8581 | 41,15% |
| 2026-11-23 | HNX | sell | 1.000.000.000 | 50.026 | 1.618 | 29.252 | 43,6681 | 144,3999 | 41,53% |
| 2026-11-23 | UPCOM | buy | 100.000.000 | 36.719 | 3.775 | 26.545 | 45,7075 | 304,9374 | 27,71% |
| 2026-11-23 | UPCOM | sell | 100.000.000 | 36.719 | 3.775 | 25.834 | 42,1941 | 310,9181 | 29,64% |
| 2026-11-23 | UPCOM | buy | 1.000.000.000 | 36.719 | 3.775 | 9.562 | 43,0027 | 199,9922 | 73,96% |
| 2026-11-23 | UPCOM | sell | 1.000.000.000 | 36.719 | 3.775 | 10.542 | 53,623 | 253,9498 | 71,29% |
| 2026-11-25 | HOSE | buy | 100.000.000 | 361.216 | 868 | 341.655 | 15,2672 | 32,7015 | 5,42% |
| 2026-11-25 | HOSE | sell | 100.000.000 | 361.216 | 868 | 342.066 | 15,4083 | 33,0273 | 5,30% |
| 2026-11-25 | HOSE | buy | 1.000.000.000 | 361.216 | 868 | 261.259 | 19,6464 | 44,0812 | 27,67% |
| 2026-11-25 | HOSE | sell | 1.000.000.000 | 361.216 | 868 | 270.195 | 19,1205 | 43,6804 | 25,20% |
| 2026-11-25 | HNX | buy | 100.000.000 | 50.241 | 1.584 | 43.608 | 42,9185 | 207,4306 | 13,20% |
| 2026-11-25 | HNX | sell | 100.000.000 | 50.241 | 1.584 | 43.425 | 42,9185 | 197,651 | 13,57% |
| 2026-11-25 | HNX | buy | 1.000.000.000 | 50.241 | 1.584 | 30.348 | 43,29 | 175,4386 | 39,60% |
| 2026-11-25 | HNX | sell | 1.000.000.000 | 50.241 | 1.584 | 31.166 | 43,29 | 175,4386 | 37,97% |
| 2026-11-25 | UPCOM | buy | 100.000.000 | 38.333 | 4.612 | 28.413 | 42,5532 | 269,2433 | 25,88% |
| 2026-11-25 | UPCOM | sell | 100.000.000 | 38.333 | 4.612 | 27.539 | 42,5532 | 233,4258 | 28,16% |
| 2026-11-25 | UPCOM | buy | 1.000.000.000 | 38.333 | 4.612 | 12.383 | 55,9599 | 175,4386 | 67,70% |
| 2026-11-25 | UPCOM | sell | 1.000.000.000 | 38.333 | 4.612 | 11.159 | 74,3528 | 157,4113 | 70,89% |
| 2026-11-26 | HOSE | buy | 100.000.000 | 569.633 | 3.464 | 541.112 | 15,7417 | 36,0331 | 5,01% |
| 2026-11-26 | HOSE | sell | 100.000.000 | 569.633 | 3.464 | 540.584 | 15,3139 | 33,2226 | 5,10% |
| 2026-11-26 | HOSE | buy | 1.000.000.000 | 569.633 | 3.464 | 382.672 | 20,7039 | 47,8786 | 32,82% |
| 2026-11-26 | HOSE | sell | 1.000.000.000 | 569.633 | 3.464 | 427.664 | 19,9601 | 44,9886 | 24,92% |
| 2026-11-26 | HNX | buy | 100.000.000 | 70.179 | 2.617 | 63.790 | 45,6621 | 176,0577 | 9,10% |
| 2026-11-26 | HNX | sell | 100.000.000 | 70.179 | 2.617 | 61.884 | 42,1498 | 149,2537 | 11,82% |
| 2026-11-26 | HNX | buy | 1.000.000.000 | 70.179 | 2.617 | 43.240 | 46,5116 | 136,4243 | 38,39% |
| 2026-11-26 | HNX | sell | 1.000.000.000 | 70.179 | 2.617 | 45.488 | 46,5116 | 118,3115 | 35,18% |
| 2026-11-26 | UPCOM | buy | 100.000.000 | 45.383 | 3.561 | 35.214 | 49,5819 | 297,9587 | 22,41% |
| 2026-11-26 | UPCOM | sell | 100.000.000 | 45.383 | 3.561 | 33.628 | 48,7805 | 266,2221 | 25,90% |
| 2026-11-26 | UPCOM | buy | 1.000.000.000 | 45.383 | 3.561 | 13.444 | 90,0901 | 395,5957 | 70,38% |
| 2026-11-26 | UPCOM | sell | 1.000.000.000 | 45.383 | 3.561 | 13.914 | 59,1915 | 178,5714 | 69,34% |

- Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo. Slippage mua = (VWAP - mid) / mid x 10.000, bán = (mid - VWAP) / mid x 10.000, tính bằng điểm cơ bản; VWAP là giá bình quân khi đi qua tối đa 3 mức giá với lượng tiền cho trước (docs/design.md mục 14). Đơn vị khối lượng của sổ giá là cổ phiếu, kết luận từ đối chiếu dữ liệu, là [Giả định] vì tài liệu SSI không nêu.
- Khác biệt giữa hai bảng: bảng 11 tính theo snapshot (mã sôi động có nhiều snapshot hơn nên số trung vị nghiêng về mã sôi động và tỷ lệ không đủ độ sâu trông nhẹ hơn), bảng 12 tính theo mã (mỗi mã một trọng số, là số chính theo giả định của docs/design.md mục 14). Bảng 11 là bảng phụ.
- Trung vị và p90 chỉ tính trên các snapshot có số liệu (đủ độ sâu); tỷ lệ không đủ độ sâu tính trên các snapshot đã đánh giá (đủ hai phía, không cờ lỗi). Mỗi snapshot là một lần thay đổi của sổ (khung trùng không được lưu).
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.

## 12. Phân phối slippage theo mã, mỗi mã một trọng số (số chính)

Nguồn: Bảng DB: book_snapshot, session_flag, symbol_board. Ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26.

Đơn vị: bps (điểm cơ bản); lượng tiền bằng VND; tỉ lệ trong [0, 1]

| Ngày | Sàn | Phía | Lượng tiền (VND) | Số mã đã đánh giá | Số mã có số liệu | Tỷ lệ mã không đủ độ sâu 3 mức | Trung vị của trung vị theo mã (bps) | p90 của trung vị theo mã (bps) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-18 | HOSE | buy | 100.000.000 | 391 | 295 | 24,55% | 34,106 | 230,5603 |
| 2026-11-18 | HOSE | sell | 100.000.000 | 391 | 265 | 32,23% | 26,1815 | 145,9421 |
| 2026-11-18 | HOSE | buy | 1.000.000.000 | 391 | 129 | 67,01% | 24,6914 | 69,0988 |
| 2026-11-18 | HOSE | sell | 1.000.000.000 | 391 | 131 | 66,50% | 23,0516 | 57,7492 |
| 2026-11-18 | HNX | buy | 100.000.000 | 237 | 130 | 45,15% | 167,0042 | 618,2329 |
| 2026-11-18 | HNX | sell | 100.000.000 | 237 | 109 | 54,01% | 178,1109 | 490,3743 |
| 2026-11-18 | HNX | buy | 1.000.000.000 | 237 | 28 | 88,19% | 130,3427 | 374,0052 |
| 2026-11-18 | HNX | sell | 1.000.000.000 | 237 | 23 | 90,30% | 84,685 | 355,6317 |
| 2026-11-18 | UPCOM | buy | 100.000.000 | 437 | 174 | 60,18% | 204,9261 | 1.008,4716 |
| 2026-11-18 | UPCOM | sell | 100.000.000 | 437 | 134 | 69,34% | 150,5107 | 948,4872 |
| 2026-11-18 | UPCOM | buy | 1.000.000.000 | 437 | 37 | 91,53% | 138,4572 | 534,7172 |
| 2026-11-18 | UPCOM | sell | 1.000.000.000 | 437 | 36 | 91,76% | 91,1968 | 379,5577 |
| 2026-11-19 | HOSE | buy | 100.000.000 | 384 | 288 | 25,00% | 33,5344 | 244,1312 |
| 2026-11-19 | HOSE | sell | 100.000.000 | 384 | 251 | 34,64% | 27,3973 | 166,0598 |
| 2026-11-19 | HOSE | buy | 1.000.000.000 | 384 | 124 | 67,71% | 26,9729 | 65,0484 |
| 2026-11-19 | HOSE | sell | 1.000.000.000 | 384 | 131 | 65,89% | 23,9237 | 58,8976 |
| 2026-11-19 | HNX | buy | 100.000.000 | 226 | 122 | 46,02% | 186,2009 | 475,1408 |
| 2026-11-19 | HNX | sell | 100.000.000 | 226 | 111 | 50,88% | 191,0993 | 508,4503 |
| 2026-11-19 | HNX | buy | 1.000.000.000 | 226 | 24 | 89,38% | 83,8619 | 707,9941 |
| 2026-11-19 | HNX | sell | 1.000.000.000 | 226 | 24 | 89,38% | 88,3106 | 331,5273 |
| 2026-11-19 | UPCOM | buy | 100.000.000 | 428 | 169 | 60,51% | 242,4682 | 1.183,4359 |
| 2026-11-19 | UPCOM | sell | 100.000.000 | 428 | 123 | 71,26% | 159,7931 | 677,6042 |
| 2026-11-19 | UPCOM | buy | 1.000.000.000 | 428 | 37 | 91,36% | 146,4255 | 640,6097 |
| 2026-11-19 | UPCOM | sell | 1.000.000.000 | 428 | 36 | 91,59% | 107,5115 | 463,6621 |
| 2026-11-20 | HOSE | buy | 100.000.000 | 375 | 283 | 24,53% | 37,22 | 188,3154 |
| 2026-11-20 | HOSE | sell | 100.000.000 | 375 | 254 | 32,27% | 31,6901 | 178,1487 |
| 2026-11-20 | HOSE | buy | 1.000.000.000 | 375 | 118 | 68,53% | 32,2268 | 71,0225 |
| 2026-11-20 | HOSE | sell | 1.000.000.000 | 375 | 121 | 67,73% | 26,3745 | 66,8727 |
| 2026-11-20 | HNX | buy | 100.000.000 | 229 | 116 | 49,34% | 191,4957 | 678,8389 |
| 2026-11-20 | HNX | sell | 100.000.000 | 229 | 107 | 53,28% | 216,2026 | 547,8499 |
| 2026-11-20 | HNX | buy | 1.000.000.000 | 229 | 25 | 89,08% | 128,3921 | 750,5241 |
| 2026-11-20 | HNX | sell | 1.000.000.000 | 229 | 24 | 89,52% | 95,7854 | 423,4905 |
| 2026-11-20 | UPCOM | buy | 100.000.000 | 479 | 191 | 60,13% | 322,5806 | 1.416,309 |
| 2026-11-20 | UPCOM | sell | 100.000.000 | 479 | 142 | 70,35% | 190,4047 | 1.235,7816 |
| 2026-11-20 | UPCOM | buy | 1.000.000.000 | 479 | 33 | 93,11% | 219,3957 | 1.256,9889 |
| 2026-11-20 | UPCOM | sell | 1.000.000.000 | 479 | 33 | 93,11% | 103,0856 | 530,2365 |
| 2026-11-23 | HOSE | buy | 100.000.000 | 382 | 281 | 26,44% | 34,1297 | 233,2621 |
| 2026-11-23 | HOSE | sell | 100.000.000 | 382 | 251 | 34,29% | 29,339 | 172,0899 |
| 2026-11-23 | HOSE | buy | 1.000.000.000 | 382 | 125 | 67,28% | 26,7815 | 66,5009 |
| 2026-11-23 | HOSE | sell | 1.000.000.000 | 382 | 120 | 68,59% | 24,6057 | 59,0637 |
| 2026-11-23 | HNX | buy | 100.000.000 | 227 | 122 | 46,26% | 238,4785 | 581,6678 |
| 2026-11-23 | HNX | sell | 100.000.000 | 227 | 103 | 54,63% | 182,9455 | 515,4346 |
| 2026-11-23 | HNX | buy | 1.000.000.000 | 227 | 27 | 88,11% | 99,4219 | 622,8577 |
| 2026-11-23 | HNX | sell | 1.000.000.000 | 227 | 25 | 88,99% | 95,1937 | 513,4686 |
| 2026-11-23 | UPCOM | buy | 100.000.000 | 428 | 152 | 64,49% | 238,2376 | 1.341,7529 |
| 2026-11-23 | UPCOM | sell | 100.000.000 | 428 | 125 | 70,79% | 181,1594 | 857,2112 |
| 2026-11-23 | UPCOM | buy | 1.000.000.000 | 428 | 30 | 92,99% | 117,8404 | 787,7438 |
| 2026-11-23 | UPCOM | sell | 1.000.000.000 | 428 | 27 | 93,69% | 123,4643 | 398,5189 |
| 2026-11-25 | HOSE | buy | 100.000.000 | 388 | 277 | 28,61% | 32,0873 | 240,2586 |
| 2026-11-25 | HOSE | sell | 100.000.000 | 388 | 253 | 34,79% | 27,1924 | 162,405 |
| 2026-11-25 | HOSE | buy | 1.000.000.000 | 388 | 119 | 69,33% | 27,2951 | 71,9768 |
| 2026-11-25 | HOSE | sell | 1.000.000.000 | 388 | 130 | 66,49% | 25,0927 | 57,6685 |
| 2026-11-25 | HNX | buy | 100.000.000 | 228 | 134 | 41,23% | 181,8182 | 576,4299 |
| 2026-11-25 | HNX | sell | 100.000.000 | 228 | 103 | 54,82% | 189,8588 | 453,2395 |
| 2026-11-25 | HNX | buy | 1.000.000.000 | 228 | 30 | 86,84% | 102,093 | 546,0642 |
| 2026-11-25 | HNX | sell | 1.000.000.000 | 228 | 23 | 89,91% | 108,3719 | 462,585 |
| 2026-11-25 | UPCOM | buy | 100.000.000 | 433 | 176 | 59,35% | 270,4085 | 1.136,4588 |
| 2026-11-25 | UPCOM | sell | 100.000.000 | 433 | 131 | 69,75% | 172,1833 | 1.019,2154 |
| 2026-11-25 | UPCOM | buy | 1.000.000.000 | 433 | 33 | 92,38% | 108,5633 | 434,2617 |
| 2026-11-25 | UPCOM | sell | 1.000.000.000 | 433 | 28 | 93,53% | 104,3458 | 447,6777 |
| 2026-11-26 | HOSE | buy | 100.000.000 | 390 | 286 | 26,67% | 37,5649 | 227,2711 |
| 2026-11-26 | HOSE | sell | 100.000.000 | 390 | 262 | 32,82% | 31,4445 | 192,1809 |
| 2026-11-26 | HOSE | buy | 1.000.000.000 | 390 | 135 | 65,38% | 31,0972 | 79,5042 |
| 2026-11-26 | HOSE | sell | 1.000.000.000 | 390 | 130 | 66,67% | 26,2643 | 54,1658 |
| 2026-11-26 | HNX | buy | 100.000.000 | 231 | 126 | 45,45% | 203,6729 | 535,8696 |
| 2026-11-26 | HNX | sell | 100.000.000 | 231 | 106 | 54,11% | 194,2841 | 481,9977 |
| 2026-11-26 | HNX | buy | 1.000.000.000 | 231 | 29 | 87,45% | 118,9594 | 507,6256 |
| 2026-11-26 | HNX | sell | 1.000.000.000 | 231 | 25 | 89,18% | 91,2741 | 519,9257 |
| 2026-11-26 | UPCOM | buy | 100.000.000 | 422 | 164 | 61,14% | 244,2427 | 1.079,0217 |
| 2026-11-26 | UPCOM | sell | 100.000.000 | 422 | 122 | 71,09% | 187,0265 | 1.045,1059 |
| 2026-11-26 | UPCOM | buy | 1.000.000.000 | 422 | 32 | 92,42% | 179,4103 | 726,9561 |
| 2026-11-26 | UPCOM | sell | 1.000.000.000 | 422 | 22 | 94,79% | 95,4596 | 416,1894 |

- Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo. Slippage mua = (VWAP - mid) / mid x 10.000, bán = (mid - VWAP) / mid x 10.000, tính bằng điểm cơ bản; VWAP là giá bình quân khi đi qua tối đa 3 mức giá với lượng tiền cho trước (docs/design.md mục 14). Đơn vị khối lượng của sổ giá là cổ phiếu, kết luận từ đối chiếu dữ liệu, là [Giả định] vì tài liệu SSI không nêu.
- Khác biệt giữa hai bảng: bảng 11 tính theo snapshot (mã sôi động có nhiều snapshot hơn nên số trung vị nghiêng về mã sôi động và tỷ lệ không đủ độ sâu trông nhẹ hơn), bảng 12 tính theo mã (mỗi mã một trọng số, là số chính theo giả định của docs/design.md mục 14).
- Mã không đủ độ sâu = mã không có snapshot nào đủ độ sâu 3 mức cho lượng tiền đó trong giờ khớp liên tục (mã chỉ có snapshot bị cờ lỗi hoặc thiếu một phía thì không được đánh giá). Trung vị và p90 tính trên trung vị slippage của từng mã có số liệu.
- Phiên 2026-11-20 có gián đoạn (mất kết nối 13:35-14:18; không có snapshot nào của cả thị trường 13:00-14:17 (78 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
- Phiên 2026-11-25 có gián đoạn (không có snapshot nào của cả thị trường 13:00-13:00 (1 phút)): dữ liệu trong khoảng này không có, không được điền bù; không dùng để so sánh giữa các ngày.
