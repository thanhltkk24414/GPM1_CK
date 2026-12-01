# Kiểm chứng dữ liệu (Liquidity Lens)

Từ `liquidity_lens_copy.db`; các ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-25, 2026-11-26. Mọi bảng chỉ đọc từ cơ sở dữ liệu thu được; dữ liệu mẫu trong `tests/fixtures/` không được dùng ở đây.

## 1. Độ phủ theo phút
Độ phủ = số thanh phút có snapshot dùng được / số phút khớp liên tục của sàn (HOSE 225, HNX 240, UPCOM 270 phút); chỉ tính mã có ít nhất một thanh. **Độ phủ thấp ở phần lớn mã không phải mất dữ liệu:** thanh phút chỉ có khi sổ lệnh đổi trong phút (không điền tiếp), nên mã ít giao dịch có ít thanh; độ phủ đo mức hoạt động của sổ lệnh. Dữ liệu bị mất được ghi ở cột Ghi chú và bảng khoảng đứt kết nối.

| Ngày | Sàn | Số mã có thanh | Số mã trong symbol_board | Độ phủ trung bình (%) | Độ phủ trung vị (%) | Số mã độ phủ dưới 50% | Ghi chú |
|---|---|---|---|---|---|---|---|
| 2026-11-18 | HNX | 280 | 299 | 17.46 | 7.5 | 252 | — |
| 2026-11-18 | HOSE | 405 | 410 | 45.57 | 30.67 | 240 | — |
| 2026-11-18 | UPCOM | 611 | 808 | 9.24 | 2.59 | 578 | — |
| 2026-11-19 | HNX | 276 | 299 | 17.5 | 6.67 | 245 | — |
| 2026-11-19 | HOSE | 405 | 410 | 45.39 | 29.78 | 239 | — |
| 2026-11-19 | UPCOM | 608 | 808 | 8.99 | 2.59 | 578 | — |
| 2026-11-20 | HNX | 281 | 299 | 11.81 | 4.58 | 264 | mất dữ liệu 13:00–14:18 |
| 2026-11-20 | HOSE | 402 | 410 | 29.49 | 20.89 | 278 | mất dữ liệu 13:00–14:18 |
| 2026-11-20 | UPCOM | 697 | 808 | 6.79 | 2.22 | 678 | mất dữ liệu 13:00–14:18 |
| 2026-11-23 | HNX | 276 | 299 | 16.49 | 5.83 | 249 | — |
| 2026-11-23 | HOSE | 407 | 410 | 43.78 | 28.89 | 252 | — |
| 2026-11-23 | UPCOM | 608 | 808 | 8.56 | 2.59 | 581 | — |
| 2026-11-25 | HNX | 276 | 299 | 16.45 | 6.46 | 249 | — |
| 2026-11-25 | HOSE | 406 | 410 | 42.84 | 28.44 | 246 | — |
| 2026-11-25 | UPCOM | 606 | 808 | 8.54 | 2.59 | 579 | — |
| 2026-11-26 | HNX | 275 | 299 | 18.29 | 6.25 | 239 | — |
| 2026-11-26 | HOSE | 406 | 410 | 47.49 | 34.22 | 234 | — |
| 2026-11-26 | UPCOM | 603 | 808 | 9.56 | 2.59 | 569 | — |

### Khoảng đứt kết nối

| Ngày | Bắt đầu | Kết thúc | Số giây | Giây mất trong giờ giao dịch | Nguyên nhân |
|---|---|---|---|---|---|
| 2026-11-18 | 08:48:50 | 08:48:56 | 6 | 0 | collector_stopped |
| 2026-11-18 | 11:41:38 | 12:27:06 | 2727 | 0 | collector_stopped |
| 2026-11-18 | 15:45:48 | 15:45:51 | 3 | 0 | disconnect |
| 2026-11-19 | 11:46:11 | 12:50:34 | 3863 | 0 | collector_stopped |
| 2026-11-20 | 11:44:30 | 12:37:03 | 3152 | 0 | collector_stopped |
| 2026-11-20 | 13:35:32 | 14:18:01 | 2549 | 2549 | disconnect |
| 2026-11-23 | 11:33:19 | 12:53:18 | 4799 | 0 | collector_stopped |
| 2026-11-25 | 11:36:49 | 12:39:33 | 3765 | 0 | collector_stopped |
| 2026-11-26 | 11:44:14 | 12:57:26 | 4393 | 0 | collector_stopped |

## 2. Chất lượng dữ liệu

| Ngày | Snapshot | EMPTY_BID (thiếu phía mua) | EMPTY_ASK (thiếu phía bán) | CROSSED (sổ chéo) | BID_ORDER | ASK_ORDER | OUT_OF_BAND | OFF_TICK | BAD_QTY | Khung quote lặp không lưu | Cặp (mã, thời điểm) có nhiều snapshot (bình thường: timestamp theo giây) | Snapshot dư, trùng hệt mọi mức giá | Bản ghi trade trùng hệt | Trade có giá hoặc KL <= 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | 656562 | 4444 | 3474 | 0 | 0 | 0 | 0 | 0 | 0 | 196864 | 103931 | 8834 | 0 | 0 |
| 2026-11-19 | 615499 | 7108 | 2888 | 0 | 0 | 0 | 0 | 0 | 0 | 194986 | 93759 | 7806 | 0 | 0 |
| 2026-11-20 | 447620 | 5903 | 2658 | 0 | 0 | 0 | 0 | 0 | 0 | 147871 | 69744 | 6776 | 0 | 0 |
| 2026-11-23 | 548139 | 4657 | 3392 | 0 | 0 | 0 | 0 | 0 | 0 | 189264 | 80786 | 6930 | 0 | 0 |
| 2026-11-25 | 499603 | 6061 | 3913 | 0 | 0 | 0 | 0 | 0 | 0 | 164788 | 71400 | 7251 | 0 | 0 |
| 2026-11-26 | 746895 | 9457 | 3237 | 0 | 0 | 0 | 0 | 0 | 0 | 218311 | 124102 | 8859 | 0 | 0 |

## 3. Đối chiếu khối lượng với securitiesSummary
**Giới hạn:** chỉ 15 mã mỗi ngày (5 mã có giá trị khớp cao nhất mỗi sàn) được đối chiếu, nên kết quả không nói gì về các mã còn lại.

| Ngày | Số mã khớp | Số mã đối chiếu | Ghi chú |
|---|---|---|---|
| 2026-11-18 | 15 | 15 | — |
| 2026-11-19 | 15 | 15 | — |
| 2026-11-20 | 0 | 15 | mất dữ liệu 13:00–14:18 |
| 2026-11-23 | 15 | 15 | — |
| 2026-11-25 | 0 | 15 | — |
| 2026-11-26 | 14 | 15 | — |

### Chênh lệch theo mã

| Ngày | Mã | Sàn | KL websocket (cp) | totalMatch (cp) | Chênh lệch (cp) | Chênh lệch (%) | Khớp đúng | Ghi chú |
|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | ACV | UPCOM | 482100 | 482100 | 0 | 0 | True | — |
| 2026-11-18 | CEO | HNX | 5725200 | 5725200 | 0 | 0 | True | — |
| 2026-11-18 | FPT | HOSE | 16204800 | 16204800 | 0 | 0 | True | — |
| 2026-11-18 | HPG | HOSE | 21967200 | 21967200 | 0 | 0 | True | — |
| 2026-11-18 | IDC | HNX | 914600 | 914600 | 0 | 0 | True | — |
| 2026-11-18 | MBS | HNX | 3754000 | 3754000 | 0 | 0 | True | — |
| 2026-11-18 | MSR | UPCOM | 2596000 | 2596000 | 0 | 0 | True | — |
| 2026-11-18 | PHP | UPCOM | 533900 | 533900 | 0 | 0 | True | — |
| 2026-11-18 | PVS | HNX | 4019900 | 4019900 | 0 | 0 | True | — |
| 2026-11-18 | SHS | HNX | 7991500 | 7991500 | 0 | 0 | True | — |
| 2026-11-18 | VCB | HOSE | 8194000 | 8194000 | 0 | 0 | True | — |
| 2026-11-18 | VCP | UPCOM | 407800 | 407800 | 0 | 0 | True | — |
| 2026-11-18 | VGI | UPCOM | 293000 | 293000 | 0 | 0 | True | — |
| 2026-11-18 | VIC | HOSE | 1799100 | 1799100 | 0 | 0 | True | — |
| 2026-11-18 | VIX | HOSE | 29169100 | 29169100 | 0 | 0 | True | — |
| 2026-11-19 | ACV | UPCOM | 436400 | 436400 | 0 | 0 | True | — |
| 2026-11-19 | CEO | HNX | 5234600 | 5234600 | 0 | 0 | True | — |
| 2026-11-19 | FPT | HOSE | 18437700 | 18437700 | 0 | 0 | True | — |
| 2026-11-19 | HNG | UPCOM | 2429300 | 2429300 | 0 | 0 | True | — |
| 2026-11-19 | HPG | HOSE | 15354200 | 15354200 | 0 | 0 | True | — |
| 2026-11-19 | HUT | HNX | 8110400 | 8110400 | 0 | 0 | True | — |
| 2026-11-19 | MBS | HNX | 2543700 | 2543700 | 0 | 0 | True | — |
| 2026-11-19 | MSR | UPCOM | 844400 | 844400 | 0 | 0 | True | — |
| 2026-11-19 | PHP | UPCOM | 351500 | 351500 | 0 | 0 | True | — |
| 2026-11-19 | PVS | HNX | 2403900 | 2403900 | 0 | 0 | True | — |
| 2026-11-19 | SHS | HNX | 7903600 | 7903600 | 0 | 0 | True | — |
| 2026-11-19 | VGI | UPCOM | 223100 | 223100 | 0 | 0 | True | — |
| 2026-11-19 | VIC | HOSE | 1778600 | 1778600 | 0 | 0 | True | — |
| 2026-11-19 | VIX | HOSE | 30610400 | 30610400 | 0 | 0 | True | — |
| 2026-11-19 | VPB | HOSE | 16907300 | 16907300 | 0 | 0 | True | — |
_(hiển thị 30 trên 90 dòng; đủ trong file CSV)_

## 4. Tính nguyên của spread_ticks

| Ngày | Sàn | Số thanh | Không nguyên (%) | Dưới 1 bước (%) | 1 bước (%) | 2 bước (%) | 3 bước (%) | Từ 4 bước (%) |
|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | HNX | 11386 | 0 | 0 | 64.41 | 11.72 | 4.7 | 19.17 |
| 2026-11-18 | HOSE | 41148 | 0 | 0 | 63.69 | 12.69 | 5.45 | 18.17 |
| 2026-11-18 | UPCOM | 13894 | 0 | 0 | 52.32 | 12.05 | 5.08 | 30.55 |
| 2026-11-19 | HNX | 10996 | 0 | 0 | 61.9 | 12.58 | 4.87 | 20.65 |
| 2026-11-19 | HOSE | 40661 | 0 | 0 | 61.93 | 14.48 | 5.85 | 17.75 |
| 2026-11-19 | UPCOM | 13124 | 0 | 0 | 51.2 | 12.24 | 5.09 | 31.47 |
| 2026-11-20 | HNX | 7606 | 0 | 0 | 61.65 | 11.74 | 5.32 | 21.29 |
| 2026-11-20 | HOSE | 26331 | 0 | 0 | 58.61 | 13.69 | 6.49 | 21.21 |
| 2026-11-20 | UPCOM | 11408 | 0 | 0 | 54.41 | 10.83 | 6.59 | 28.16 |
| 2026-11-23 | HNX | 10372 | 0 | 0 | 63.53 | 11.13 | 5.24 | 20.1 |
| 2026-11-23 | HOSE | 39615 | 0 | 0 | 59.86 | 14.5 | 6.74 | 18.9 |
| 2026-11-23 | UPCOM | 12617 | 0 | 0 | 48.49 | 12.37 | 6.05 | 33.09 |
| 2026-11-25 | HNX | 10367 | 0 | 0 | 62.1 | 13.05 | 5.01 | 19.84 |
| 2026-11-25 | HOSE | 38751 | 0 | 0 | 61.72 | 14.34 | 5.71 | 18.23 |
| 2026-11-25 | UPCOM | 12694 | 0 | 0 | 48.76 | 12.61 | 5.91 | 32.72 |
| 2026-11-26 | HNX | 11382 | 0 | 0 | 63.66 | 10.74 | 4.96 | 20.65 |
| 2026-11-26 | HOSE | 42694 | 0 | 0 | 59.51 | 13.87 | 5.85 | 20.77 |
| 2026-11-26 | UPCOM | 14242 | 0 | 0 | 49.34 | 12.16 | 6.58 | 31.92 |

### Tính lại từ bid1 và ask1 gốc

| Sàn | Số thanh phút | Giá trị lưu khác tính lại | Không nguyên | Thanh không tìm thấy snapshot |
|---|---|---|---|---|
| HNX | 62109 | 0 | 0 | — |
| HOSE | 229200 | 0 | 0 | — |
| UPCOM | 77979 | 0 | 0 | — |
| (tất cả) | 369288 | 0 | 0 | 0 |

## 5. So sánh 3 phương án z-score
(0) trước Task 3; (a) chuẩn không sàn mới; (b) vững; (c) chuẩn có sàn mới. Số cảnh báo, số đợt, số ALERT, số mã, |z| lớn nhất, số bar |z| > 50.

_(không có dữ liệu)_

## 6. Kiểm thử
Số test thu thập được: 1076; kết quả lần chạy: 1076 passed, 4 warnings in 157.67s (0:02:37). Hàm tính toán công khai có test nhắc tới: 120/130.

| File test | Số test |
|---|---|
| tests/test_alert_tables.py | 7 |
| tests/test_alerts.py | 5 |
| tests/test_auth.py | 10 |
| tests/test_bars.py | 8 |
| tests/test_board_analysis.py | 21 |
| tests/test_boards.py | 34 |
| tests/test_calibration.py | 20 |
| tests/test_collector.py | 18 |
| tests/test_config.py | 1 |
| tests/test_dashboard_app.py | 11 |
| tests/test_dashboard_logic.py | 21 |
| tests/test_data_gaps.py | 9 |
| tests/test_data_sample.py | 14 |
| tests/test_delete_day.py | 9 |
| tests/test_docs.py | 22 |
| tests/test_envfile.py | 12 |
| tests/test_export_full_db.py | 3 |
| tests/test_frame_mapping.py | 8 |
| tests/test_frames.py | 6 |
| tests/test_gap_report.py | 19 |
| tests/test_icons_motion.py | 17 |
| tests/test_light_ui.py | 22 |
| tests/test_materialize.py | 9 |
| tests/test_materialize_atomic.py | 13 |
| tests/test_materialize_cli.py | 13 |
| tests/test_metrics.py | 6 |
| tests/test_normalize.py | 11 |
| tests/test_official_calibration.py | 4 |
| tests/test_out_of_sample.py | 7 |
| tests/test_pipeline.py | 13 |
| tests/test_quality.py | 8 |
| tests/test_queries.py | 20 |
| tests/test_queries_ui.py | 5 |
| tests/test_rail_overflow.py | 7 |
| tests/test_ranking_v2.py | 15 |
| tests/test_real_frames.py | 11 |
| tests/test_reconcile.py | 36 |
| tests/test_reconcile_explained.py | 13 |
| tests/test_reconcile_run.py | 26 |
| tests/test_redact.py | 7 |
| tests/test_replay_controls.py | 10 |
| tests/test_replay_motion.py | 14 |
| tests/test_replay_table.py | 8 |
| tests/test_report_notes.py | 3 |
| tests/test_report_tables.py | 41 |
| tests/test_report_tables_extra.py | 4 |
| tests/test_round4.py | 7 |
| tests/test_securities.py | 14 |
| tests/test_sigma_floor.py | 17 |
| tests/test_slippage.py | 14 |
| tests/test_slippage_ui.py | 9 |
| tests/test_speed.py | 23 |
| tests/test_speed2.py | 9 |
| tests/test_stale_break.py | 11 |
| tests/test_status_without_raw.py | 12 |
| tests/test_step1_display.py | 30 |
| tests/test_store.py | 4 |
| tests/test_stream.py | 28 |
| tests/test_style_round.py | 24 |
| tests/test_style_round2.py | 22 |
_(hiển thị 60 trên 78 dòng; đủ trong file CSV)_

