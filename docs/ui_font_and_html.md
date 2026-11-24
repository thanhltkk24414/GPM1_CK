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

## Style round 2 (24/11/2026): dark sidebar, KPI gradient, effects from lucian-uxui-prompt

**Colours** (one `:root` block in `app/static/style.css`, `app/tokens.py` reads it, `.streamlit/config.toml` repeats the theme colours and a test keeps them equal; no hex code anywhere else).
Sidebar `#0B2B2F` (`[theme.sidebar]`: text `#E6F4F2`, inputs `#14393E`). KPI highlight card: gradient `#40E4D2` (aqua) to `#3DC6F0` (blue-green, bright), text `#0B2B2F`.

| Pair (text on background) | Ratio |
|---|---|
| sidebar text `#E6F4F2` on `#0B2B2F` | 13,27 |
| sidebar secondary text `#A9CFCB` on `#0B2B2F` | 8,91 |
| sidebar text on raised surface `#14393E` | 11,03 |
| sidebar secondary text on raised surface | 7,41 |
| ink `#0B2B2F` on the aqua end of the gradient `#40E4D2` | 9,46 |
| ink on the blue-green end `#3DC6F0` | 7,52 |
| ink on the selected sidebar pill (aqua) | 9,46 |
| all earlier pairs (card, page, badges, notes, chips) | 4,5 to 14,99 (`pytest -s tests/test_style_round.py tests/test_style_round2.py` prints them) |

The tables above come from the tokens. A second check reads the real page in a browser (computed colour against the effective background of every text node; the script is a scratch file, its result is quoted here): 13 text elements of the sidebar, lowest 5,69 (the collapse icon at 60% opacity), including the label of the date box, the expander "Nguồn dữ liệu" and its input; 445 text elements of the main area, lowest 5,13. It found one real failure that the token tables could not see: the selected label of `st.segmented_control` and `st.pills` was the primary teal on a pale tint, 3,0:1; it is now ink (`button[data-variant][data-selected="true"] p`, test added).

**Effects.** All CSS, inside `@media (prefers-reduced-motion: no-preference)`, only opacity and transform change (one exception allowed by the brief: the background position of the top band).
- **Entrance (cards rising in): removed.** `[Kiểm tra]` it replayed at every filter change (measured in Edge: after changing "Số dòng hiển thị" the animations `ll-rise` and `ll-fade` ran again, because Streamlit puts new DOM nodes in when the HTML string changes). The other effects stay.
- **Sparkline draw-in:** the CSS animation inside an SVG data URI runs inside `<img>` (Edge, measured by comparing the pixels of the sparkline over time). It had the same problem as the entrance (a rerun made a new `<img>` and drew again), so the page now draws the lines on the first view of a session only (`st.session_state["kpi_drawn"]`); after a filter change the frames of the sparkline do not change.
- Hover of a card: lift 2 px (`translateY(-2px)`, measured), brighter border and shadow, 180 ms. Table rows: tinted background on hover, no animation (the first twenty rows are not animated either: no row is).
- ALERT chip: a slow ring (3,2 s, three beats, then it rests with a faint glow); WATCH has none. Replay: a changed card tints and fades in 1 s; the replay chip has a pulsing dot, the chip of a collected day has no dot.
- Top band: a very slow flowing gradient (48 s per cycle). With reduced motion nothing runs (0 animations, transitions 0 s).
- `st.html` keeps all of this (style, classes, pseudo-elements, keyframes, `<img>` with SVG data URI); it removes inline `<svg>` and `<script>`, as before.
- Frames: `reports/ui_compare/v5_motion_*.gif` (made on a demo page that uses the project's CSS and HTML builders with SAMPLE numbers) and `v5_motion_reduced.png`.

**Candidates from github.com/Seokwoooo/lucian-uxui-prompt (MIT; read-only clone outside the repository at commit 8749838, nothing installed or executed).** 480 elements; each is a demo page whose JavaScript drives the effect, so the filter was whether a CSS-only part is usable.

| Slot | Candidate | What it is | CSS only? | Verdict |
|---|---|---|---|---|
| KPI card hover / glow | #228 cursor-lit glowing card borders | glow border follows the cursor | no (cursor position by JS) | rejected |
| | #050 spotlight-tilt card | tilt and glare follow the cursor | no | rejected |
| | #252 shining pill | ring and shadow on hover, sheen sweep | hover ring animates box-shadow, the sheen animates `left` | rejected (property) |
| KPI number count-up | #098 live metric with rolling digits | each digit rolls | no | rejected |
| | #426 stats | odometer when in view | no | rejected |
| | #256 count-up preloader | counter | no | rejected |
| ALERT / WATCH badge halo | **#238 status page pulse ring** | border ring scales 0,5 to 1,5 while it fades out, 1,8 s | yes (transform, opacity) | **chosen**, slowed to 3,2 s, three beats, ALERT only |
| | #243 trust badges | sheen sweeps every 5,5 s | animates `left` | rejected (property) |
| | #386 glowing unlockable badges | flip | no | rejected |
| Ranking table rows | #251 staggered scroll-in cards | rise in when scrolled into view | no (IntersectionObserver) | rejected |
| | #216 staggered hero entrance | rise in one after another | needs JS to add the class | rejected; it would also replay at each rerun |
| | #227 live table | new row glow | animates `background` | rejected; row hover tint is our own (no animation) |
| Top band gradient | **#263 flowing gradient** | gradient 300% wide, background position runs once around | yes (`background-position`) | **chosen**, 48 s |
| | #425 CTA card | blurred blobs drift | transform, but `filter: blur` on large layers | second choice, not used |
| | #319 cursor-following aurora | canvas | no | rejected |

Ported: the ring of #238 (as `.ll-chip-alert::before`, and the idea of the replay dot) and the gradient flow of #263 (as `.ll-topbar::before`). Only CSS ideas, rewritten for our classes and tokens; the credit is in comments in `style.css` and in `app/static/THIRD_PARTY_LICENSES.txt` (MIT text, source, commit). No source file of the library is copied into the repository.

## Icon and motion round (ui-icons, 2026-11-24, Streamlit 1.67.0 in the project venv, Edge)

**`[Kiểm tra]` `:material/ten:` icons** (probe pages, not the dashboard; Material Symbols Rounded is served by Streamlit itself: no request left `localhost`, the woff2 comes from the Streamlit bundle):

| Widget | Result |
|---|---|
| `st.tabs([":material/leaderboard: Xếp hạng", ...])` | **Works** (icon in the tab label, `span[role=img]` with the Material font) |
| `st.pills`, `st.segmented_control` (labels, also through `format_func`) | **Works** |
| `st.button(":material/refresh: ...")` and `st.button(..., icon=":material/refresh:")` | **Works** |
| `st.radio` labels (the sidebar menu) | **Works**; the option VALUE stays the plain text, only the label shown changes (`format_func`) |
| `st.Page(..., icon=":material/leaderboard:")` in `st.navigation` | **Works** (the dashboard itself still uses a sidebar `st.radio`, not `st.navigation`) |

`AppTest` lists the plain values of pills and segmented controls (not the labels from `format_func`); the radio shows the formatted labels. `st.html` drops inline `<svg>`, so the KPI chips and the WATCH/ALERT badges use small stroke icons drawn in `html_ui.ICONS` and embedded as `<img src="data:image/svg+xml;base64,...">` (no font, no network).

**`[Kiểm tra]` tab motion.** In 1.67 `st.tabs` is react-aria: the DOM is `[data-testid="stTab"]` and `[data-testid="stTabPanel"]`; **only the selected panel is mounted** (`[data-baseweb="tab-panel"]` no longer exists). The rule `[data-testid="stTabPanel"] { animation: ll-tab-in 180ms }` (opacity 0 and 6 px down to rest), inside `@media (prefers-reduced-motion: no-preference)`, was counted with an `animationstart` listener:
- one click on a tab: exactly **1** start; back to the first tab: 1 more (2 in total);
- changing a selectbox or a pill inside the tab: **0** (the panel is not mounted again);
- `reduced_motion="reduce"`: **0**.
**The dashboard has no `st.tabs` at present**, so the rule has no effect there; it was verified on a probe page that loads the real `style.css`. Moving between sidebar pages and changing a filter animate nothing new.

Pill, segment and menu item change fill in 150 ms (`background-color`, `color`, `border-color`: the one exception to "only transform and opacity", asked for). Menu, pill and button icons move up 2 px on hover (transform). Not checked in Chrome, Firefox or Safari.

## Ranking page, second look (ui-style, 2026-11-24)
Display only; no query, formula or number changed. Hero (large light title with the session date), pills with a dark selected state (`#0B2B2F`, white text), 2x2 pastel cards coloured by BOARD (HOSE `--aqua-soft`, HNX `--alert-bg`, UPCOM `--watch-bg`; the four first rows of the displayed table, so they follow the filters and the sort), stacked bars of alert episodes per 30 minutes (stack = board, tallest column outlined) in a rounded right rail (`st.container(key="rail")`).
- `[Kiểm tra]` Streamlit's emotion CSS beats `button[data-variant][data-selected="true"]`: the selected pill needs `!important` on background, colour and border.
- `[Kiểm tra]` Entrance effects (`ll-rise`, `ll-grow`, `ll-pop`) are only under `.ll-enter`, which the page sets until the charts are drawn (the page runs twice at the start, with the same markup, so the effect is not cut). Measured in Edge on the main DB: they start at the first view and **not at all** after 5 filter changes; with `reduced_motion="reduce"` none start.
- Filter change on the main DB (2.1 GB, 23/11): 0.6 to 0.9 s until the cards show the new board.
- Contrast (WCAG), printed by `tests/test_ranking_v2.py -s`: ink on HOSE card 12.84, HNX card 11.41, UPCOM card 14.35; white on selected pill and peak tag 14.99; muted on rail card 6.75; ink on rail card 14.99; WATCH badge 6.11; ALERT badge 4.87 (all at least 4.5:1).
