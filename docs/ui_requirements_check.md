# Rà soát giao diện theo mục 6 của đề

Kiểm trên nhánh `main` với dữ liệu thu đến phiên 26/11: dashboard chạy tại máy (`--server.address localhost`), trình duyệt tự động (Edge, không giao diện) đọc trang. Hai cơ sở dữ liệu, đều chỉ đọc:

- **DB mẫu** `data_sample/liquidity_lens_sample.db` (40 mã, 18-19/11) cho 8 mục dưới đây.
- **DB đầy đủ không kèm `raw_message`** cho ghi chú gián đoạn 20/11, thanh trạng thái và các câu đối chiếu.

Ảnh 5 trang trên DB mẫu: `docs/ui-screenshots/` (`01_ranking.png` đến `05_methods.png`, mỗi ảnh có nhãn ở chân ảnh; trang Kiểm chứng và một phần trang Phương pháp hiện số của dữ liệu đầy đủ, nhãn ghi rõ).

## 1. Mục tối thiểu của đề và kết quả

| # | Mục của đề | Vị trí trên giao diện | Kết quả |
|---|---|---|---|
| 1 | Tên, mục tiêu, đối tượng | Khối đầu mọi trang: "Liquidity Lens", dòng Mục tiêu, dòng Đối tượng; lặp lại ở trang "Phương pháp & giới hạn" | Đạt, cả 5 trang |
| 2 | Giờ cập nhật và trạng thái kết nối | Dải trên cùng: phiên + trạng thái và "Cập nhật gần nhất". DB đang thu: Đang nhận dữ liệu / Mất kết nối / collector dừng / Nghỉ trưa / Ngoài giờ / Ngày nghỉ lễ. DB không có khung thô: "Dữ liệu lịch sử" hoặc "không có luồng trực tiếp" | Đạt (trạng thái suy ra từ dữ liệu, có ghi chú) |
| 3 | Ít nhất 3 chỉ số tổng hợp | 4 thẻ ở trang Xếp hạng, 4 ở Chi tiết mã, 4 ở Cảnh báo | Đạt |
| 4 | Ít nhất 2 biểu đồ | Xếp hạng 2, Chi tiết mã 2, Cảnh báo 1 | Đạt |
| 5 | Bộ lọc | Khung lọc trang Xếp hạng (sàn, bộ lọc nhanh, hướng OBI3, slippage, khung giờ, sắp xếp, số dòng, GTGD tối thiểu); thanh bên (ngày, mã); trang Cảnh báo (chỉ số, theo đợt hoặc từng cảnh báo) | Đạt |
| 6 | Khu phân tích, cảnh báo, xếp hạng | Bảng xếp hạng + thẻ "Đợt cảnh báo nổi bật"; trang Cảnh báo; Chi tiết mã; Kiểm chứng dữ liệu | Đạt |
| 7 | Ghi chú phương pháp và giới hạn | Trang "Phương pháp & giới hạn" (công thức, z-score, ngưỡng, giới hạn, đối chiếu khối lượng tính từ DB, đánh giá ngoài mẫu đọc từ bảng 13 và 05); chú thích dưới bảng (slippage, thứ tự, GTGD); nhãn ngưỡng; dòng cuối mọi trang | Đạt |
| 8 | Xử lý không có dữ liệu hoặc lỗi | Xem mục 2 | Đạt |

## 2. Các trạng thái đã thử

| Trạng thái | Kết quả |
|---|---|
| Đường dẫn DB sai, nhập ở thanh bên | "Không mở được cơ sở dữ liệu: ... Không có số liệu nào được hiển thị." Không có bảng. Đạt |
| Bộ lọc ra danh sách rỗng ("GTGD tối thiểu" = 100000 tỷ) | "Không có mã nào khớp bộ lọc nhanh hoặc bộ lọc đã chọn..." Đạt |
| DB mẫu | Nhãn "Đang xem dữ liệu mẫu trích..."; trạng thái "DB mẫu: không có luồng trực tiếp"; "Cập nhật gần nhất" là giờ nhận mới nhất trong tick và snapshot. Đạt |
| DB đầy đủ không kèm `raw_message` | "Dữ liệu lịch sử · phiên ..." kèm giờ nhận mới nhất của cả DB; không báo "chưa có dữ liệu". 5 trang không lỗi. Đạt |
| Ngày 20/11 (mất dữ liệu) | Ghi chú "Ngày 20/11/2026 có khoảng mất dữ liệu..." Đạt |
| Đối chiếu khối lượng (Phương pháp, Kiểm chứng) | Các phiên lệch ghi số mã lệch bằng khoảng hụt `total_vol` đo được. Đạt |
| Bảng so sánh z-score | Chú thích ghi bảng tính trên các phiên nào, đọc từ chính bảng. Đạt |
| DB rỗng; DB có dữ liệu thu nhưng chưa có chỉ số; ngày nghỉ lễ 24/11 | Kiểm bằng test (`tests/test_status_without_raw.py`, `tests/test_step1_display.py`, `tests/test_task4.py`), không kiểm lại trên trình duyệt |

## 3. Rà soát chữ trên giao diện

Test `tests/test_style_round2.py` quét chuỗi trong `app/*.py`.

- Không viết OBI hay z-score như tín hiệu mua bán, dự báo giá hay bằng chứng thao túng; các câu có "dự báo", "khuyến nghị", "thao túng" đều phủ định.
- Bộ lọc OBI3 mô tả phía nào của sổ có nhiều khối lượng hơn ("Sổ nghiêng về bên mua / bên bán").
- Nhãn ngưỡng: "ngưỡng p95/p99 hiệu chỉnh trên N phiên" khi đủ số phiên, "ngưỡng tạm thời" khi ít hơn (DB mẫu). Ngưỡng chính thức hiệu chỉnh trên 18, 19, 23 và 25/11; trang ghi đánh giá ngoài mẫu mới có 1 phiên (26/11), chưa đủ để kết luận.
- Slippage luôn đi kèm câu ước lượng từ 3 mức giá tốt nhất, không phải giá khớp thực tế.

## 4. Khung "Chất lượng dữ liệu"

Trang **Kiểm chứng dữ liệu** (đọc `docs/validation/`): khoảng đứt kết nối, độ phủ theo phiên, sàn và mã, chất lượng snapshot, đối chiếu khối lượng với `securitiesSummary` (15 mã mỗi ngày), khoảng hụt `total_vol`, tính nguyên `spread_ticks`, so sánh z-score, tóm tắt kiểm thử.

Chưa có trên trang: bảng "đoạn thiếu snapshot" của cả thị trường theo phút (hàm `gap_report.missing_snapshot_runs` đã có, chưa đưa vào trang).
