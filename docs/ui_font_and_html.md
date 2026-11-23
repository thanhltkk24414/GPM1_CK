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
