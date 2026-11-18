# UI prototype (not the product)

**Static design mock-up. Sample data from the 2026-11-18 session, not live market data. This is not the product:
the product dashboard is the Streamlit app in `src/liquidity_lens/app/dashboard.py`.**

- `dashboard_prototype.html`: self-contained page (React, TypeScript, Tailwind CDN, Framer Motion, bundled). Open it in a
  browser; it needs network only for the Tailwind script and the Google font. It never calls any API.
- Numbers come from a copy of the collected database for 2026-11-18 (16 symbols, `extract.py`); `data.json` is not committed.
  Rebuild: `python extract.py <db copy> data.json`, `npm i react react-dom framer-motion lucide-react esbuild typescript`, `bash build.sh`.
- Differences from the product: no foreign-flow or sector views (no such data), "Phát lại phiên" replays recorded minutes,
  alert thresholds are provisional (calibrated in sample), buy/sell flag meaning of the `si` field is [Kiểm tra].
- OBI and z-score are descriptive indicators: not a price forecast, not investment advice.
