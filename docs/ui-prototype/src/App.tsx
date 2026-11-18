import { AnimatePresence, LayoutGroup, motion, MotionConfig, type Variants } from "framer-motion";
import {
  Activity,
  BarChart3,
  BookOpen,
  ChevronsLeft,
  ChevronsRight,
  Info,
  Moon,
  Pause,
  Play,
  Radar,
  RotateCcw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Sun,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatedNumber, IntradayChart, MiniLine, Spark } from "./ui";
import {
  Board,
  buyShare,
  clock,
  compact,
  cumulative,
  DATA,
  fmt,
  fmt1,
  METRIC_LABEL,
  NM,
  Sym,
  zText,
} from "./lib";

type Theme = "light" | "dark";
type Nav = "screener" | "detail" | "alerts" | "methods";
type SortKey = "symbol" | "price" | "qty" | "val" | "spread" | "buy" | "eps";
type Preset = "all" | "tight" | "deep" | "volup" | "big" | "buyers";

const BOARDS: Board[] = ["HOSE", "HNX", "UPCOM"];
const PRESETS: { id: Preset; label: string }[] = [
  { id: "all", label: "Tất cả" },
  { id: "tight", label: "Spread chặt (< 15 bps)" },
  { id: "deep", label: "Độ sâu 3 mức lớn" },
  { id: "volup", label: "Có volume tăng bất thường" },
  { id: "big", label: "Khớp lớn ≥ 1 tỷ (≥ 15% GTGD)" },
  { id: "buyers", label: "Cờ mua ≥ 45%" },
];
const NAV_ITEMS: { id: Nav; label: string; icon: typeof BarChart3 }[] = [
  { id: "screener", label: "Xếp hạng thanh khoản", icon: BarChart3 },
  { id: "detail", label: "Chi tiết mã", icon: Activity },
  { id: "alerts", label: "Cảnh báo", icon: ShieldAlert },
  { id: "methods", label: "Phương pháp và giới hạn", icon: BookOpen },
];

const stagger: Variants = { show: { transition: { staggerChildren: 0.06 } } };
const rise: Variants = { hidden: { opacity: 0, y: 16 }, show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: "easeOut" } } };

const depthOf = (s: Sym) => s.depthBid + s.depthAsk;
const sortedDepth = [...DATA.symbols].map(depthOf).sort((a, b) => a - b);
const DEEP_CUT = sortedDepth[Math.floor(sortedDepth.length * 0.66)];

const PRESET_TEST: Record<Preset, (s: Sym) => boolean> = {
  all: () => true,
  tight: (s) => s.spreadMed < 15,
  deep: (s) => depthOf(s) >= DEEP_CUT,
  volup: (s) => s.nVolEp > 0,
  big: (s) => s.sizeShare[0] >= 15,
  buyers: (s) => buyShare(s) >= 45,
};

const BOARD_TONE: Record<Board, string> = { HOSE: "var(--accent)", HNX: "var(--accent-2)", UPCOM: "var(--warn)" };

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      const attr = document.documentElement.getAttribute("data-theme");
      if (attr === "dark" || attr === "light") return attr;
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    } catch {
      return "light";
    }
  });
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "light" ? "dark" : "light"))];
}

function Card({ className = "", children, hover = true, ...rest }: React.ComponentProps<typeof motion.div> & { hover?: boolean }) {
  return (
    <motion.div
      variants={rise}
      whileHover={hover ? { y: -5, transition: { duration: 0.2 } } : undefined}
      className={`card rounded-3xl ${className}`}
      {...rest}
    >
      {children}
    </motion.div>
  );
}

function Chip({ children, tone = "muted" }: { children: React.ReactNode; tone?: "muted" | "pos" | "neg" | "warn" | "accent" }) {
  const color = { muted: "var(--muted)", pos: "var(--pos)", neg: "var(--neg)", warn: "var(--warn)", accent: "var(--accent)" }[tone];
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold"
      style={{ color, background: `color-mix(in srgb, ${color} 14%, transparent)` }}
    >
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------------------------------------ sidebar */
function Sidebar({ nav, onNav, collapsed, onToggle }: { nav: Nav; onNav: (n: Nav) => void; collapsed: boolean; onToggle: () => void }) {
  return (
    <aside className="card sticky top-4 hidden h-[calc(100vh-2rem)] flex-col rounded-3xl p-3 lg:flex" style={{ width: collapsed ? 76 : 244, transition: "width .25s ease" }}>
      <div className="flex items-center gap-3 px-2 py-3">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl text-white" style={{ background: "linear-gradient(135deg,var(--accent),var(--accent-2))" }}>
          <Radar size={20} aria-hidden="true" />
        </div>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <p className="truncate text-[15px] font-bold">Liquidity Lens</p>
            <p className="truncate text-[11px] text-[color:var(--muted)]">Giám sát thanh khoản</p>
          </div>
        )}
      </div>
      <nav className="mt-4 flex flex-col gap-1" aria-label="Điều hướng">
        <LayoutGroup id="nav">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = nav === id;
            return (
              <button
                key={id}
                onClick={() => onNav(id)}
                title={label}
                aria-current={active ? "page" : undefined}
                className="relative flex items-center gap-3 rounded-2xl px-3 py-2.5 text-left text-[13px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
                style={{ color: active ? "#fff" : "var(--muted)" }}
              >
                {active && (
                  <motion.span
                    layoutId="activeNav"
                    className="absolute inset-0 rounded-2xl"
                    style={{ background: "linear-gradient(135deg,var(--accent),var(--accent-deep))", boxShadow: "0 8px 20px -8px var(--accent)" }}
                    transition={{ type: "spring", stiffness: 420, damping: 34 }}
                  />
                )}
                <Icon size={18} className="relative shrink-0" aria-hidden="true" />
                {!collapsed && <span className="relative truncate">{label}</span>}
              </button>
            );
          })}
        </LayoutGroup>
      </nav>
      <div className="mt-auto flex flex-col gap-3">
        {!collapsed && (
          <div className="rounded-2xl p-3.5 text-[12px] leading-relaxed" style={{ background: "color-mix(in srgb, var(--accent) 10%, transparent)", border: "1px solid color-mix(in srgb, var(--accent) 28%, transparent)" }}>
            <p className="font-bold" style={{ color: "var(--accent)" }}>Dữ liệu thu thật, bản tĩnh</p>
            <p className="mt-1 text-[color:var(--muted)]">Phiên 18/11/2026, khung cuối lúc 15:00:05. Collector đã dừng; bản thử này không gọi mạng.</p>
          </div>
        )}
        <button
          onClick={onToggle}
          className="flex items-center justify-center gap-2 rounded-2xl py-2 text-xs font-semibold text-[color:var(--muted)] outline-none hover:bg-black/5 focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
          aria-label={collapsed ? "Mở rộng thanh bên" : "Thu gọn thanh bên"}
        >
          {collapsed ? <ChevronsRight size={16} /> : <><ChevronsLeft size={16} /> Thu gọn</>}
        </button>
      </div>
    </aside>
  );
}

/* ------------------------------------------------------------------------------------------------ header */
function Header(props: {
  theme: Theme;
  onTheme: () => void;
  query: string;
  setQuery: (q: string) => void;
  replay: { on: boolean; minute: number };
  onReplay: () => void;
  searchRef: React.RefObject<HTMLInputElement>;
}) {
  const { theme, onTheme, query, setQuery, replay, onReplay, searchRef } = props;
  const live = replay.on && replay.minute < NM - 1;
  return (
    <header className="flex flex-wrap items-center gap-3">
      <div className="card flex items-center gap-2.5 rounded-full px-4 py-2 text-[13px] font-semibold">
        <span className="relative flex h-2.5 w-2.5">
          {live && <span className="absolute inline-flex h-full w-full animate-ping rounded-full opacity-60" style={{ background: "var(--pos)" }} />}
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full" style={{ background: live ? "var(--pos)" : "var(--muted)" }} />
        </span>
        {live ? `Đang phát lại phiên 18/11 · ${clock(replay.minute)}` : "Phiên 18/11/2026 · đã đóng cửa 15:00"}
      </div>
      <div className="card hidden items-center gap-2 rounded-full px-4 py-2 text-[13px] 2xl:flex">
        <span className="text-[color:var(--muted)]">{fmt(DATA.nSymbols)} mã</span>
        <span className="opacity-30">|</span>
        <span className="font-semibold">HOSE {DATA.boardSymbols.HOSE} · HNX {DATA.boardSymbols.HNX} · UPCOM {DATA.boardSymbols.UPCOM}</span>
      </div>
      <label className="card order-last flex min-w-[240px] flex-1 items-center gap-2 rounded-full px-4 py-2.5 md:order-none" htmlFor="search">
        <Search size={16} className="shrink-0 text-[color:var(--muted)]" aria-hidden="true" />
        <input
          id="search"
          ref={searchRef}
          value={query}
          onChange={(e) => setQuery(e.target.value.toUpperCase())}
          placeholder="Tìm mã cổ phiếu (vd: FPT, SSI)…"
          className="w-full min-w-0 bg-transparent text-[13px] outline-none placeholder:text-[color:var(--muted)]"
          autoComplete="off"
        />
        <kbd className="hidden rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-[color:var(--muted)] sm:block" style={{ background: "var(--chip)" }}>Ctrl K</kbd>
      </label>
      <button
        onClick={onReplay}
        className="card flex items-center gap-2 rounded-full px-4 py-2.5 text-[13px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
        style={replay.on ? { color: "var(--accent)" } : undefined}
        aria-pressed={replay.on}
      >
        {live ? <Pause size={15} /> : <Play size={15} />}
        Phát lại phiên
      </button>
      <button
        onClick={onTheme}
        className="card grid h-10 w-10 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
        aria-label={theme === "light" ? "Chuyển sang giao diện tối" : "Chuyển sang giao diện sáng"}
      >
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={theme} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.2 }}>
            {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
          </motion.span>
        </AnimatePresence>
      </button>
    </header>
  );
}

/* ------------------------------------------------------------------------------------------------ KPI row */
function Kpis({ minute }: { minute: number }) {
  const blocks = DATA.valueBlock;
  const upto = (minute + 1) / 30;
  const cumVal = blocks.reduce((acc, v, i) => acc + v * Math.max(0, Math.min(1, upto - i)), 0);
  const contTotal = blocks.reduce((a, b) => a + b, 0);
  const auctionBn = DATA.totalValueBn - contTotal;
  const cumSpark = blocks.map((_, i) => blocks.slice(0, i + 1).reduce((a, b) => a + b, 0));
  const b = DATA.sideB;
  const s = DATA.sideS;
  const bp = (b / (b + s)) * 100;
  const hoseSpread = DATA.spreadBlock.HOSE;
  return (
    <motion.section variants={stagger} className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Chỉ số tổng hợp">
      <Card className="flex flex-col gap-2 p-5">
        <p className="text-[12px] font-semibold text-[color:var(--muted)]">GTGD khớp liên tục, toàn thị trường</p>
        <p className="text-[28px] font-bold leading-none"><AnimatedNumber value={cumVal} format={(n) => fmt(n)} /> <span className="text-base font-semibold text-[color:var(--muted)]">tỷ</span></p>
        <div className="flex flex-wrap items-center gap-1.5"><Chip tone="muted">1 phiên dữ liệu</Chip><Chip tone="accent">+ {fmt(auctionBn)} tỷ khớp định kỳ</Chip></div>
        <Spark values={cumSpark} stroke="var(--accent)" className="mt-auto w-full" height={40} />
      </Card>
      <Card className="flex flex-col gap-2 p-5">
        <p className="text-[12px] font-semibold text-[color:var(--muted)]">Mã có cảnh báo thống kê</p>
        <p className="text-[28px] font-bold leading-none"><AnimatedNumber value={DATA.nAlertSymbols} format={(n) => fmt(n)} /> <span className="text-base font-semibold text-[color:var(--muted)]">mã · {fmt(DATA.nEpisodes)} đợt</span></p>
        <div className="flex flex-wrap items-center gap-1.5"><Chip tone="warn">ngưỡng tạm thời</Chip><Chip tone="muted">{fmt(DATA.nAlertSev)} cảnh báo mức ALERT</Chip></div>
        <Spark values={DATA.epBlock} bars stroke="var(--accent-2)" className="mt-auto w-full" height={40} />
      </Card>
      <Card className="relative flex flex-col gap-2 overflow-hidden p-5" style={{ background: "var(--kpi-hero)", color: "#fff", border: "1px solid transparent" }}>
        <p className="text-[12px] font-semibold opacity-80">Khớp theo cờ mua (si = B)</p>
        <p className="text-[28px] font-bold leading-none"><AnimatedNumber value={bp} format={(n) => `${fmt1(n)}%`} /></p>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
          <span className="rounded-full bg-white/20 px-2 py-0.5">Mua {compact(b)} cp</span>
          <span className="rounded-full bg-white/20 px-2 py-0.5">Bán {compact(s)} cp</span>
        </div>
        <p className="mt-auto text-[11px] leading-snug opacity-80">[Kiểm tra] chưa xác minh trường si có nghĩa là mua/bán chủ động.</p>
        <div className="mt-1 flex h-2 overflow-hidden rounded-full bg-white/25"><motion.div className="h-full bg-white" initial={{ width: 0 }} animate={{ width: `${bp}%` }} transition={{ duration: 0.9 }} /></div>
      </Card>
      <Card className="flex flex-col gap-2 p-5">
        <p className="text-[12px] font-semibold text-[color:var(--muted)]">Spread trung vị theo sàn (bps)</p>
        <p className="text-[28px] font-bold leading-none"><AnimatedNumber value={DATA.medianSpread.HOSE} format={(n) => fmt1(n)} /> <span className="text-base font-semibold text-[color:var(--muted)]">HOSE</span></p>
        <div className="flex flex-wrap items-center gap-1.5"><Chip tone="muted">HNX {fmt1(DATA.medianSpread.HNX)}</Chip><Chip tone="muted">UPCOM {fmt1(DATA.medianSpread.UPCOM)}</Chip></div>
        <Spark values={hoseSpread} stroke="var(--accent)" className="mt-auto w-full" height={40} />
      </Card>
    </motion.section>
  );
}

/* ------------------------------------------------------------------------------------------------ filters */
interface Filters { preset: Preset; boards: Board[]; minVal: number; minEp: number }
const INITIAL: Filters = { preset: "all", boards: [...BOARDS], minVal: 0, minEp: 0 };

function FilterBar({ f, setF, shown }: { f: Filters; setF: (f: Filters) => void; shown: number }) {
  const [spin, setSpin] = useState(0);
  const toggleBoard = (b: Board) =>
    setF({ ...f, boards: f.boards.includes(b) ? (f.boards.length > 1 ? f.boards.filter((x) => x !== b) : f.boards) : [...f.boards, b] });
  return (
    <Card hover={false} className="flex flex-col gap-4 p-5" aria-label="Bộ lọc thanh khoản">
      <div className="flex flex-wrap items-center gap-2">
        <SlidersHorizontal size={16} className="text-[color:var(--muted)]" aria-hidden="true" />
        <h2 className="mr-2 text-[14px] font-bold">Bộ lọc thanh khoản đa tầng</h2>
        <LayoutGroup id="presets">
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Bộ lọc nhanh">
            {PRESETS.map((p) => {
              const active = f.preset === p.id;
              return (
                <button
                  key={p.id}
                  onClick={() => setF({ ...f, preset: p.id })}
                  aria-pressed={active}
                  className="relative rounded-full px-3 py-1.5 text-[12px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
                  style={{ color: active ? "#fff" : "var(--muted)", background: active ? "transparent" : "var(--chip)" }}
                >
                  {active && <motion.span layoutId="presetPill" className="absolute inset-0 rounded-full" style={{ background: "linear-gradient(135deg,var(--accent),var(--accent-deep))" }} transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                  <span className="relative">{p.label}</span>
                </button>
              );
            })}
          </div>
        </LayoutGroup>
      </div>
      <div className="grid grid-cols-1 items-end gap-4 md:grid-cols-2 xl:grid-cols-[auto_1fr_auto_auto]">
        <div>
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[color:var(--muted)]">Sàn giao dịch</p>
          <div className="flex gap-1.5">
            {BOARDS.map((b) => {
              const on = f.boards.includes(b);
              return (
                <button key={b} onClick={() => toggleBoard(b)} aria-pressed={on} className="rounded-full px-3.5 py-1.5 text-[12px] font-bold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
                  style={{ color: on ? BOARD_TONE[b] : "var(--muted)", background: on ? `color-mix(in srgb, ${BOARD_TONE[b]} 16%, transparent)` : "var(--chip)", border: `1px solid ${on ? BOARD_TONE[b] : "transparent"}` }}>
                  {b}
                </button>
              );
            })}
          </div>
        </div>
        <div className="min-w-0">
          <label htmlFor="minval" className="mb-1.5 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[color:var(--muted)]">
            <span>GTGD liên tục tối thiểu</span><span className="tabular-nums normal-case text-[color:var(--fg)]">{f.minVal} tỷ</span>
          </label>
          <input id="minval" type="range" min={0} max={600} step={10} value={f.minVal} onChange={(e) => setF({ ...f, minVal: Number(e.target.value) })} className="range w-full" />
        </div>
        <div>
          <label htmlFor="minep" className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wider text-[color:var(--muted)]">Đợt cảnh báo tối thiểu</label>
          <select id="minep" value={f.minEp} onChange={(e) => setF({ ...f, minEp: Number(e.target.value) })} className="w-full rounded-xl px-3 py-2 text-[13px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]" style={{ background: "var(--chip)", color: "var(--fg)" }}>
            {[0, 5, 10, 15].map((n) => <option key={n} value={n}>{n === 0 ? "Tất cả" : `≥ ${n} đợt`}</option>)}
          </select>
        </div>
        <button
          onClick={() => { setF(INITIAL); setSpin((n) => n + 1); }}
          className="flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-[13px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
          style={{ background: "var(--chip)" }}
        >
          <motion.span animate={{ rotate: spin * -360 }} transition={{ duration: 0.5 }} className="inline-flex"><RotateCcw size={15} /></motion.span>
          Đặt lại · <span className="tabular-nums">{shown}</span> mã
        </button>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ table */
interface Row { s: Sym; price: number; qty: number; val: number; chg: number; buy: number }
const COLS = "grid-cols-[minmax(128px,1.3fr)_84px_78px_80px_72px_132px_96px_124px]";

function SortHead({ label, k, sort, onSort, right = false }: { label: string; k: SortKey; sort: { key: SortKey; dir: 1 | -1 }; onSort: (k: SortKey) => void; right?: boolean }) {
  const active = sort.key === k;
  return (
    <button onClick={() => onSort(k)} className={`flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider outline-none focus-visible:underline ${right ? "justify-end" : ""}`} style={{ color: active ? "var(--accent)" : "var(--muted)" }} aria-label={`Sắp xếp theo ${label}`}>
      {label}{active ? (sort.dir === -1 ? " ↓" : " ↑") : ""}
    </button>
  );
}

function Screener(props: { rows: Row[]; sort: { key: SortKey; dir: 1 | -1 }; onSort: (k: SortKey) => void; onOpen: (s: string) => void; flash: Record<string, "up" | "down">; highlight: string | null }) {
  const { rows, sort, onSort, onOpen, flash, highlight } = props;
  return (
    <Card hover={false} className="overflow-hidden p-0" aria-label="Bảng xếp hạng thanh khoản">
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 pb-3 pt-5">
        <div>
          <h2 className="text-[16px] font-bold">Xếp hạng thanh khoản</h2>
          <p className="text-[12px] text-[color:var(--muted)]">16 mã mẫu lấy từ dữ liệu thu thật 18/11; KL và GTGD là khớp liên tục (không gồm ATO/ATC).</p>
        </div>
        <Chip tone="muted"><AnimatedNumber value={rows.length} format={(n) => String(Math.round(n))} /> / {DATA.symbols.length} mã</Chip>
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[900px]" role="table">
          <div role="row" className={`grid ${COLS} items-center gap-3 border-y px-5 py-2.5`} style={{ borderColor: "var(--line)" }}>
            <SortHead label="Mã · sàn" k="symbol" sort={sort} onSort={onSort} />
            <SortHead label="Giá cuối" k="price" sort={sort} onSort={onSort} right />
            <SortHead label="KL khớp" k="qty" sort={sort} onSort={onSort} right />
            <SortHead label="GTGD (tỷ)" k="val" sort={sort} onSort={onSort} right />
            <SortHead label="Spread" k="spread" sort={sort} onSort={onSort} right />
            <SortHead label="Cờ mua / bán" k="buy" sort={sort} onSort={onSort} />
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[color:var(--muted)]">Trong phiên</span>
            <SortHead label="Bất thường" k="eps" sort={sort} onSort={onSort} />
          </div>
          <motion.div variants={stagger} initial="hidden" animate="show">
            <AnimatePresence initial={false}>
              {rows.map(({ s, price, qty, val, chg, buy }) => {
                const fl = flash[s.symbol];
                return (
                  <motion.div
                    key={s.symbol}
                    layout
                    variants={rise}
                    exit={{ opacity: 0, scale: 0.97, transition: { duration: 0.15 } }}
                    role="row"
                    tabIndex={0}
                    onClick={() => onOpen(s.symbol)}
                    onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onOpen(s.symbol))}
                    className={`row grid ${COLS} cursor-pointer items-center gap-3 px-5 py-3 text-[13px] outline-none`}
                    style={{ borderBottom: "1px solid var(--line)", boxShadow: highlight === s.symbol ? "inset 0 0 0 2px var(--accent)" : undefined }}
                  >
                    <div className="flex min-w-0 items-center gap-3" role="cell">
                      <span className="grid h-9 min-w-9 shrink-0 place-items-center rounded-xl px-1 text-[10.5px] font-bold" title={`Hạng thanh khoản #${s.rank} / ${fmt(DATA.nSymbols)}`} style={{ background: `color-mix(in srgb, ${BOARD_TONE[s.board]} 16%, transparent)`, color: BOARD_TONE[s.board] }}>#{s.rank}</span>
                      <div className="min-w-0 leading-tight"><p className="font-bold">{s.symbol}</p><p className="text-[11px] text-[color:var(--muted)]">{s.board}</p></div>
                    </div>
                    <div className="text-right leading-tight tabular-nums" role="cell">
                      <p className={`font-semibold ${fl ? (fl === "up" ? "flash-up" : "flash-down") : ""}`}>{fmt(price)}</p>
                      <p className="text-[11px] font-semibold" style={{ color: chg >= 0 ? "var(--pos)" : "var(--neg)" }}>{chg >= 0 ? "▲" : "▼"} {fmt1(Math.abs(chg))}%</p>
                    </div>
                    <div className="text-right tabular-nums" role="cell">{compact(qty)}</div>
                    <div className="text-right font-semibold tabular-nums" role="cell">{fmt1(val)}</div>
                    <div className="text-right tabular-nums" role="cell">{fmt1(s.spreadMed)}<span className="text-[10px] text-[color:var(--muted)]"> bps</span></div>
                    <div role="cell">
                      <div className="flex h-2 overflow-hidden rounded-full" style={{ background: "var(--chip)" }}>
                        <motion.div className="h-full" style={{ background: "var(--pos)" }} animate={{ width: `${buy}%` }} transition={{ duration: 0.6 }} />
                        <motion.div className="h-full" style={{ background: "var(--neg)" }} animate={{ width: `${100 - buy}%` }} transition={{ duration: 0.6 }} />
                      </div>
                      <p className="mt-1 text-[11px] tabular-nums text-[color:var(--muted)]">{fmt(buy)}% mua · {fmt(100 - buy)}% bán</p>
                    </div>
                    <div role="cell"><Spark values={s.price} stroke={chg >= 0 ? "var(--pos)" : "var(--neg)"} height={30} className="w-full" /></div>
                    <div className="flex flex-wrap items-center gap-1" role="cell">
                      <Chip tone={s.nAlertSev ? "warn" : "muted"}>{s.nEpisodes} đợt</Chip>
                      {s.nVolEp > 0 && <Chip tone="accent">KL↑ {s.nVolEp}</Chip>}
                    </div>
                  </motion.div>
                );
              })}
            </AnimatePresence>
          </motion.div>
          {rows.length === 0 && <p className="px-5 py-10 text-center text-[13px] text-[color:var(--muted)]">Không có mã nào khớp bộ lọc. Nới bộ lọc hoặc bấm Đặt lại.</p>}
        </div>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ right panel */
function Orb() {
  return (
    <div className="relative mx-auto grid h-24 w-24 place-items-center" aria-hidden="true">
      <motion.div className="absolute inset-0 rounded-full blur-xl" style={{ background: "radial-gradient(circle,var(--accent),var(--accent-2))" }} animate={{ scale: [1, 1.25, 1], opacity: [0.55, 0.9, 0.55] }} transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }} />
      <motion.div className="relative h-14 w-14 rounded-full" style={{ background: "radial-gradient(circle at 30% 28%,#fff 0%,var(--accent) 38%,var(--accent-2) 100%)", boxShadow: "0 0 30px var(--accent)" }} animate={{ scale: [1, 1.08, 1] }} transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }} />
    </div>
  );
}

function RightPanel({ onPick, alertsRef }: { onPick: (s: string) => void; alertsRef: React.RefObject<HTMLDivElement> }) {
  const tot = DATA.boardValueBn.HOSE + DATA.boardValueBn.HNX + DATA.boardValueBn.UPCOM;
  return (
    <motion.aside variants={stagger} className="flex flex-col gap-4" aria-label="Bất thường thống kê">
      <Card hover={false} className="p-5">
        <Orb />
        <p className="mt-2 text-center text-[13px] font-bold">Radar bất thường thống kê</p>
        <p className="text-center text-[12px] text-[color:var(--muted)]">Đã quét {fmt(DATA.nSymbols)} mã · dữ liệu tĩnh 18/11</p>
      </Card>
      <div ref={alertsRef} className="scroll-mt-4">
        <Card hover={false} className="p-5">
          <div className="mb-3 flex items-center justify-between"><h2 className="text-[14px] font-bold">Đợt cảnh báo nổi bật</h2><Chip tone="warn">ngưỡng tạm thời</Chip></div>
          <div className="flex flex-col gap-2.5">
            {DATA.topEpisodes.map((e, i) => (
              <motion.button
                key={`${e.symbol}${e.start}${e.metric}`}
                whileHover={{ y: -3, transition: { duration: 0.2 } }}
                onClick={() => onPick(e.symbol)}
                className="rounded-2xl p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]"
                style={{ background: "var(--chip)", border: "1px solid var(--line)" }}
                initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.3 + i * 0.05 }}
              >
                <div className="flex items-center justify-between gap-2"><span className="text-[13px] font-bold">{e.symbol}</span><Chip tone={e.sev === "ALERT" ? "warn" : "muted"}>{e.sev}</Chip></div>
                <p className="mt-1 text-[12px] leading-snug text-[color:var(--muted)]">{METRIC_LABEL[e.metric]}: z = <span className="font-semibold tabular-nums text-[color:var(--fg)]">{zText(e.peakZ)}</span>, {e.start === e.end ? `lúc ${e.start}` : `${e.start} đến ${e.end}`} ({e.n} cảnh báo)</p>
              </motion.button>
            ))}
          </div>
          <p className="mt-3 text-[11px] leading-snug text-[color:var(--muted)]">Mỗi mã lấy tối đa 3 đợt có |z| lớn nhất theo chỉ số. z của spread rất lớn khi spread đứng yên rồi nhảy (σ gần 0); hiển thị cắt ở ±99.</p>
        </Card>
      </div>
      <Card hover={false} className="p-5">
        <h2 className="mb-3 text-[14px] font-bold">GTGD theo sàn (gồm ATO/ATC)</h2>
        <div className="flex flex-col gap-3">
          {BOARDS.map((b, i) => {
            const v = DATA.boardValueBn[b];
            const pct = (v / tot) * 100;
            return (
              <div key={b}>
                <div className="mb-1 flex justify-between text-[12px]"><span className="font-semibold">{b} <span className="font-normal text-[color:var(--muted)]">· {DATA.boardSymbols[b]} mã</span></span><span className="tabular-nums">{fmt(v)} tỷ · {fmt1(pct)}%</span></div>
                <div className="h-2 overflow-hidden rounded-full" style={{ background: "var(--chip)" }}><motion.div className="h-full rounded-full" style={{ background: BOARD_TONE[b] }} initial={{ width: 0 }} animate={{ width: `${Math.max(pct, 1.5)}%` }} transition={{ duration: 0.9, delay: 0.2 + i * 0.1 }} /></div>
              </div>
            );
          })}
        </div>
      </Card>
      <Card hover={false} className="flex gap-3 p-4 text-[11.5px] leading-relaxed text-[color:var(--muted)]">
        <Info size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>Công cụ phân tích học thuật, không phải khuyến nghị đầu tư. OBI và z-score là chỉ báo mô tả, không dự báo giá, không khuyến nghị mua hoặc bán.</p>
      </Card>
    </motion.aside>
  );
}

/* ------------------------------------------------------------------------------------------------ drawer */
function Drawer({ s, onClose }: { s: Sym; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeRef.current?.focus();
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);
  const c = cumulative(s, NM - 1);
  const chg = ((s.lastPrice - s.firstPrice) / s.firstPrice) * 100;
  const buy = buyShare(s);
  const sizeLabels = ["Khớp lớn (≥ 1 tỷ mỗi lần khớp)", "Khớp vừa (100 tr đến 1 tỷ mỗi lần khớp)", "Khớp nhỏ (< 100 tr mỗi lần khớp)"];
  const accent = chg >= 0 ? "var(--pos)" : "var(--neg)";
  return (
    <>
      <motion.div className="fixed inset-0 z-40 bg-black/40 backdrop-blur-[2px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
      <motion.aside role="dialog" aria-modal="true" aria-label={`Chi tiết ${s.symbol}`} className="drawer fixed inset-y-0 right-0 z-50 w-full max-w-[640px] overflow-y-auto p-5 sm:p-7" initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }} transition={{ type: "spring", stiffness: 320, damping: 34 }}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2"><h2 className="text-2xl font-bold">{s.symbol}</h2><Chip tone="accent">{s.board}</Chip><Chip tone="muted">hạng #{s.rank} / {fmt(DATA.nSymbols)}</Chip></div>
            <p className="mt-1 text-[13px] tabular-nums text-[color:var(--muted)]">Giá khớp cuối {fmt(s.lastPrice)} VND ·{" "}<span style={{ color: accent }}>{chg >= 0 ? "▲" : "▼"} {fmt1(Math.abs(chg))}% so với giá khớp đầu phiên</span></p>
          </div>
          <button ref={closeRef} onClick={onClose} className="grid h-10 w-10 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--accent)]" style={{ background: "var(--chip)" }} aria-label="Đóng"><X size={18} /></button>
        </div>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["KL liên tục", compact(c.qty) + " cp"],
            ["GTGD liên tục", fmt1(c.val) + " tỷ"],
            ["Spread trung vị", fmt1(s.spreadMed) + " bps"],
            ["Số thanh phút", fmt(s.nBars)],
          ].map(([k, v]) => (
            <div key={k} className="rounded-2xl p-3" style={{ background: "var(--chip)" }}><p className="text-[11px] text-[color:var(--muted)]">{k}</p><p className="text-[15px] font-bold tabular-nums">{v}</p></div>
          ))}
        </div>
        <h3 className="mb-1 mt-6 text-[13px] font-bold">Giá khớp và khối lượng theo phút</h3>
        <IntradayChart price={s.price} vol={s.vol} zvol={s.zvol} accent={accent} />
        <p className="text-[11px] text-[color:var(--muted)]">Chỉ khớp liên tục. Khớp định kỳ: {compact(s.qtyAuction)} cp (ATO/ATC) không nằm trong biểu đồ và chỉ số.</p>
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div><h3 className="mb-1 text-[13px] font-bold">spread_bps theo phút</h3><MiniLine values={s.spread} color="var(--accent)" /></div>
          <div><h3 className="mb-1 text-[13px] font-bold">OBI3 theo phút <span className="font-normal text-[color:var(--muted)]">(mô tả, [-1, 1])</span></h3><MiniLine values={s.obi} color="var(--accent-2)" zero domain={[-1, 1]} /></div>
        </div>
        <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <h3 className="mb-2 text-[13px] font-bold">Cơ cấu theo giá trị mỗi lần khớp</h3>
            {sizeLabels.map((l, i) => (
              <div key={l} className="mb-2.5">
                <div className="mb-1 flex justify-between text-[12px]"><span>{l}</span><span className="tabular-nums font-semibold">{fmt1(s.sizeShare[i])}%</span></div>
                <div className="h-2 overflow-hidden rounded-full" style={{ background: "var(--chip)" }}><motion.div className="h-full rounded-full" style={{ background: ["var(--accent)", "var(--accent-2)", "var(--warn)"][i] }} initial={{ width: 0 }} animate={{ width: `${s.sizeShare[i]}%` }} transition={{ duration: 0.8, delay: i * 0.08 }} /></div>
              </div>
            ))}
            <p className="text-[11px] text-[color:var(--muted)]">[Kiểm tra] mỗi bản tin trade được coi là một lần khớp, không phải một lệnh đặt. Cờ mua / bán: {fmt(buy)}% / {fmt(100 - buy)}% theo khối lượng (trường si, [Kiểm tra]).</p>
          </div>
          <div>
            <h3 className="mb-2 text-[13px] font-bold">Sổ lệnh 3 mức (cuối phiên liên tục)</h3>
            <div className="grid grid-cols-[1fr_1fr] gap-x-3 text-[12px] tabular-nums">
              <p className="mb-1 text-[11px] font-semibold uppercase text-[color:var(--muted)]">Bid</p><p className="mb-1 text-right text-[11px] font-semibold uppercase text-[color:var(--muted)]">Ask</p>
              {s.book.map(([bp, bq, ap, aq], i) => (
                <div key={i} className="contents">
                  <div className="flex justify-between rounded-l-lg px-2 py-1" style={{ background: "color-mix(in srgb, var(--pos) 12%, transparent)" }}><span>{fmt(bp)}</span><span className="font-semibold">{compact(bq)}</span></div>
                  <div className="flex justify-between rounded-r-lg px-2 py-1" style={{ background: "color-mix(in srgb, var(--neg) 12%, transparent)" }}><span className="font-semibold">{compact(aq)}</span><span>{fmt(ap)}</span></div>
                </div>
              ))}
            </div>
            {s.book.length === 0 && <p className="text-[12px] text-[color:var(--muted)]">Chưa có snapshot sổ lệnh.</p>}
          </div>
        </div>
        <p className="mt-6 rounded-2xl p-3 text-[11.5px] leading-relaxed text-[color:var(--muted)]" style={{ background: "var(--chip)" }}>{s.nAlerts} cảnh báo ({s.nEpisodes} đợt, {s.nAlertSev} mức ALERT) với ngưỡng tạm thời, hiệu chỉnh trong mẫu. Là bất thường thống kê so với 30 thanh gần nhất của chính mã này, không dự báo giá và không phải khuyến nghị.</p>
      </motion.aside>
    </>
  );
}

function Methods({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);
  return (
    <>
      <motion.div className="fixed inset-0 z-40 bg-black/40 backdrop-blur-[2px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
      <motion.div role="dialog" aria-modal="true" aria-label="Phương pháp và giới hạn" className="drawer fixed left-1/2 top-1/2 z-50 max-h-[86vh] w-[min(640px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-3xl p-6" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }}>
        <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-bold">Phương pháp và giới hạn</h2><button onClick={onClose} className="grid h-9 w-9 place-items-center rounded-full" style={{ background: "var(--chip)" }} aria-label="Đóng"><X size={16} /></button></div>
        <div className="space-y-3 text-[13px] leading-relaxed">
          <p><b>Nguồn.</b> SSI FastConnect Data qua WebSocket, lưu SQLite; dashboard chỉ đọc, không gọi mạng. Sổ lệnh chỉ có 3 mức giá tốt nhất mỗi phía.</p>
          <p><b>Chỉ số.</b> spread_bps = (ask1 − bid1) / mid × 10.000. OBI3 = (ΣV_bid − ΣV_ask) / (ΣV_bid + ΣV_ask) trên 3 mức. Thanh phút lấy snapshot dùng được cuối phút trong phiên khớp liên tục.</p>
          <p><b>Cảnh báo.</b> z = (x − μ) / σ trên tối đa 30 thanh trước đó (tối thiểu 15; spread_bps có sàn σ 10% của |μ|). WATCH khi |z| đạt p95 và ALERT khi đạt p99 của từng chỉ số. {DATA.provisional ? "Ngưỡng tạm thời, hiệu chỉnh trong mẫu (một phiên)." : ""}</p>
          <table className="w-full text-left text-[12px] tabular-nums"><thead><tr className="text-[color:var(--muted)]"><th className="py-1">Chỉ số</th><th>WATCH</th><th>ALERT</th></tr></thead><tbody>{DATA.thresholds.map((t) => <tr key={t.metric}><td className="py-0.5">{t.metric}</td><td>{fmt1(t.watch)}</td><td>{fmt1(t.alert)}</td></tr>)}</tbody></table>
          <p><b>Giới hạn.</b> Một phiên dữ liệu; chưa đối chiếu khối lượng với securitiesSummary; cờ phiên UPCOM đến trễ khoảng 1 giây; ý nghĩa trường si [Kiểm tra]; cảnh báo tăng về cuối phiên chiều chưa rõ nguyên nhân [Kiểm tra]. Đây là bản thiết kế tĩnh trên dữ liệu thu thật 18/11, không phải dữ liệu trực tiếp.</p>
        </div>
      </motion.div>
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ app */
export default function App() {
  const [theme, toggleTheme] = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [nav, setNav] = useState<Nav>("screener");
  const [f, setF] = useState<Filters>(INITIAL);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "val", dir: -1 });
  const [open, setOpen] = useState<string | null>(() => {
    const m = /^#ma-([a-z0-9]{2,10})$/i.exec(window.location.hash);
    const sym = m ? m[1].toUpperCase() : null;
    return sym && DATA.symbols.some((x) => x.symbol === sym) ? sym : null;
  });
  const [methods, setMethods] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [replay, setReplay] = useState({ on: false, minute: NM - 1 });
  const [flash, setFlash] = useState<Record<string, "up" | "down">>({});
  const searchRef = useRef<HTMLInputElement>(null);
  const alertsRef = useRef<HTMLDivElement>(null);
  const prevPrice = useRef<Record<string, number>>({});

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  // replay: advance the clock through the recorded session; not live data
  useEffect(() => {
    if (!replay.on || replay.minute >= NM - 1) return;
    const id = window.setInterval(() => setReplay((r) => (r.minute >= NM - 1 ? { on: false, minute: NM - 1 } : { ...r, minute: Math.min(NM - 1, r.minute + 3) })), 160);
    return () => window.clearInterval(id);
  }, [replay.on, replay.minute >= NM - 1]);

  const onReplay = () =>
    setReplay((r) => (r.on && r.minute < NM - 1 ? { on: false, minute: r.minute } : { on: true, minute: r.minute >= NM - 1 ? 0 : r.minute }));

  const rows: Row[] = useMemo(() => {
    const q = query.trim();
    const out = DATA.symbols
      .map((s) => {
        const c = cumulative(s, replay.minute);
        const price = c.price ?? s.firstPrice;
        return { s, price, qty: c.qty, val: c.val, chg: ((price - s.firstPrice) / s.firstPrice) * 100, buy: buyShare(s) };
      })
      .filter(({ s, val }) => f.boards.includes(s.board) && val >= f.minVal && s.nEpisodes >= f.minEp && PRESET_TEST[f.preset](s) && (!q || s.symbol.includes(q)));
    const get = (r: Row): number | string => ({ symbol: r.s.symbol, price: r.price, qty: r.qty, val: r.val, spread: r.s.spreadMed, buy: r.buy, eps: r.s.nEpisodes })[sort.key];
    return out.sort((a, b) => {
      const x = get(a);
      const y = get(b);
      return (typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number)) * sort.dir;
    });
  }, [f, query, sort, replay.minute]);

  // flash cells whose price changed since the previous replay step
  useEffect(() => {
    if (!replay.on) {
      prevPrice.current = Object.fromEntries(rows.map((r) => [r.s.symbol, r.price]));
      return;
    }
    const next: Record<string, "up" | "down"> = {};
    rows.forEach((r) => {
      const p = prevPrice.current[r.s.symbol];
      if (p != null && p !== r.price) next[r.s.symbol] = r.price > p ? "up" : "down";
      prevPrice.current[r.s.symbol] = r.price;
    });
    setFlash(next);
    const id = window.setTimeout(() => setFlash({}), 520);
    return () => window.clearTimeout(id);
  }, [replay.minute, replay.on]);

  const onSort = useCallback((key: SortKey) => setSort((s) => (s.key === key ? { key, dir: (s.dir * -1) as 1 | -1 } : { key, dir: key === "symbol" ? 1 : -1 })), []);
  const openSym = DATA.symbols.find((s) => s.symbol === open) ?? null;
  useEffect(() => {
    try {
      window.history.replaceState(null, "", open ? `#ma-${open.toLowerCase()}` : window.location.pathname + window.location.search);
    } catch {
      /* the address bar may be locked inside the viewer: ignore */
    }
  }, [open]);
  const onNav = (n: Nav) => {
    setNav(n);
    if (n === "screener") window.scrollTo({ top: 0, behavior: "smooth" });
    if (n === "detail") setOpen(rows[0]?.s.symbol ?? DATA.symbols[0].symbol);
    if (n === "alerts") alertsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    if (n === "methods") setMethods(true);
  };
  const pick = (symbol: string) => {
    setHighlight(symbol);
    setF(INITIAL);
    setQuery("");
    setOpen(symbol);
  };

  return (
    <MotionConfig reducedMotion="user">
      <div className="mx-auto flex max-w-[1680px] gap-4 py-4">
        <Sidebar nav={nav} onNav={onNav} collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
        <motion.main variants={stagger} initial="hidden" animate="show" className="grid min-w-0 flex-1 grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div className="flex min-w-0 flex-col gap-4">
            <Header theme={theme} onTheme={toggleTheme} query={query} setQuery={setQuery} replay={replay} onReplay={onReplay} searchRef={searchRef} />
            <motion.div variants={rise} className="px-1">
              <h1 className="text-[26px] font-bold leading-tight sm:text-[30px]">Bộ lọc thanh khoản cổ phiếu</h1>
              <p className="text-[13px] text-[color:var(--muted)]">Dữ liệu thu thật phiên 18/11/2026 từ SSI FastConnect, sổ lệnh 3 mức và khớp lệnh. Chỉ báo mô tả, không dự báo giá.</p>
            </motion.div>
            <Kpis minute={replay.minute} />
            <FilterBar f={f} setF={setF} shown={rows.length} />
            <Screener rows={rows} sort={sort} onSort={onSort} onOpen={(s) => { setHighlight(null); setOpen(s); }} flash={flash} highlight={highlight} />
          </div>
          <RightPanel onPick={pick} alertsRef={alertsRef} />
        </motion.main>
      </div>
      <AnimatePresence>{openSym && <Drawer key={openSym.symbol} s={openSym} onClose={() => setOpen(null)} />}</AnimatePresence>
      <AnimatePresence>{methods && <Methods onClose={() => { setMethods(false); setNav("screener"); }} />}</AnimatePresence>
    </MotionConfig>
  );
}
