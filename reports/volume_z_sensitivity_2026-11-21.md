Độ nhạy của z volume theo N = số thanh có volume > 0 tối thiểu trong cửa sổ 30 thanh trước (ngưỡng p95/p99 hiệu chỉnh lại cho từng N trên 2026-11-18; N = 0 là quy tắc đang dùng). Đo trên bản sao, chưa áp dụng cho materialize; N mặc định 5 là [Giả định].

| N | ngày | mẫu | WATCH | ALERT | thanh có z | cảnh báo (WATCH+ALERT) | trong đó ALERT | đợt | max abs z | cảnh báo / thanh có z |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 2026-11-18 | in-sample | 2.811 | 10.010 | 46234 | 2312 | 463 | 1775 | 1269.9 | 5.00% |
| 0 | 2026-11-19 | out-of-sample | 2.811 | 10.010 | 45702 | 2288 | 457 | 1728 | 3002.0 | 5.01% |
| 3 | 2026-11-18 | in-sample | 2.764 | 9.377 | 44591 | 2230 | 446 | 1703 | 443.5 | 5.00% |
| 3 | 2026-11-19 | out-of-sample | 2.764 | 9.377 | 44447 | 2213 | 450 | 1654 | 1074.7 | 4.98% |
| 5 | 2026-11-18 | in-sample | 2.711 | 8.950 | 42573 | 2129 | 426 | 1596 | 443.5 | 5.00% |
| 5 | 2026-11-19 | out-of-sample | 2.711 | 8.950 | 42852 | 2131 | 446 | 1578 | 1074.7 | 4.97% |
| 8 | 2026-11-18 | in-sample | 2.681 | 8.521 | 38885 | 1945 | 389 | 1443 | 360.4 | 5.00% |
| 8 | 2026-11-19 | out-of-sample | 2.681 | 8.521 | 39599 | 1941 | 389 | 1424 | 250.3 | 4.90% |
