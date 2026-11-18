import { animate, motion } from "framer-motion";
import { useEffect, useId, useRef, useState } from "react";
import { clock, NM } from "./lib";

/** Draw-on animation props; typed loosely because framer-motion's pathLength clashes with the SVG attribute type. */
const draw = (duration: number): object => ({ initial: { pathLength: 0 }, animate: { pathLength: 1 }, transition: { duration, ease: "easeOut" } });

/** Smoothly interpolates a number whenever `value` changes. */
export function AnimatedNumber({ value, format }: { value: number; format: (n: number) => string }) {
  const [shown, setShown] = useState(value);
  const prev = useRef(value);
  useEffect(() => {
    const controls = animate(prev.current, value, {
      duration: 0.7,
      ease: "easeOut",
      onUpdate: (v) => setShown(v),
    });
    prev.current = value;
    return () => controls.stop();
  }, [value]);
  return <span className="tabular-nums">{format(shown)}</span>;
}

interface SparkProps {
  values: (number | null)[];
  stroke: string;
  fill?: string;
  height?: number;
  bars?: boolean;
  className?: string;
}

/** Sparkline / area / mini bars drawn from one scale; the path animates with pathLength. */
export function Spark({ values, stroke, fill, height = 36, bars = false, className = "" }: SparkProps) {
  const id = useId().replace(/:/g, "");
  const W = 120;
  const pts = values.map((v, i) => ({ v, i })).filter((p): p is { v: number; i: number } => p.v != null);
  if (pts.length < 2) return <div style={{ height }} className={className} />;
  const lo = Math.min(...pts.map((p) => p.v));
  const hi = Math.max(...pts.map((p) => p.v));
  const span = hi - lo || 1;
  const pad = 3;
  const x = (i: number) => (i / (values.length - 1)) * W;
  const y = (v: number) => height - pad - ((v - lo) / span) * (height - pad * 2);
  if (bars) {
    const bw = W / values.length;
    const max = Math.max(...pts.map((p) => p.v), 1);
    return (
      <svg viewBox={`0 0 ${W} ${height}`} className={className} style={{ height }} preserveAspectRatio="none" aria-hidden="true">
        {values.map((v, i) =>
          v == null ? null : (
            <motion.rect
              key={i}
              x={i * bw + bw * 0.15}
              width={bw * 0.7}
              rx={1.5}
              fill={stroke}
              opacity={0.35 + 0.65 * (v / max)}
              initial={{ height: 0, y: height }}
              animate={{ height: (v / max) * (height - 4), y: height - (v / max) * (height - 4) }}
              transition={{ delay: i * 0.03, duration: 0.5 }}
            />
          ),
        )}
      </svg>
    );
  }
  const d = pts.map((p, k) => `${k ? "L" : "M"}${x(p.i).toFixed(1)} ${y(p.v).toFixed(1)}`).join("");
  const area = `${d}L${x(pts[pts.length - 1].i).toFixed(1)} ${height}L${x(pts[0].i).toFixed(1)} ${height}Z`;
  const last = pts[pts.length - 1];
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className={className} style={{ height }} preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id={`g${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.32" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      {fill !== "none" && <path d={area} fill={`url(#g${id})`} />}
      <motion.path
        d={d}
        fill="none"
        stroke={stroke}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
        {...draw(0.9)}
      />
      <circle cx={x(last.i)} cy={y(last.v)} r={2.2} fill={stroke} />
    </svg>
  );
}

/** Price area with volume bars underneath, crosshair on hover and a callout at the volume peak. */
export function IntradayChart({
  price,
  vol,
  zvol,
  accent,
}: {
  price: (number | null)[];
  vol: number[];
  zvol: (number | null)[];
  accent: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 640;
  const H = 230;
  const L = 8;
  const R = 52;
  const T = 14;
  const PH = 150; // price panel height
  const VB = H - 20; // volume baseline, leaves room for the time labels
  const pts = price.map((p, i) => ({ p, i })).filter((q): q is { p: number; i: number } => q.p != null);
  if (!pts.length) return <p className="text-sm opacity-70">Không có lệnh khớp liên tục để vẽ.</p>;
  const lo = Math.min(...pts.map((q) => q.p));
  const hi = Math.max(...pts.map((q) => q.p));
  const span = hi - lo || 1;
  const x = (i: number) => L + (i / (NM - 1)) * (W - L - R);
  const y = (p: number) => T + (1 - (p - lo) / span) * (PH - T - 8);
  const line = pts.map((q, k) => `${k ? "L" : "M"}${x(q.i).toFixed(1)} ${y(q.p).toFixed(1)}`).join("");
  const area = `${line}L${x(pts[pts.length - 1].i)} ${PH}L${x(pts[0].i)} ${PH}Z`;
  const vmax = Math.max(...vol, 1);
  let peak = 0;
  vol.forEach((v, i) => {
    if (v > vol[peak]) peak = i;
  });
  const gridPrices = [lo, lo + span / 2, hi];
  const ticks = [0, 90, 180, 270, 360 - 1];
  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    setHover(Math.max(0, Math.min(NM - 1, Math.round(((px - L) / (W - L - R)) * (NM - 1)))));
  };
  const hp = hover != null ? price[hover] : null;
  const peakZ = zvol[peak];
  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full touch-none"
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
        role="img"
        aria-label="Giá khớp và khối lượng theo phút"
      >
        <defs>
          <linearGradient id="priceArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity="0.35" />
            <stop offset="100%" stopColor={accent} stopOpacity="0" />
          </linearGradient>
        </defs>
        {gridPrices.map((g, k) => (
          <g key={k}>
            <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke="currentColor" opacity="0.1" strokeDasharray="3 4" />
            <text x={W - R + 6} y={y(g) + 3.5} fontSize="10" fill="currentColor" opacity="0.6" className="tabular-nums">
              {Math.round(g).toLocaleString("vi-VN")}
            </text>
          </g>
        ))}
        <path d={area} fill="url(#priceArea)" />
        <motion.path
          d={line}
          fill="none"
          stroke={accent}
          strokeWidth={2}
          strokeLinejoin="round"
          {...draw(1.1)}
        />
        {vol.map((v, i) =>
          v > 0 ? (
            <rect
              key={i}
              x={x(i) - 0.7}
              width={1.4}
              y={VB - (v / vmax) * (H - PH - 34)}
              height={(v / vmax) * (H - PH - 34)}
              fill={accent}
              opacity={i === peak ? 1 : 0.45}
            />
          ) : null,
        )}
        {ticks.map((m) => (
          <text key={m} x={x(m)} y={H - 0} fontSize="10" fill="currentColor" opacity="0.6" textAnchor={m === 0 ? "start" : m === NM - 1 ? "end" : "middle"}>
            {clock(m)}
          </text>
        ))}
        {hover != null && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={T} y2={VB} stroke="currentColor" opacity="0.35" />
            {hp != null && <circle cx={x(hover)} cy={y(hp)} r={3.5} fill={accent} />}
          </g>
        )}
      </svg>
      {vol[peak] > 0 && (
        <div
          className="pointer-events-none absolute -translate-x-1/2 whitespace-nowrap rounded-full bg-emerald-500 px-2.5 py-1 text-[11px] font-semibold text-white shadow-lg shadow-emerald-500/30"
          style={{ left: `${Math.max(16, Math.min(80, (x(peak) / W) * 100))}%`, top: `${((VB - (vol[peak] / vmax) * (H - PH - 34)) / H) * 100 - 14}%` }}
        >
          {clock(peak)} · {Math.round(vol[peak]).toLocaleString("vi-VN")} cp
          {peakZ != null ? ` · z ${peakZ > 0 ? "+" : ""}${peakZ.toFixed(1)}` : ""}
        </div>
      )}
      <div className="mt-1 h-5 text-xs tabular-nums opacity-80" aria-live="polite">
        {hover != null && (
          <span>
            {clock(hover)} · giá {hp != null ? hp.toLocaleString("vi-VN") : "n/a"} · KL {vol[hover].toLocaleString("vi-VN")}
          </span>
        )}
      </div>
    </div>
  );
}

/** Small line chart for a metric by minute (spread or OBI3). */
export function MiniLine({ values, color, zero = false, domain }: { values: (number | null)[]; color: string; zero?: boolean; domain?: [number, number] }) {
  const pts = values.map((v, i) => ({ v, i })).filter((p): p is { v: number; i: number } => p.v != null);
  if (pts.length < 2) return <p className="py-6 text-center text-xs opacity-60">Không đủ thanh phút</p>;
  const lo = domain ? domain[0] : Math.min(...pts.map((p) => p.v));
  const hi = domain ? domain[1] : Math.max(...pts.map((p) => p.v));
  const span = hi - lo || 1;
  const W = 300;
  const H = 70;
  // a minute without a bar breaks the line instead of being bridged by a straight segment
  const d = pts.map((p, k) => `${k && p.i - pts[k - 1].i === 1 ? "L" : "M"}${((p.i / (NM - 1)) * W).toFixed(1)} ${(H - 4 - ((p.v - lo) / span) * (H - 8)).toFixed(1)}`).join("");
  const zy = H - 4 - ((0 - lo) / span) * (H - 8);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" preserveAspectRatio="none" aria-hidden="true">
      {zero && zy > 0 && zy < H && <line x1={0} x2={W} y1={zy} y2={zy} stroke="currentColor" opacity="0.25" strokeDasharray="3 3" />}
      <motion.path d={d} fill="none" stroke={color} strokeWidth={1.6} vectorEffect="non-scaling-stroke" {...draw(0.9)} />
    </svg>
  );
}
