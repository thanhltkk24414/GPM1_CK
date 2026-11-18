import raw from "../data.json";

export type Board = "HOSE" | "HNX" | "UPCOM";
export type Metric = "obi3" | "spread_bps" | "volume";

export interface Sym {
  symbol: string;
  board: Board;
  rank: number;
  lastPrice: number;
  firstPrice: number;
  qtyAll: number;
  valueBn: number;
  qtyAuction: number;
  sideB: number;
  sideS: number;
  sizeShare: [number, number, number];
  spreadMed: number;
  depthBid: number;
  depthAsk: number;
  nBars: number;
  obiMean: number;
  nAlerts: number;
  nEpisodes: number;
  nVolEp: number;
  nAlertSev: number;
  price: (number | null)[];
  vol: number[];
  val: number[];
  spread: (number | null)[];
  obi: (number | null)[];
  zvol: (number | null)[];
  book: number[][];
}
export interface Episode {
  symbol: string;
  metric: Metric;
  start: string;
  end: string;
  n: number;
  peakZ: number;
  sev: "WATCH" | "ALERT";
}
export interface Data {
  day: string;
  nSymbols: number;
  boardSymbols: Record<Board, number>;
  totalValueBn: number;
  boardValueBn: Record<Board, number>;
  valueBlock: number[];
  sideB: number;
  sideS: number;
  spreadBlock: Record<Board, (number | null)[]>;
  medianSpread: Record<Board, number>;
  nAlerts: number;
  nEpisodes: number;
  nAlertSymbols: number;
  nAlertSev: number;
  epBlock: number[];
  thresholds: { metric: Metric; watch: number; alert: number }[];
  provisional: boolean;
  topEpisodes: Episode[];
  symbols: Sym[];
}

export const DATA = raw as unknown as Data;
export const NM = 360; // minutes 09:00..14:59

export const nf = new Intl.NumberFormat("vi-VN");
export const nf1 = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
export const fmt = (n: number) => nf.format(Math.round(n));
export const fmt1 = (n: number) => nf1.format(n);
export const compact = (n: number) =>
  n >= 1e6 ? `${fmt1(n / 1e6)} tr` : n >= 1e3 ? `${fmt1(n / 1e3)} N` : fmt(n);
export const clock = (m: number) => `${String(9 + Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
export const zText = (z: number) => (Math.abs(z) > 99 ? (z < 0 ? "<-99" : ">99") : `${z > 0 ? "+" : ""}${fmt1(z)}`);

export const METRIC_LABEL: Record<Metric, string> = {
  volume: "Volume tăng bất thường",
  spread_bps: "Spread nới rộng bất thường",
  obi3: "OBI3 lệch mạnh",
};

/** State of one symbol after `upto` minutes (inclusive) of the session: cumulative continuous volume and value. */
export function cumulative(s: Sym, upto: number) {
  let qty = 0;
  let val = 0;
  const end = Math.min(upto, NM - 1);
  for (let i = 0; i <= end; i++) {
    qty += s.vol[i];
    val += s.val[i];
  }
  let price: number | null = null;
  for (let i = end; i >= 0; i--) {
    if (s.price[i] != null) {
      price = s.price[i];
      break;
    }
  }
  return { qty, val, price };
}

export const buyShare = (s: { sideB: number; sideS: number }) => {
  const t = s.sideB + s.sideS;
  return t ? (s.sideB / t) * 100 : 0;
};
