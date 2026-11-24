# Kiểm chứng dữ liệu (Liquidity Lens)

Tạo lúc 2026-11-23T23:47:48+07:00 từ `D:\GPM1_CK\data\liquidity_lens.db`; các ngày: 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23. Mọi bảng chỉ đọc từ cơ sở dữ liệu thu được; dữ liệu mẫu trong `tests/fixtures/` không được dùng ở đây.

## 1. Độ phủ theo phút
Độ phủ = số thanh phút có snapshot dùng được / số phút khớp liên tục của sàn (HOSE 225, HNX 240, UPCOM 270 phút); chỉ tính mã có ít nhất một thanh. **Độ phủ thấp ở phần lớn mã không phải mất dữ liệu:** thanh phút chỉ có khi sổ lệnh đổi trong phút (không điền tiếp), nên mã ít giao dịch có ít thanh; độ phủ đo mức hoạt động của sổ lệnh. Dữ liệu bị mất được ghi ở cột Ghi chú và bảng khoảng đứt kết nối.

| Ngày | Sàn | Số mã có thanh | Số mã trong symbol_board | Độ phủ trung bình (%) | Độ phủ trung vị (%) | Số mã độ phủ dưới 50% | Ghi chú |
|---|---|---|---|---|---|---|---|
| 2026-11-18 | HNX | 280 | 299 | 17.46 | 7.5 | 252 |  |
| 2026-11-18 | HOSE | 405 | 410 | 45.57 | 30.67 | 240 |  |
| 2026-11-18 | UPCOM | 611 | 808 | 9.24 | 2.59 | 578 |  |
| 2026-11-19 | HNX | 276 | 299 | 17.5 | 6.67 | 245 |  |
| 2026-11-19 | HOSE | 405 | 410 | 45.39 | 29.78 | 239 |  |
| 2026-11-19 | UPCOM | 608 | 808 | 8.99 | 2.59 | 578 |  |
| 2026-11-20 | HNX | 281 | 299 | 11.81 | 4.58 | 264 | mất dữ liệu 13:00–14:18 |
| 2026-11-20 | HOSE | 402 | 410 | 29.49 | 20.89 | 278 | mất dữ liệu 13:00–14:18 |
| 2026-11-20 | UPCOM | 697 | 808 | 6.79 | 2.22 | 678 | mất dữ liệu 13:00–14:18 |
| 2026-11-23 | HNX | 276 | 299 | 16.49 | 5.83 | 249 |  |
| 2026-11-23 | HOSE | 407 | 410 | 43.78 | 28.89 | 252 |  |
| 2026-11-23 | UPCOM | 608 | 808 | 8.56 | 2.59 | 581 |  |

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

## 2. Chất lượng dữ liệu

| Ngày | Snapshot | EMPTY_BID (thiếu phía mua) | EMPTY_ASK (thiếu phía bán) | CROSSED (sổ chéo) | BID_ORDER | ASK_ORDER | OUT_OF_BAND | OFF_TICK | BAD_QTY | Khung quote lặp không lưu | Cặp (mã, thời điểm) có nhiều snapshot (bình thường: timestamp theo giây) | Snapshot dư, trùng hệt mọi mức giá | Bản ghi trade trùng hệt | Trade có giá hoặc KL <= 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | 656562 | 4444 | 3474 | 0 | 0 | 0 | 0 | 0 | 0 | 196864 | 103931 | 8834 | 0 | 0 |
| 2026-11-19 | 615499 | 7108 | 2888 | 0 | 0 | 0 | 0 | 0 | 0 | 194986 | 93759 | 7806 | 0 | 0 |
| 2026-11-20 | 447620 | 5903 | 2658 | 0 | 0 | 0 | 0 | 0 | 0 | 147871 | 69744 | 6776 | 0 | 0 |
| 2026-11-23 | 548139 | 4657 | 3392 | 0 | 0 | 0 | 0 | 0 | 0 | 189264 | 80786 | 6930 | 0 | 0 |

## 3. Đối chiếu khối lượng với securitiesSummary
**Giới hạn:** chỉ 15 mã mỗi ngày (5 mã có giá trị khớp cao nhất mỗi sàn) được đối chiếu, nên kết quả không nói gì về các mã còn lại.

| Ngày | Số mã khớp | Số mã đối chiếu | Ghi chú |
|---|---|---|---|
| 2026-11-18 | 15 | 15 |  |
| 2026-11-19 | 15 | 15 |  |
| 2026-11-20 | 0 | 15 | mất dữ liệu 13:00–14:18 |
| 2026-11-23 | 15 | 15 |  |

### Chênh lệch theo mã

| Ngày | Mã | Sàn | KL websocket (cp) | totalMatch (cp) | Chênh lệch (cp) | Chênh lệch (%) | Khớp đúng | Ghi chú |
|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | ACV | UPCOM | 482100 | 482100 | 0 | 0 | True |  |
| 2026-11-18 | CEO | HNX | 5725200 | 5725200 | 0 | 0 | True |  |
| 2026-11-18 | FPT | HOSE | 16204800 | 16204800 | 0 | 0 | True |  |
| 2026-11-18 | HPG | HOSE | 21967200 | 21967200 | 0 | 0 | True |  |
| 2026-11-18 | IDC | HNX | 914600 | 914600 | 0 | 0 | True |  |
| 2026-11-18 | MBS | HNX | 3754000 | 3754000 | 0 | 0 | True |  |
| 2026-11-18 | MSR | UPCOM | 2596000 | 2596000 | 0 | 0 | True |  |
| 2026-11-18 | PHP | UPCOM | 533900 | 533900 | 0 | 0 | True |  |
| 2026-11-18 | PVS | HNX | 4019900 | 4019900 | 0 | 0 | True |  |
| 2026-11-18 | SHS | HNX | 7991500 | 7991500 | 0 | 0 | True |  |
| 2026-11-18 | VCB | HOSE | 8194000 | 8194000 | 0 | 0 | True |  |
| 2026-11-18 | VCP | UPCOM | 407800 | 407800 | 0 | 0 | True |  |
| 2026-11-18 | VGI | UPCOM | 293000 | 293000 | 0 | 0 | True |  |
| 2026-11-18 | VIC | HOSE | 1799100 | 1799100 | 0 | 0 | True |  |
| 2026-11-18 | VIX | HOSE | 29169100 | 29169100 | 0 | 0 | True |  |
| 2026-11-19 | ACV | UPCOM | 436400 | 436400 | 0 | 0 | True |  |
| 2026-11-19 | CEO | HNX | 5234600 | 5234600 | 0 | 0 | True |  |
| 2026-11-19 | FPT | HOSE | 18437700 | 18437700 | 0 | 0 | True |  |
| 2026-11-19 | HNG | UPCOM | 2429300 | 2429300 | 0 | 0 | True |  |
| 2026-11-19 | HPG | HOSE | 15354200 | 15354200 | 0 | 0 | True |  |
| 2026-11-19 | HUT | HNX | 8110400 | 8110400 | 0 | 0 | True |  |
| 2026-11-19 | MBS | HNX | 2543700 | 2543700 | 0 | 0 | True |  |
| 2026-11-19 | MSR | UPCOM | 844400 | 844400 | 0 | 0 | True |  |
| 2026-11-19 | PHP | UPCOM | 351500 | 351500 | 0 | 0 | True |  |
| 2026-11-19 | PVS | HNX | 2403900 | 2403900 | 0 | 0 | True |  |
| 2026-11-19 | SHS | HNX | 7903600 | 7903600 | 0 | 0 | True |  |
| 2026-11-19 | VGI | UPCOM | 223100 | 223100 | 0 | 0 | True |  |
| 2026-11-19 | VIC | HOSE | 1778600 | 1778600 | 0 | 0 | True |  |
| 2026-11-19 | VIX | HOSE | 30610400 | 30610400 | 0 | 0 | True |  |
| 2026-11-19 | VPB | HOSE | 16907300 | 16907300 | 0 | 0 | True |  |
_(hiển thị 30 trên 60 dòng; đủ trong file CSV)_

## 4. Tính nguyên của spread_ticks

| Ngày | Sàn | n | non_integer_pct | below_1_pct | eq1_pct | eq2_pct | eq3_pct | ge4_pct |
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

### Tính lại từ bid1 và ask1 gốc

| Sàn | Số thanh phút | Giá trị lưu khác tính lại | Không nguyên | Thanh không tìm thấy snapshot |
|---|---|---|---|---|
| HNX | 40360 | 0 | 0 |  |
| HOSE | 147755 | 0 | 0 |  |
| UPCOM | 51043 | 0 | 0 |  |
| (tất cả) | 239158 | 0 | 0 | 0 |

## 5. So sánh 3 phương án z-score
(0) trước Task 3; (a) chuẩn không sàn mới; (b) vững; (c) chuẩn có sàn mới. Số cảnh báo, số đợt, số ALERT, số mã, |z| lớn nhất, số bar |z| > 50.

| scope | measure | Ngày | 0 | a | b | c |
|---|---|---|---|---|---|---|
| all | ALERT | 2026-11-18 | 1,311 | 200 | 593 | 216 |
| all | ALERT | 2026-11-19 | 1,222 | 178 | 722 | 182 |
| all | ALERT | 2026-11-20 | 732 | 109 | 323 | 124 |
| all | ALERT | 2026-11-23 | 1,186 | 210 | 662 | 234 |
| all | WATCH | 2026-11-18 | 5,238 | 5,036 | 4,815 | 5,095 |
| all | WATCH | 2026-11-19 | 5,195 | 4,969 | 4,722 | 5,058 |
| all | WATCH | 2026-11-20 | 3,078 | 2,704 | 2,476 | 2,715 |
| all | WATCH | 2026-11-23 | 4,861 | 4,579 | 4,271 | 4,718 |
| all | alerts | 2026-11-18 | 6,549 | 5,236 | 5,408 | 5,311 |
| all | alerts | 2026-11-19 | 6,417 | 5,147 | 5,444 | 5,240 |
| all | alerts | 2026-11-20 | 3,810 | 2,813 | 2,799 | 2,839 |
| all | alerts | 2026-11-23 | 6,047 | 4,789 | 4,933 | 4,952 |
| all | episodes | 2026-11-18 | 3,717 | 2,957 | 2,168 | 2,994 |
| all | episodes | 2026-11-19 | 3,654 | 2,871 | 2,075 | 2,906 |
| all | episodes | 2026-11-20 | 2,223 | 1,603 | 1,164 | 1,602 |
| all | episodes | 2026-11-23 | 3,516 | 2,770 | 1,948 | 2,809 |
| all | symbols_with_alert | 2026-11-18 | 445 | 284 | 272 | 285 |
| all | symbols_with_alert | 2026-11-19 | 436 | 271 | 258 | 271 |
| all | symbols_with_alert | 2026-11-20 | 416 | 233 | 223 | 233 |
| all | symbols_with_alert | 2026-11-23 | 406 | 261 | 251 | 260 |
| obi3 | alert_p99 | calibration 2026-11-18 | 4.27 | 4.27 | 13.13 | 3.96 |
| obi3 | bars_abs_z_gt_50 | 2026-11-18 | 1 | 1 | 30 | 0 |
| obi3 | bars_abs_z_gt_50 | 2026-11-19 | 1 | 1 | 35 | 0 |
| obi3 | bars_abs_z_gt_50 | 2026-11-20 | 0 | 0 | 32 | 0 |
| obi3 | bars_abs_z_gt_50 | 2026-11-23 | 1 | 1 | 38 | 0 |
| obi3 | max_abs_z | 2026-11-18 | 63.66 | 63.66 | 138.69 | 24.67 |
| obi3 | max_abs_z | 2026-11-19 | 72.01 | 72.01 | 173.12 | 17.77 |
| obi3 | max_abs_z | 2026-11-20 | 28.78 | 28.78 | 86.45 | 19.91 |
| obi3 | max_abs_z | 2026-11-23 | 71.19 | 71.19 | 137.16 | 18.56 |
| obi3 | n_z | 2026-11-18 | 46,034 | 46,034 | 46,024 | 46,034 |
| obi3 | n_z | 2026-11-19 | 45,057 | 45,057 | 45,055 | 45,057 |
| obi3 | n_z | 2026-11-20 | 29,472 | 29,472 | 29,438 | 29,472 |
| obi3 | n_z | 2026-11-23 | 43,249 | 43,249 | 43,225 | 43,249 |
| obi3 | watch_p95 | calibration 2026-11-18 | 2.62 | 2.62 | 5.58 | 2.51 |
| spread_bps | alert_p99 | calibration 2026-11-18 | 5.29 | 5.29 | 20.09 | 5.29 |
| spread_bps | bars_abs_z_gt_50 | 2026-11-18 | 1 | 1 | 93 | 1 |
| spread_bps | bars_abs_z_gt_50 | 2026-11-19 | 1 | 1 | 58 | 1 |
| spread_bps | bars_abs_z_gt_50 | 2026-11-20 | 0 | 0 | 23 | 0 |
| spread_bps | bars_abs_z_gt_50 | 2026-11-23 | 0 | 0 | 31 | 0 |
| spread_bps | max_abs_z | 2026-11-18 | 78.59 | 78.59 | 140.57 | 78.59 |
| spread_bps | max_abs_z | 2026-11-19 | 176.26 | 176.26 | 176.37 | 176.26 |
| spread_bps | max_abs_z | 2026-11-20 | 40.59 | 40.59 | 196.31 | 40.59 |
| spread_bps | max_abs_z | 2026-11-23 | 49.84 | 49.84 | 187.71 | 49.84 |
| spread_bps | n_z | 2026-11-18 | 46,034 | 46,034 | 46,034 | 46,034 |
| spread_bps | n_z | 2026-11-19 | 45,057 | 45,057 | 45,057 | 45,057 |
| spread_bps | n_z | 2026-11-20 | 29,472 | 29,472 | 29,472 | 29,472 |
| spread_bps | n_z | 2026-11-23 | 43,249 | 43,249 | 43,249 | 43,249 |
| spread_bps | watch_p95 | calibration 2026-11-18 | 2.17 | 2.17 | 10.01 | 2.17 |
| volume | alert_p99 | calibration 2026-11-18 | 8.52 | 8.52 | 30.02 | 7.84 |
| volume | bars_abs_z_gt_50 | 2026-11-18 | 7 | 7 | 163 | 6 |
| volume | bars_abs_z_gt_50 | 2026-11-19 | 17 | 17 | 175 | 13 |
| volume | bars_abs_z_gt_50 | 2026-11-20 | 9 | 9 | 108 | 5 |
| volume | bars_abs_z_gt_50 | 2026-11-23 | 14 | 14 | 140 | 8 |
| volume | max_abs_z | 2026-11-18 | 360.44 | 360.44 | 780.67 | 171.78 |
| volume | max_abs_z | 2026-11-19 | 250.32 | 250.32 | 773.05 | 224.98 |
| volume | max_abs_z | 2026-11-20 | 106.36 | 106.36 | 321.06 | 106.36 |
| volume | max_abs_z | 2026-11-23 | 251.15 | 251.15 | 2,400 | 251.15 |
| volume | n_z | 2026-11-18 | 38,885 | 38,885 | 38,885 | 38,885 |
| volume | n_z | 2026-11-19 | 39,599 | 39,599 | 39,599 | 39,599 |
| volume | n_z | 2026-11-20 | 24,887 | 24,887 | 24,887 | 24,887 |
_(hiển thị 60 trên 62 dòng; đủ trong file CSV)_

## 6. Kiểm thử
Số test thu thập được: 862; kết quả lần chạy: 862 passed, 4 warnings in 98.06s (0:01:38). Hàm tính toán công khai có test nhắc tới: 97/108.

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
| tests/test_docs.py | 18 |
| tests/test_envfile.py | 12 |
| tests/test_frame_mapping.py | 8 |
| tests/test_frames.py | 6 |
| tests/test_gap_report.py | 19 |
| tests/test_light_ui.py | 22 |
| tests/test_materialize.py | 9 |
| tests/test_materialize_atomic.py | 13 |
| tests/test_materialize_cli.py | 13 |
| tests/test_metrics.py | 6 |
| tests/test_normalize.py | 11 |
| tests/test_pipeline.py | 13 |
| tests/test_quality.py | 8 |
| tests/test_queries.py | 20 |
| tests/test_queries_ui.py | 5 |
| tests/test_real_frames.py | 11 |
| tests/test_reconcile.py | 36 |
| tests/test_reconcile_run.py | 26 |
| tests/test_redact.py | 7 |
| tests/test_replay_table.py | 8 |
| tests/test_report_tables.py | 39 |
| tests/test_round4.py | 7 |
| tests/test_securities.py | 14 |
| tests/test_sigma_floor.py | 17 |
| tests/test_slippage.py | 14 |
| tests/test_slippage_ui.py | 9 |
| tests/test_speed.py | 23 |
| tests/test_speed2.py | 9 |
| tests/test_stale_break.py | 9 |
| tests/test_store.py | 4 |
| tests/test_stream.py | 28 |
| tests/test_style_round.py | 24 |
| tests/test_submission.py | 10 |
| tests/test_symbol_board.py | 9 |
| tests/test_task1.py | 14 |
| tests/test_task1b.py | 10 |
| tests/test_task2_ticks.py | 33 |
| tests/test_task2_ui.py | 12 |
| tests/test_task2b.py | 11 |
| tests/test_task3.py | 24 |
| tests/test_task3_tickfloor.py | 7 |
| tests/test_task4.py | 19 |
| tests/test_terminal_ui.py | 11 |
| tests/test_ui_logic.py | 19 |
| tests/test_validation_report.py | 17 |
| tests/test_volume_z.py | 15 |
| tests/test_zscore.py | 4 |

