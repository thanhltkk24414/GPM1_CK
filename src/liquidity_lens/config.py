import os
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# Prices in quote/trade/market messages are multiplied by this factor to get VND. Real frames observed on
# 2026-11-17 carry prices already in dong (HPG 20850, FPT 49400), so the factor is 1.
# (The docs show 45.45-style samples; that was an assumption of 1000, now replaced by observation.)
QUOTE_PRICE_MULTIPLIER = 1

DB_PATH = Path(os.environ.get("LL_DB_PATH", "data/liquidity_lens.db"))

# Session flags treated as continuous matching (assumption: "LO", verify with real data).
CONTINUOUS_FLAGS = frozenset({"LO"})

# Fallback continuous-matching windows (local time), used only when a snapshot has no session flag.
# The SSI docs do not give them; the per-board windows below match the session flags observed in the collected data (docs/design.md).
CONTINUOUS_WINDOWS = (
    (time(9, 15), time(11, 30)),
    (time(13, 0), time(14, 30)),
)

# securitiesSummary pacing (scripts/reconcile_run.py). 2026-11-20: HTTP 429 after ~5 calls although X-RateLimit-Remaining was still 19.
# "5 requests per second" is the NEO API limit of the exam brief; the SSI docs only give X-RateLimit-Limit = 20.
# A per-second limit on SSI's side would explain it.
RECONCILE_MIN_INTERVAL_S = 1.5                   # pause between two calls
RECONCILE_429_WAITS_S = (2.0, 4.0, 8.0)          # waits before the 1st, 2nd and 3rd retry of one code after an HTTP 429

# Silence watchdog: during trading hours (collector.main.is_trading_time) this many seconds without any frame closes the connection and
# reconnects (event SILENCE_RECONNECT). 2026-11-20: 0 frames from 13:00 to 14:17 on a socket that looked open. 90 s was chosen.
SILENCE_RECONNECT_SECONDS = 90
# Own window of the watchdog (weekdays, local time): the auctions ATO 09:00-09:15 and ATC 14:30-14:45 are included because a dead connection
# there loses data too; after 14:45 and in the lunch break silence is normal. SILENCE_WARNING keeps collector.main.is_trading_time.
WATCHDOG_WINDOWS = ((time(9, 0), time(11, 30)), (time(13, 0), time(14, 45)))

# z of volume only when the 30-bar window before the bar holds at least this many bars with volume > 0 (finance.zscore.rolling_zscore
# min_nonzero). The volume series is sparse (44% zero bars on 2026-11-18): a window of almost only zeros has a tiny std and gives huge z.
# 8 was chosen from the sensitivity table for N = 3, 5, 8 (docs/design.md section 12); applied by materialize for volume only.
VOLUME_MIN_NONZERO_BARS = 8

# Amounts (VND) for the slippage estimate through the 3-level book (analytics/slippage.py): 100 million and 1 billion.
SLIPPAGE_NOTIONALS_VND = (100_000_000, 1_000_000_000)

# Default watchlist for the collector. HOSE symbols only: the fallback session windows are HOSE's.
DEFAULT_WATCHLIST = ("VIC", "HPG", "FPT")

# Board assumed for a watchlist symbol that has no market_ref. The real feed never sends market.<symbol>
# (observed 2026-11-17), so there is no per-symbol board; the watchlist is HOSE-only, which makes this safe.
DEFAULT_BOARD = "HOSE"

# Opening-auction match window: trades stamped inside [start, end) are the ATO match, not continuous trading.
# They stay in trade_tick but are excluded from the volume of a minute bar. Real data 2026-11-17: the match was
# stamped 09:15:00.005 for VIC, HPG, FPT, and the first continuous trades came at 09:15:01.649 or later.
# Over the six sessions no HOSE trade was stamped before 09:15:00 and the match sits inside this second.
OPENING_MATCH_WINDOW = (time(9, 15, 0), time(9, 15, 1))

# Boards the collector can handle.
BOARDS = ("HOSE", "HNX", "UPCOM")


# Fallback session schedule per board (local time), used only when a snapshot has no session flag.
# Source: HOSE and HNX trading regulations as looked up by the project owner. The session_flag table of the six sessions shows
# HOSE: ATO, LO, BREAK, ATC, C; HNX: LO, BREAK, ATC, C; UPCOM: LO, BREAK, C.
CONTINUOUS_WINDOWS_BY_BOARD = {
    "HOSE": CONTINUOUS_WINDOWS,                                    # 09:15-11:30, 13:00-14:30 (unchanged)
    "HNX": ((time(9, 0), time(11, 30)), (time(13, 0), time(14, 30))),
    "UPCOM": ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0))),
}
AUCTION_WINDOWS_BY_BOARD = {                                       # phase name -> windows; never continuous
    "HOSE": {"ATO": ((time(9, 0), time(9, 15)),), "ATC": ((time(14, 30), time(14, 45)),)},
    "HNX": {"ATC": ((time(14, 30), time(14, 45)),), "PLO": ((time(14, 45), time(15, 0)),)},   # no ATO
    "UPCOM": {},                                                   # no ATO / ATC
}


# ---------------------------------------------------------------------------------------------------- alert thresholds
# Alert thresholds are percentiles of the empirical |z| distribution of each metric (design.md section 2), not
# arbitrary constants: WATCH at the 95th percentile, ALERT at the 99th, computed separately for obi3, spread_bps and
# volume and pooled over the three boards (alert rates per board were within a similar range on 2026-11-18).
# Calibration sessions are listed here, not hardcoded in code. Thresholds are PROVISIONAL (calibrated in sample) until
# at least THRESHOLD_FINAL_MIN_SESSIONS calibration sessions have stored z-scores. OFFICIAL calibration (decided 25/11/2026, docs/design.md sections 2.1 and 18):
# the four sessions 18, 19, 23 and 25/11 (20/11 is a partial session, 24/11 is a market holiday); the alert rate is reported out of sample from 26/11.
# 25/11 is included although its symbol-level reconciliation matched 0 of 15 symbols: the difference is fully explained by the 13:00:00-13:01:42 gap (a relaxed condition, see design.md).
CALIBRATION_DATES = ("2026-11-18", "2026-11-19", "2026-11-23", "2026-11-25")
ALERT_WATCH_PERCENTILE = 0.95
ALERT_ALERT_PERCENTILE = 0.99
THRESHOLD_FINAL_MIN_SESSIONS = 4


# Relative sigma floor for the spread_bps z-score, one part of sigma_eff = max(sigma, SPREAD_SIGMA_FLOOR_REL * |mean|, SPREAD_SIGMA_FLOOR_TICKS * tick_bps).
# Spread is discrete (price steps), so a window often has ONE spread_abs value and a sigma that is only mid-price jitter
# (sigma/mean about 0.05%): one tick of change then gave z of 1000 to 3000. 10% was chosen from the 2026-11-18 data (design.md
# 2.2). The floor in price steps was added on 23/11/2026; OBI3 and volume have floors of their own too (all defined below).
SPREAD_SIGMA_FLOOR_REL = 0.10


# Rehearsal session (collector started late, a test of the pipeline): left out of the report tables by default.
REHEARSAL_DATES = ("2026-11-17",)


# Days with known lost data, shown as the note of the volume reconciliation table (analytics/validation.py).
# Source: docs/design.md section 12 (incident 2026-11-20: 0 frames from 13:00 to 14:17 on a socket that looked open).
KNOWN_DATA_LOSS = {"2026-11-20": "mất dữ liệu 13:00–14:18"}


# Ranking by slippage (app/view_logic.py): a symbol whose share of minute bars WITH a slippage number (three levels deep enough for the amount) is
# under this percentage is ranked last and shows "không đủ độ sâu", so a thin book cannot look good from the few minutes in which it happened to be deep.
SLIPPAGE_MIN_DEPTH_SHARE_PCT = 50.0


# ---------------------------------------------------------------------------------------------------- z-score method and alert rules (Task 3)
# Method of the rolling z-score of materialize: "standard" = (x - mean) / std (decision of the project owner, 23/11/2026, after comparing the three variants of
# docs/validation/zscore_methods_comparison.csv); "robust" = (x - median) / (1.4826 x MAD) over the same 30-bar window and 15-observation minimum is kept as an
# option: on a sparse series the MAD is almost 0 and robust z explodes (docs/design.md section 2.3). The name is ZSCORE_METHOD.
ZSCORE_METHOD = "standard"

# Floor of the divisor for volume, like SPREAD_SIGMA_FLOOR_REL for spread: sigma_eff = max(sigma, VOLUME_SIGMA_FLOOR_REL x |centre|, VOLUME_SIGMA_FLOOR_ABS),
# where the centre is the mean of the window with the "standard" method (the one applied) and its median with "robust".
# A thin symbol trades a few hundred shares a minute with almost no spread around that, so a sigma of a few shares makes any trade look enormous.
# The relative floor scales with the symbol; the absolute floor (shares) is the size under which a change is within the lot granularity (100 shares)
# and the noise of a thin symbol: 1,000 shares = 10 round lots (a lot is 100 shares), the table of docs/design.md section 2.3 shows its effect.
VOLUME_SIGMA_FLOOR_REL = 0.10
VOLUME_SIGMA_FLOOR_ABS = 1000.0

# Absolute floors of the divisor for OBI3 and spread_bps: the 10th percentile of the ROLLING sigma (sample std of the 30-bar window, at least 15 observations,
# same groups as the z-score) of the calibration session. Computed by scripts/compute_sigma_floors.py on 2026-11-23 from the session 2026-11-18
# (46,145 windows per metric). The spread floor is applied with the relative one: sigma_eff = max(sigma, SPREAD_SIGMA_FLOOR_REL x |mean|, this value).
SIGMA_FLOOR_SOURCE = {"computed_on": "2026-11-23", "session": "2026-11-18", "percentile": 0.10, "window": 30, "min_periods": 15}
OBI3_SIGMA_FLOOR_ABS = 0.05829
# Spread_bps: the p10 floor (0.01508 bps) was far under the relative floor (3 bps at a 30 bps spread) and 8.5% of the windows had sigma = 0, so p10 meant nothing.
# It is replaced (decision of the project owner, 23/11/2026) by a floor in price steps: sigma_eff = max(sigma, SPREAD_SIGMA_FLOOR_REL x |mean|, k x tick_bps) with
# tick_bps = tick_size(mid, board) / mid x 10^4 of the bar itself and k = SPREAD_SIGMA_FLOOR_TICKS. The spread moves in whole ticks, so z is about the number of ticks
# the spread widened against its usual level. docs/design.md section 2.3.
SPREAD_SIGMA_FLOOR_ABS_BPS = 0.0
SPREAD_SIGMA_FLOOR_TICKS = 1.0

# An ALERT needs |z| at or above the ALERT threshold in this many consecutive minutes of the same symbol and metric; a single minute is only a WATCH.
ALERT_MIN_CONSECUTIVE_MINUTES = 2

# No alert at all (neither WATCH nor ALERT) while the cumulative traded value of the symbol in the session, up to the end of the alert minute, is under
# this many VND (ATO and ATC included, like the "GTGD" of the dashboard): below it a z-score of a thin symbol says little.
ALERT_MIN_CUM_TRADE_VALUE_VND = 500_000_000


# ---------------------------------------------------------------------------------------------------- connection status of the dashboard (Task 4)
# Local hours (Monday to Friday) of the status "Đang nhận dữ liệu / Mất kết nối" (morning and afternoon), the lunch break lies between the two. A public holiday is not
# known and counts as a trading day. 09:00 is the start of the ATO of HOSE and of the session of HNX and UPCOM; 15:00 is the end of the UPCOM and HNX sessions.
STATUS_SESSIONS = ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0)))
# The newest frame of raw_message older than this many seconds, inside a session, means the connection is lost or the collector has stopped. On the 4 collected days
# every minute of 09:00-11:30 and 13:00-14:45 had frames (the quietest, 14:37 of 23/11, had 733) except 13:00-14:17 of 20/11, the incident of docs/design.md section 12.
STATUS_STALE_SECONDS = 60


# Days on which the exchanges are closed although it is a weekday. The dashboard shows "Ngày nghỉ lễ, thị trường không giao dịch" instead of "Mất kết nối / collector dừng".
# Source of 2026-11-24, Ngày Văn hóa Việt Nam: given by the project owner on 2026-11-24 (the DB of that day holds only collector events, no frame). There is no official
# holiday calendar in this repository: add other days here; a holiday that is not listed is treated as a trading day.
MARKET_HOLIDAYS = {"2026-11-24": "Ngày Văn hóa Việt Nam"}
