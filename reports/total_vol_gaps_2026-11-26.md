# Khoảng hụt total_vol (khối lượng lũy kế do sàn gửi)

total_vol là khối lượng khớp lũy kế trong ngày của mã do sàn gửi kèm mỗi tick (docs/ssi/05: "Tổng khối lượng khớp trong ngày"). Khoảng hụt = total_vol của tick sau trừ total_vol của tick trước trừ qty của tick sau: phần khối lượng sàn đã đếm mà không có tick nào của collector. Chỉ cho biết khoảng hụt nằm giữa tick trước và tick lộ ra nó. Không điền, không nội suy. Cơ sở dữ liệu chỉ đọc.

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

