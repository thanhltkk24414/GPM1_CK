# Giao diện sáng: font Plus Jakarta Sans và kiểm tra `st.html` (Streamlit 1.67)

## Font
- **Plus Jakarta Sans** (Tokotype), giấy phép **SIL Open Font License 1.1 (OFL)**. Nguồn: https://github.com/tokotype/PlusJakartaSans (bản OFL.txt chép nguyên văn ở `src/liquidity_lens/app/static/fonts/OFL.txt`).
- Ba tệp `woff2` (font biến thiên, trọng số 200-800), lấy 2026-11-23 từ Google Fonts (`fonts.gstatic.com`, phiên bản v12) theo ba tập con: `PlusJakartaSans-latin.woff2`, `PlusJakartaSans-latin-ext.woff2`, `PlusJakartaSans-vietnamese.woff2` (cần cho dấu tiếng Việt).
- Khi chạy không có yêu cầu mạng nào: `server.enableStaticServing = true` trong `.streamlit/config.toml` cho Streamlit phục vụ thư mục `app/static/` ở `/app/static/...`; `@font-face` trong `static/style.css` trỏ vào đó.
- Chỉ áp cho phần nội dung chính, thanh bên và các khối HTML tự dựng (khai báo `font-family` theo từng bộ chọn cụ thể, không dùng `*`), nên font biểu tượng của Streamlit không bị ghi đè. Biểu đồ Plotly dùng cùng họ font (`charts.FONT_FAMILY`).

## Kết quả thử `st.html` (2026-11-23, Streamlit 1.67, Edge)
| Thử | Kết quả |
|---|---|
| `<style>` trong `st.html` | **Giữ**, áp toàn trang (không có shadow DOM) |
| class tùy chỉnh, thuộc tính `style`, biến CSS, `:hover`, `@media (prefers-reduced-motion)` | **Giữ** và hoạt động |
| `@font-face` với `url(/app/static/fonts/...)` | **Giữ**, font tải được (`document.fonts` báo loaded) khi bật static serving |
| `<table>`, `data-*` | **Giữ** |
| thẻ `<svg>` nội tuyến | **Bị loại bỏ** (st.html lọc `<svg>`) |
| `<img src="data:image/svg+xml;base64,...">` và `background:url(data:...)` | **Giữ**, ảnh SVG hiển thị (gồm gradient) |
| `clip-path: polygon(...)` | Giữ |

Hệ quả: các sparkline và mini-chart được dựng thành SVG rồi nhúng dưới dạng ảnh data URI (`html_ui.sparkline_img`), không cần Plotly và không cần mạng. Biểu đồ lớn vẫn là Plotly.

## Bảng vẽ bằng canvas (`st.dataframe`): giới hạn đã thấy
- Chữ trong canvas có cỡ cố định nhỏ hơn phần còn lại của trang và không theo `baseFontSize`. Thử `zoom: 1.14` trên `[data-testid="stDataFrame"]` làm bảng rộng hơn khung và cắt mất cột bên phải (đã thử và gỡ ngày 2026-11-23). Chọn dòng vẫn chạy khi zoom, nhưng bố cục hỏng nên không dùng.
- Cách đã làm: bảng xếp hạng chính nay là bảng HTML (`html_ui.rank_table_html`, chữ theo CSS của trang); bảng canvas chỉ còn trong expander "Bảng đầy đủ", bảng phát lại phiên và các bảng của trang Cảnh báo.
- Ô trống: canvas hiện `None` cho số thiếu; `view_logic.dash_columns` đổi cột có thể thiếu số thành chữ "—" (mất sắp xếp theo số của cột đó).

## Số dòng của bảng chính (đo 2026-11-23, DB chính, 1.291 mã sau lọc, Edge)
| Số dòng | Dựng HTML phía server | Kích thước HTML | Thời gian đến khi bảng hiện đủ | Cuộn trang |
|---|---|---|---|---|
| 200 | 9 ms | 255 KB | 7,5 s | 0,5 s |
| 1.291 (không giới hạn) | 41 ms | 1.312 KB | 8,0 s | 3,0 s |

Dựng HTML không phải chỗ chậm; cuộn với hơn 1.000 dòng (mỗi dòng một ảnh SVG) thì trễ rõ, nên lựa chọn "Tất cả" giới hạn ở `view_logic.ALL_ROWS_CAP` = 200 dòng và dòng chữ dưới bảng nói rõ ("Hiển thị 200 / tổng 1.291 mã sau lọc (giới hạn 200 dòng ...)"). Dùng bộ lọc để thu hẹp rồi xem phần còn lại.

## Tốc độ trang xếp hạng (đo 2026-11-23 tối, DB chính 2,1 GB, collector không chạy)
**Truy vấn nặng (giây, lần đầu / lần sau, 1 lần gọi mỗi lần tính lại của trang):** `alert_episodes` 2,7 / 2,6; `trade_summary` 4,0 / 1,0; `liquidity_trends` 1,6 / 1,7; `data_gaps` 3,9 / 0,5; `data_status` 2,3 / 0,13 (không cache); `liquidity_ranking` 0,3; `slippage_ranking` 0,7 / 0,1; `market_timeline` 0,25; `day_bars` 0,3 (chỉ khi phát lại); còn lại dưới 0,2.

**Cách sửa** (không đổi truy vấn, công thức hay schema; không ghi vào DB):
- `st.cache_data` với khóa gồm đường dẫn DB, **dấu tệp** (mtime và kích thước của tệp DB và của tệp `-wal`, `app/dbcache.py`) và tham số truy vấn. Trước đây khóa chỉ sống 30 giây. Nay kết quả giữ đến khi DB đổi; khi collector đang ghi, tệp `-wal` đổi nên cache tự mất hiệu lực (dữ liệu trực tiếp và phát lại vẫn đúng, nhưng lúc đó mỗi lần tính lại lại chạy truy vấn).
- Sàn (HOSE/HNX/UPCOM) lọc bằng pandas trên kết quả của cả ba sàn (`view_logic.filter_board`, tính lại hạng 1..n trong sàn): ranking, cảnh báo, đợt cảnh báo, thanh phút (phát lại). Slippage, thống kê OBI3 và xu hướng lấy cho mọi mã rồi gộp theo mã của bảng. Chỉ `market_timeline` (trung vị theo phút, không suy ra được từ kết quả nhiều sàn) vẫn hỏi theo từng sàn (0,25 giây).
- Test chứng minh bộ lọc pandas cho đúng kết quả của truy vấn theo sàn (`tests/test_speed.py`), không truy vấn nặng nào chạy lại khi đổi hướng OBI3, slippage, sắp xếp, số dòng hoặc sàn, và cache mất hiệu lực khi DB đổi.

**Trước / sau (thời gian chạy một lần script của trang, AppTest trong một tiến trình sống lâu, giây):**

| Thao tác | Trước | Sau |
|---|---|---|
| Tải lần đầu (script) | 13,3 | 8,1 – 9,7 |
| Đổi hướng OBI3, sắp xếp, số dòng | 0,3 | 0,3 |
| Đổi khung giờ (mới) | 0,7 – 0,9 | 0,6 – 0,9 |
| Đổi sàn | 2,2 – 3,8 | 0,5 – 0,6 |
| Tính lại sau 35 giây không thao tác | 8,8 | 0,3 |

**Trong trình duyệt (Edge, đến khi bảng hiện):** tải lần đầu sau khi khởi động server 20,7 giây trước, 9,0 giây sau (đĩa ấm) hoặc 17,1 giây (đĩa nguội); tải lần 2 và 3 khi cache đã có: 5,6 – 5,8 giây. Khoảng 5,6 giây là phần cố định của trình duyệt và Streamlit (nạp giao diện, vẽ HTML và biểu đồ), không phải truy vấn.

## Style round: colour tokens and motion (ui-light)

- Colours live only in the `:root` block of `app/static/style.css`; `app/tokens.py` reads them for Python (SVG sparklines, Plotly). `.streamlit/config.toml` repeats five of them; `tests/test_style_round.py` keeps both equal. The hex codes are estimates from the style reference: replace them in `:root` if final codes arrive. Text on aqua is always `--ink` (white on aqua is about 1.6:1). Derived tokens for small text: `--teal-text` (teal #0E8F7E is 4.0:1 on white), `--muted`, `--pos`.
- All animation and transition are inside `@media (prefers-reduced-motion: no-preference)`; only opacity and transform change (hover glow and replay flash are `::after`/`::before` layers whose opacity changes).
- `[Kiểm tra]` CSS animation inside an SVG `<img src="data:image/svg+xml;base64,...">` (stroke-dashoffset draw-in of the KPI sparkline, `<style>` inside the SVG wrapped in the same media query): measured in Edge (Chromium) through st.html. The pixels of the sparkline changed over the first ~0.75 s and then stayed identical, so the animation runs inside `<img>`. With `reduced_motion="reduce"` the final line is shown at once. Not checked in Firefox or Safari.
- `[Kiểm tra]` `data-enter` attributes survive st.html (the entrance animation ran); entrance may replay when a filter change re-renders the block, replay re-renders pass `animate=False`.
