# Khoảng hụt total_vol (khối lượng lũy kế do sàn gửi)

total_vol là khối lượng khớp lũy kế trong ngày của mã do sàn gửi kèm mỗi tick (docs/ssi/05: "Tổng khối lượng khớp trong ngày"). Khoảng hụt = total_vol của tick sau trừ total_vol của tick trước trừ qty của tick sau: phần khối lượng sàn đã đếm mà không có tick nào của collector. Chỉ cho biết khoảng hụt nằm giữa tick trước và tick lộ ra nó. Không điền, không nội suy. Cơ sở dữ liệu chỉ đọc.

## 2026-11-18
- Tick: 383.238; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Không có khoảng im lặng của cả thị trường (>= 60 giây) trong giờ giao dịch.
- Khoảng hụt total_vol: 0 lần ở 0 mã, 0 cổ phiếu (giá trị ước tính 0 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 0 | 0 | 0 | 0 |
| HNX | 0 | 0 | 0 | 0 |
| UPCOM | 0 | 0 | 0 | 0 |

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = 0 cp (+0,00% của REST); khoảng hụt total_vol = 0 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 5.725.200 | 5.725.200 | 0 | 0 | 0 | có |
| IDC | HNX | 914.600 | 914.600 | 0 | 0 | 0 | có |
| MBS | HNX | 3.754.000 | 3.754.000 | 0 | 0 | 0 | có |
| PVS | HNX | 4.019.900 | 4.019.900 | 0 | 0 | 0 | có |
| SHS | HNX | 7.991.500 | 7.991.500 | 0 | 0 | 0 | có |
| FPT | HOSE | 16.204.800 | 16.204.800 | 0 | 0 | 0 | có |
| HPG | HOSE | 21.967.200 | 21.967.200 | 0 | 0 | 0 | có |
| VCB | HOSE | 8.194.000 | 8.194.000 | 0 | 0 | 0 | có |
| VIC | HOSE | 1.799.100 | 1.799.100 | 0 | 0 | 0 | có |
| VIX | HOSE | 29.169.100 | 29.169.100 | 0 | 0 | 0 | có |
| ACV | UPCOM | 482.100 | 482.100 | 0 | 0 | 0 | có |
| MSR | UPCOM | 2.596.000 | 2.596.000 | 0 | 0 | 0 | có |
| PHP | UPCOM | 533.900 | 533.900 | 0 | 0 | 0 | có |
| VCP | UPCOM | 407.800 | 407.800 | 0 | 0 | 0 | có |
| VGI | UPCOM | 293.000 | 293.000 | 0 | 0 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 529.830.900 | 530.482.568 | -651.668 | 0 | -651.668 |
| HNX | HNXINDEX | 47.830.400 | 47.846.655 | -16.255 | 0 | -16.255 |
| UPCOM | UPCOMINDEX | 17.115.200 | 16.191.523 | 923.677 | 0 | 923.677 |

## 2026-11-19
- Tick: 342.172; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Không có khoảng im lặng của cả thị trường (>= 60 giây) trong giờ giao dịch.
- Khoảng hụt total_vol: 0 lần ở 0 mã, 0 cổ phiếu (giá trị ước tính 0 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 0 | 0 | 0 | 0 |
| HNX | 0 | 0 | 0 | 0 |
| UPCOM | 0 | 0 | 0 | 0 |

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = 0 cp (+0,00% của REST); khoảng hụt total_vol = 0 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 5.234.600 | 5.234.600 | 0 | 0 | 0 | có |
| HUT | HNX | 8.110.400 | 8.110.400 | 0 | 0 | 0 | có |
| MBS | HNX | 2.543.700 | 2.543.700 | 0 | 0 | 0 | có |
| PVS | HNX | 2.403.900 | 2.403.900 | 0 | 0 | 0 | có |
| SHS | HNX | 7.903.600 | 7.903.600 | 0 | 0 | 0 | có |
| FPT | HOSE | 18.437.700 | 18.437.700 | 0 | 0 | 0 | có |
| HPG | HOSE | 15.354.200 | 15.354.200 | 0 | 0 | 0 | có |
| VIC | HOSE | 1.778.600 | 1.778.600 | 0 | 0 | 0 | có |
| VIX | HOSE | 30.610.400 | 30.610.400 | 0 | 0 | 0 | có |
| VPB | HOSE | 16.907.300 | 16.907.300 | 0 | 0 | 0 | có |
| ACV | UPCOM | 436.400 | 436.400 | 0 | 0 | 0 | có |
| HNG | UPCOM | 2.429.300 | 2.429.300 | 0 | 0 | 0 | có |
| MSR | UPCOM | 844.400 | 844.400 | 0 | 0 | 0 | có |
| PHP | UPCOM | 351.500 | 351.500 | 0 | 0 | 0 | có |
| VGI | UPCOM | 223.100 | 223.100 | 0 | 0 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 445.788.000 | 446.323.173 | -535.173 | 0 | -535.173 |
| HNX | HNXINDEX | 47.233.500 | 47.360.607 | -127.107 | 0 | -127.107 |
| UPCOM | UPCOMINDEX | 16.728.200 | 15.977.498 | 750.702 | 0 | 750.702 |

## 2026-11-20
- Tick: 249.813; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Im lặng của cả thị trường trong giờ giao dịch: 13:00:00 đến 14:18:04 (4.684 giây).
- Khoảng hụt total_vol: 555 lần ở 555 mã, 183.285.100 cổ phiếu (giá trị ước tính 3.695.195.352.000 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 293 | 293 | 158.341.400 | 3.397.069.352.000 |
| HNX | 109 | 109 | 18.844.800 | 209.353.340.000 |
| UPCOM | 153 | 153 | 6.098.900 | 88.772.660.000 |

Khoảng hụt theo thời điểm tick lộ ra (mỗi 15 phút): 14:15 437 lần, 181.726.700 cp; 14:30 33 lần, 805.500 cp; 14:45 85 lần, 752.900 cp.
Mã hụt nhiều nhất: SHB (HOSE) 10.283.600; VIX (HOSE) 8.960.100; HPG (HOSE) 6.515.100; SSI (HOSE) 5.939.600; FPT (HOSE) 5.160.900; NVL (HOSE) 4.937.100; KDH (HOSE) 4.855.700; MBB (HOSE) 4.839.300.

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = -32.315.400 cp (-26,69% của REST); khoảng hụt total_vol = 32.315.400 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 8.604.200 | 11.887.400 | -3.283.200 | 3.283.200 | 0 | có |
| HUT | HNX | 3.959.800 | 5.609.800 | -1.650.000 | 1.650.000 | 0 | có |
| MBS | HNX | 2.492.500 | 3.483.100 | -990.600 | 990.600 | 0 | có |
| PVS | HNX | 2.189.100 | 2.850.700 | -661.600 | 661.600 | 0 | có |
| SHS | HNX | 5.400.600 | 7.815.100 | -2.414.500 | 2.414.500 | 0 | có |
| FPT | HOSE | 10.509.900 | 15.670.800 | -5.160.900 | 5.160.900 | 0 | có |
| HDB | HOSE | 15.785.000 | 20.050.300 | -4.265.300 | 4.265.300 | 0 | có |
| SSI | HOSE | 19.805.400 | 25.745.000 | -5.939.600 | 5.939.600 | 0 | có |
| VHM | HOSE | 4.154.100 | 6.228.300 | -2.074.200 | 2.074.200 | 0 | có |
| VPB | HOSE | 12.851.800 | 17.274.800 | -4.423.000 | 4.423.000 | 0 | có |
| ACV | UPCOM | 547.100 | 845.900 | -298.800 | 298.800 | 0 | có |
| CLI | UPCOM | 293.800 | 519.200 | -225.400 | 225.400 | 0 | có |
| MSR | UPCOM | 841.900 | 1.189.100 | -347.200 | 347.200 | 0 | có |
| OIL | UPCOM | 1.108.500 | 1.518.400 | -409.900 | 409.900 | 0 | có |
| PHP | UPCOM | 228.800 | 400.000 | -171.200 | 171.200 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 362.970.300 | 521.998.819 | -159.028.519 | 158.341.400 | -687.119 |
| HNX | HNXINDEX | 32.667.700 | 51.562.644 | -18.894.944 | 18.844.800 | -50.144 |
| UPCOM | UPCOMINDEX | 20.027.100 | 25.411.081 | -5.383.981 | 6.098.900 | 714.919 |

So với ước lượng cũ của 20/11 (docs/design.md mục 12): websocket thiếu 32.315.400 cp trên 121.087.900 (-26.69%) và 821.859.895.000 đồng trên 2.946.945.305.000 (-27.89%) cho 15 mã. Đo mới: chênh 32.315.400 cp thiếu trên 121.087.900 (-26,69%), khoảng hụt total_vol 32.315.400 cp (-26,69% của REST). Giá trị ước tính của khoảng hụt của 15 mã: 821.312.275.000 đồng (ước tính [Giả định], khối lượng hụt nhân giá của tick lộ ra) so với 821.859.895.000 đồng của ước lượng cũ (chênh giá trị REST - websocket).

## 2026-11-23
- Tick: 302.864; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Không có khoảng im lặng của cả thị trường (>= 60 giây) trong giờ giao dịch.
- Khoảng hụt total_vol: 0 lần ở 0 mã, 0 cổ phiếu (giá trị ước tính 0 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 0 | 0 | 0 | 0 |
| HNX | 0 | 0 | 0 | 0 |
| UPCOM | 0 | 0 | 0 | 0 |

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = 0 cp (+0,00% của REST); khoảng hụt total_vol = 0 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 3.897.200 | 3.897.200 | 0 | 0 | 0 | có |
| HUT | HNX | 2.794.500 | 2.794.500 | 0 | 0 | 0 | có |
| PVS | HNX | 1.647.600 | 1.647.600 | 0 | 0 | 0 | có |
| SHS | HNX | 6.590.500 | 6.590.500 | 0 | 0 | 0 | có |
| VC3 | HNX | 1.182.300 | 1.182.300 | 0 | 0 | 0 | có |
| FPT | HOSE | 16.985.400 | 16.985.400 | 0 | 0 | 0 | có |
| HDB | HOSE | 17.912.100 | 17.912.100 | 0 | 0 | 0 | có |
| SHB | HOSE | 29.552.900 | 29.552.900 | 0 | 0 | 0 | có |
| VIC | HOSE | 1.333.700 | 1.333.700 | 0 | 0 | 0 | có |
| VIX | HOSE | 24.800.100 | 24.800.100 | 0 | 0 | 0 | có |
| ABB | UPCOM | 780.300 | 780.300 | 0 | 0 | 0 | có |
| ACV | UPCOM | 978.200 | 978.200 | 0 | 0 | 0 | có |
| MSR | UPCOM | 1.060.500 | 1.060.500 | 0 | 0 | 0 | có |
| VCP | UPCOM | 314.100 | 314.100 | 0 | 0 | 0 | có |
| VGI | UPCOM | 255.400 | 255.400 | 0 | 0 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 418.159.700 | 418.845.688 | -685.988 | 0 | -685.988 |
| HNX | HNXINDEX | 35.570.400 | 35.696.543 | -126.143 | 0 | -126.143 |
| UPCOM | UPCOMINDEX | 12.696.000 | 11.342.861 | 1.353.139 | 0 | 1.353.139 |

## 2026-11-25
- Tick: 285.523; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Im lặng của cả thị trường trong giờ giao dịch: 13:00:00 đến 13:01:45 (105 giây).
- Khoảng hụt total_vol: 319 lần ở 319 mã, 6.290.700 cổ phiếu (giá trị ước tính 134.810.346.000 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 200 | 200 | 5.505.100 | 122.169.916.000 |
| HNX | 49 | 49 | 456.700 | 5.729.420.000 |
| UPCOM | 70 | 70 | 328.900 | 6.911.010.000 |

Khoảng hụt theo thời điểm tick lộ ra (mỗi 15 phút): 13:00 261 lần, 6.208.200 cp; 13:15 21 lần, 28.900 cp; 13:30 15 lần, 13.100 cp; 13:45 10 lần, 11.100 cp; 14:00 4 lần, 900 cp; 14:15 4 lần, 27.400 cp; 14:30 1 lần, 100 cp; 14:45 3 lần, 1.000 cp.
Mã hụt nhiều nhất: SSI (HOSE) 486.700; FPT (HOSE) 464.400; VND (HOSE) 425.400; POW (HOSE) 352.700; HCM (HOSE) 223.000; HAG (HOSE) 207.300; VPB (HOSE) 205.500; MSB (HOSE) 183.800.

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = -1.588.600 cp (-1,47% của REST); khoảng hụt total_vol = 1.588.600 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 6.271.700 | 6.282.000 | -10.300 | 10.300 | 0 | có |
| HUT | HNX | 5.513.700 | 5.519.200 | -5.500 | 5.500 | 0 | có |
| IDC | HNX | 1.079.100 | 1.096.300 | -17.200 | 17.200 | 0 | có |
| PVS | HNX | 2.660.000 | 2.675.300 | -15.300 | 15.300 | 0 | có |
| SHS | HNX | 10.888.800 | 11.046.200 | -157.400 | 157.400 | 0 | có |
| FPT | HOSE | 8.840.300 | 9.304.700 | -464.400 | 464.400 | 0 | có |
| MSN | HOSE | 4.573.400 | 4.598.800 | -25.400 | 25.400 | 0 | có |
| SSI | HOSE | 14.431.600 | 14.918.300 | -486.700 | 486.700 | 0 | có |
| VIC | HOSE | 1.331.700 | 1.355.900 | -24.200 | 24.200 | 0 | có |
| VIX | HOSE | 32.187.900 | 32.337.400 | -149.500 | 149.500 | 0 | có |
| AAV | UPCOM | 14.300.900 | 14.436.100 | -135.200 | 135.200 | 0 | có |
| MSR | UPCOM | 3.170.900 | 3.255.200 | -84.300 | 84.300 | 0 | có |
| VCP | UPCOM | 474.200 | 476.900 | -2.700 | 2.700 | 0 | có |
| VEA | UPCOM | 406.900 | 415.900 | -9.000 | 9.000 | 0 | có |
| VGI | UPCOM | 172.000 | 173.500 | -1.500 | 1.500 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 404.417.100 | 410.637.498 | -6.220.398 | 5.505.100 | -715.298 |
| HNX | HNXINDEX | 45.151.400 | 45.603.976 | -452.576 | 456.700 | 4.124 |
| UPCOM | UPCOMINDEX | 28.394.900 | 28.086.228 | 308.672 | 328.900 | 637.572 |

## 2026-11-26
- Tick: 470.234; tick không có total_vol (bỏ qua): 0; tick có total_vol lùi so với tick trước (bất thường): 0.
- Không có khoảng im lặng của cả thị trường (>= 60 giây) trong giờ giao dịch.
- Khoảng hụt total_vol: 43 lần ở 5 mã, 37.400 cổ phiếu (giá trị ước tính 1.376.515.000 đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).

| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |
|---|---|---|---|---|
| HOSE | 43 | 5 | 37.400 | 1.376.515.000 |
| HNX | 0 | 0 | 0 | 0 |
| UPCOM | 0 | 0 | 0 | 0 |

Khoảng hụt theo thời điểm tick lộ ra (mỗi 15 phút): 09:15 16 lần, 8.800 cp; 14:45 27 lần, 28.600 cp.
Mã hụt nhiều nhất: DGW (HOSE) 19.700; FPT (HOSE) 8.500; DGC (HOSE) 5.500; DCM (HOSE) 3.400; FMC (HOSE) 300.

Đối chiếu với securitiesSummary (15 mã): chênh websocket - REST = -8.500 cp (-0,00% của REST); khoảng hụt total_vol = 8.500 cp; 15/15 mã có phần dư (chênh + hụt) bằng 0.

| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |
|---|---|---|---|---|---|---|---|
| CEO | HNX | 12.213.100 | 12.213.100 | 0 | 0 | 0 | có |
| HUT | HNX | 7.974.200 | 7.974.200 | 0 | 0 | 0 | có |
| MBS | HNX | 4.865.100 | 4.865.100 | 0 | 0 | 0 | có |
| PVS | HNX | 3.166.200 | 3.166.200 | 0 | 0 | 0 | có |
| SHS | HNX | 14.354.900 | 14.354.900 | 0 | 0 | 0 | có |
| FPT | HOSE | 13.984.600 | 13.993.100 | -8.500 | 8.500 | 0 | có |
| HPG | HOSE | 24.564.700 | 24.564.700 | 0 | 0 | 0 | có |
| SSI | HOSE | 27.800.700 | 27.800.700 | 0 | 0 | 0 | có |
| VIC | HOSE | 2.106.200 | 2.106.200 | 0 | 0 | 0 | có |
| VIX | HOSE | 56.072.400 | 56.072.400 | 0 | 0 | 0 | có |
| ACV | UPCOM | 787.900 | 787.900 | 0 | 0 | 0 | có |
| MSR | UPCOM | 1.518.700 | 1.518.700 | 0 | 0 | 0 | có |
| OIL | UPCOM | 1.409.700 | 1.409.700 | 0 | 0 | 0 | có |
| PHP | UPCOM | 711.000 | 711.000 | 0 | 0 | 0 | có |
| VCP | UPCOM | 1.005.100 | 1.005.100 | 0 | 0 | 0 | có |

Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):

| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |
|---|---|---|---|---|---|---|
| HOSE | VNINDEX | 690.731.600 | 691.586.402 | -854.802 | 37.400 | -817.402 |
| HNX | HNXINDEX | 63.965.800 | 64.004.734 | -38.934 | 0 | -38.934 |
| UPCOM | UPCOMINDEX | 18.876.900 | 17.772.231 | 1.104.669 | 0 | 1.104.669 |

