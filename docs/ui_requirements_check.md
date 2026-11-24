# Rà soát giao diện theo mục 6 của đề (24/11/2026)

Giao diện ở nhánh `ui-light`, chạy từ worktree `D:\GPM1_CK_ui`, đọc DB chính ở chế độ chỉ đọc. Ảnh ở `reports/ui_compare/` (`v5_*`).

## 1. Mục tối thiểu của đề và vị trí trên giao diện

| Mục của đề | Vị trí trên giao diện | Kết quả |
|---|---|---|
| Tên, mục tiêu, đối tượng | Khối đầu mọi trang (`ll-appheader`): "Liquidity Lens", dòng Mục tiêu, dòng Đối tượng; chi tiết thêm ở trang "Phương pháp & giới hạn" | Đạt |
| Giờ cập nhật và trạng thái kết nối | Dải màu hồng trên cùng: chip phiên + trạng thái (Đang nhận dữ liệu / Mất kết nối / collector dừng / Nghỉ trưa / Ngoài giờ giao dịch / Ngày nghỉ lễ) và chip "Cập nhật gần nhất" (giờ khung cuối) | Đạt (trạng thái suy ra từ dữ liệu, có ghi chú) |
| Ít nhất 3 chỉ số tổng hợp | Hàng 4 thẻ KPI trang Xếp hạng (GTGD khớp, mã có cảnh báo, khối lượng khớp liên tục, spread trung vị); 4 thẻ ở trang Chi tiết mã và trang Cảnh báo; thẻ chế độ phát lại | Đạt |
| Ít nhất 2 biểu đồ | Trang Xếp hạng: top 20 theo tiêu chí đang chọn và spread-độ sâu; trang Chi tiết mã: chuỗi 3 phần (spread, OBI3, khối lượng, có đánh dấu WATCH/ALERT) và sổ lệnh 3 mức; trang Cảnh báo: số đợt theo khung 30 phút | Đạt |
| Bộ lọc | Khung "Bộ lọc thanh khoản đa tầng" (sàn, bộ lọc nhanh, hướng OBI3, slippage, khung giờ, sắp xếp, số dòng, GTGD tối thiểu); thanh bên (ngày, mã); trang Cảnh báo (chỉ số, theo đợt hoặc từng cảnh báo) | Đạt |
| Khu phân tích, cảnh báo, xếp hạng | Bảng xếp hạng + thẻ "Đợt cảnh báo nổi bật" ở cột phải; trang Cảnh báo; trang Chi tiết mã; trang Kiểm chứng dữ liệu | Đạt |
| Ghi chú phương pháp và giới hạn | Trang "Phương pháp & giới hạn" (công thức, z-score, ngưỡng, giới hạn đã biết, các câu đối chiếu tính từ DB); chú thích ngay dưới bảng (slippage, thứ tự, GTGD); chip "ngưỡng tạm thời"; dòng cuối mọi trang | Đạt |
| Xử lý không có dữ liệu hoặc lỗi | Đường dẫn DB sai: thông báo lỗi, không hiện số; DB chưa có chỉ số: hướng dẫn chạy `materialize`; ngày có đoạn gián đoạn: banner cảnh báo; bộ lọc ra danh sách rỗng: thông báo; ngày nghỉ lễ: trạng thái nghỉ lễ; DB mẫu: banner "dữ liệu mẫu trích" | Đạt (đã sửa ngày nghỉ lễ, xem mục 2) |

## 2. Các trạng thái đã thử và chụp

| Trạng thái | Ảnh | Kết quả |
|---|---|---|
| Đường dẫn DB sai (`D:\khong_co_file\sai_duong_dan.db`, nhập ở thanh bên) | `v5_state_bad_db.png` | Hiện "Không mở được cơ sở dữ liệu: database file not found: ... Kiểm tra đường dẫn ở thanh bên (hoặc biến môi trường LL_DB_PATH). Không có số liệu nào được hiển thị." Không có bảng, không có số giả. Đạt |
| Ngày 24/11/2026 (nghỉ lễ) | `v5_state_holiday_before.png` (trước), `v5_state_holiday_after.png` (sau) | Đo trên DB chính lúc 09:39 ngày 24/11: DB có 2 COLLECTOR_START, 14 CONNECT, 12 RECONNECT_WAIT, 4 SILENCE_WARNING, 12 SILENCE_RECONNECT, 2 SESSION_SUMMARY; 0 khung, 0 tick, 0 snapshot, 0 thanh phút. **Ngày này không có trong danh sách "Ngày"** (chỉ có 23/11, 20/11, 19/11, 18/11) vì danh sách lấy từ `metrics_1m`. **Trước khi sửa, dải trạng thái báo nhầm "Mất kết nối / collector dừng"** (đang trong giờ giao dịch mà khung cuối là 23/11 15:00): đó là báo nhầm sự cố. Banner gián đoạn theo ngày (mất dữ liệu) không hiện vì không chọn được ngày này. **Đã sửa ở tầng hiển thị**: `config.MARKET_HOLIDAYS` (24/11/2026, Ngày Văn hóa Việt Nam, theo chủ dự án) + `view_logic.market_phase` trả "holiday"; trạng thái nay là "Ngày nghỉ lễ, thị trường không giao dịch", chi tiết ghi rõ "không phải sự cố" và nêu collector vẫn có thể ghi sự kiện kết nối. Không đổi truy vấn, công thức hay dữ liệu. Ngày lễ nào chưa có trong danh sách vẫn bị coi là ngày giao dịch |
| Bộ lọc cho danh sách rỗng ("GTGD tối thiểu" = 100000 tỷ) | `v5_state_empty_filter.png` | "Không có mã nào khớp bộ lọc nhanh hoặc bộ lọc đã chọn. Chọn 'Tất cả', hạ GTGD tối thiểu hoặc đổi sàn, khung giờ." Không vỡ bố cục. Đạt |
| Ngày 20/11/2026 (mất dữ liệu 13:00–14:18) | `v5_state_gap_20_11.png` | Banner vàng: "Ngày 20/11/2026 có khoảng mất dữ liệu: không có snapshot nào của cả thị trường từ 13:00 đến 14:17 (78 phút); collector mất kết nối từ 13:35 đến 14:18 ...". Đúng sự thật (sự cố đã ghi ở design.md mục 12). Đạt |

Các màn hình chính: `v5_app_view.png`, `v5_app_tall.png`, `v5_detail.png`, `v5_alerts.png`, `v5_validation.png`, `v5_replay.png`, `v5_hover.png`, bản bật reduced-motion `v5_reduced_motion.png`; ảnh của vòng trước giữ ở `v5_prev_round_*.png`. Hiệu ứng: `v5_motion_*.gif`, `v5_motion_reduced.png`.

## 3. Rà soát chữ trên giao diện

Quét mọi chuỗi trong `app/*.py` (test `tests/test_style_round2.py`) và đọc lại các chỗ hiển thị:
- Không có câu nào đọc như tín hiệu mua/bán, dự báo giá hay bằng chứng thao túng: mọi câu có "dự báo", "khuyến nghị" hoặc "thao túng" đều phủ định ("không dự báo giá", "không phải khuyến nghị đầu tư", "không kết luận về nguyên nhân").
- **Đã sửa (test viết trước, thấy FAIL):**
  1. Bộ lọc OBI3 "Áp lực mua > +0.3" / "Áp lực bán < -0.3" đọc như áp lực giao dịch → "Sổ nghiêng về bên mua (OBI3 > +0,3)" và "Sổ nghiêng về bên bán (OBI3 < -0,3)" (chỉ mô tả phía nào có nhiều khối lượng hơn ở 3 mức).
  2. Chú thích dưới bảng xếp hạng còn mô tả cách cũ ("slippage mua 100 triệu tăng dần ... lấy ở snapshot cuối cùng của khung giờ") trong khi bảng đã đổi sang trung vị slippage mua 1 tỷ theo từng phút: đã viết lại cho đúng cách tính hiện tại.
  3. Nhãn ngưỡng: banner trang Cảnh báo nay ghi "ngưỡng tạm thời, hiệu chỉnh trong mẫu, cho đến khi hiệu chỉnh chính thức" và trang Phương pháp ghi hiệu chỉnh chính thức dự kiến sau phiên 24/11 (18, 19, 23, 24/11) và đánh giá ngoài mẫu từ 25/11.
  4. Ô lọc slippage có chú giải "ước lượng từ sổ 3 mức, không phải giá khớp thực tế, không phải dự báo".
- Slippage luôn đi kèm câu "ước lượng ... 3 mức giá tốt nhất của sổ lệnh" (cột bảng xếp hạng, bảng chi tiết mã, trang Phương pháp).

## 4. Khung "Chất lượng dữ liệu"

Đã có: trang **Kiểm chứng dữ liệu** (làm ở Task 5, `analytics/validation_report.py`, `scripts/run_validation.py`, đọc `docs/validation/`): khoảng đứt kết nối theo ngày (mất kết nối), độ phủ theo phiên và sàn và theo mã, chất lượng snapshot (thiếu một phía, sổ chéo, snapshot dư), đối chiếu khối lượng với securitiesSummary (15 mã mỗi ngày, ghi rõ giới hạn), tính nguyên spread_ticks, so sánh z-score, tóm tắt kiểm thử.
Chưa có trên trang: bảng "đoạn thiếu snapshot" của cả thị trường theo phút (hàm `gap_report.missing_snapshot_runs` đã có; chỉ cần đưa vào `run_all` và thêm một bảng ở trang). Ước lượng: khoảng nửa ngày làm kèm test. Chưa làm.
