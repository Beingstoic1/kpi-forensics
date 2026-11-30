import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SeriesPoint, WaterfallItem } from "../types";
import { Ev } from "./Ev";

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const pp = (v: number) => `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)} pp`;
const AXIS = { fontSize: 11, fill: "var(--ink-3)" };

type Row = { date: string; value: number | null; baseline: number | null; lo: number | null; width: number | null; incident: boolean };

function SeriesTip({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-pop">
      <div className="mb-1 font-mono text-ink3">
        {r.date}
        {r.incident && <span className="ml-2 rounded bg-accentsoft px-1 text-accentink">incident day</span>}
      </div>
      <div className="flex justify-between gap-6 text-ink2">
        <span>metric</span>
        <span className="font-medium tabular-nums text-ink">{r.value === null ? "n/a" : pct(r.value)}</span>
      </div>
      <div className="flex justify-between gap-6 text-ink2">
        <span>baseline</span>
        <span className="tabular-nums">{r.baseline === null ? "n/a" : pct(r.baseline)}</span>
      </div>
      {r.lo !== null && r.width !== null && (
        <div className="flex justify-between gap-6 text-ink3">
          <span>band ±3σ</span>
          <span className="tabular-nums">
            {pct(r.lo)} – {pct(r.lo + r.width)}
          </span>
        </div>
      )}
    </div>
  );
}

export function MetricChart({ series }: { series: SeriesPoint[] }) {
  const rows: Row[] = series.map((p) => ({
    date: p.date,
    value: p.value,
    baseline: p.baseline,
    lo: p.baseline !== null && p.band !== null ? p.baseline - p.band : null,
    width: p.band !== null ? 2 * p.band : null,
    incident: p.incident,
  }));
  const hit = rows.find((r) => r.incident);
  const ys = rows
    .flatMap((r) => [r.value, r.lo, r.lo !== null && r.width !== null ? r.lo + r.width : null])
    .filter((y): y is number => y !== null);
  const pad = (Math.max(...ys) - Math.min(...ys)) * 0.08;
  const domain: [number, number] = [Math.max(0, Math.min(...ys) - pad), Math.max(...ys) + pad];
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(5)} tick={AXIS} interval={6} tickLine={false} axisLine={{ stroke: "var(--line)" }} />
          <YAxis tickFormatter={pct} tick={AXIS} width={48} domain={domain} allowDataOverflow tickLine={false} axisLine={false} />
          <Tooltip content={<SeriesTip />} cursor={{ stroke: "var(--ink-3)", strokeWidth: 1 }} />
          <Area dataKey="lo" stackId="b" stroke="none" fill="transparent" isAnimationActive={false} activeDot={false} />
          <Area dataKey="width" stackId="b" stroke="none" fill="var(--band)" fillOpacity={0.9} isAnimationActive={false} activeDot={false} />
          <Line dataKey="baseline" stroke="var(--ink-3)" strokeWidth={1.5} strokeDasharray="4 4" dot={false} activeDot={false} isAnimationActive={false} />
          <Line dataKey="value" stroke="var(--accent)" strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }} isAnimationActive={false} />
          {hit && <ReferenceLine x={hit.date} stroke="var(--accent)" strokeOpacity={0.35} />}
          {hit && hit.value !== null && (
            <ReferenceDot x={hit.date} y={hit.value} r={6} fill="var(--accent)" stroke="var(--surface)" strokeWidth={2} />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Contributions are a polarity: positive in blue, negative in red (validated diverging pair). */
export function Waterfall({ items, kind }: { items: WaterfallItem[]; kind: "funnel" | "mixrate" }) {
  const max = Math.max(...items.map((i) => Math.abs(i.value)), 0.01);
  const tick = kind === "funnel" ? pct : pp;
  const rows = items.map((i) => ({ ...i, short: i.label.replace("activated_48h_client", "activated") }));
  return (
    <div>
      <div style={{ height: Math.max(96, rows.length * 40) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }} barCategoryGap={8}>
            <XAxis type="number" domain={[-max, max]} ticks={[-max, 0, max]} tickFormatter={tick} tick={AXIS} axisLine={{ stroke: "var(--line)" }} tickLine={false} />
            <YAxis type="category" dataKey="short" width={170} tick={{ fontSize: 11, fill: "var(--ink-2)" }} axisLine={false} tickLine={false} />
            <ReferenceLine x={0} stroke="var(--ink-3)" />
            <Tooltip
              cursor={{ fill: "var(--surface-2)" }}
              formatter={(v: number) => [tick(v), kind === "funnel" ? "share of log change" : "effect on metric"]}
              labelStyle={{ color: "var(--ink)", fontSize: 12 }}
              itemStyle={{ color: "var(--ink-2)", fontSize: 12 }}
            />
            <Bar dataKey="value" isAnimationActive={false} maxBarSize={22} radius={4}>
              {rows.map((r) => (
                <Cell key={r.ev_id} fill={r.value >= 0 ? "var(--accent)" : "var(--neg)"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-3 divide-y divide-line border-t border-line text-xs">
        {items.map((i) => (
          <li key={i.ev_id} className="flex items-center justify-between gap-3 py-1.5">
            <span className="flex items-center gap-2 font-mono text-ink2">
              <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.value >= 0 ? "var(--accent)" : "var(--neg)" }} />
              {i.label}
            </span>
            <Ev id={i.ev_id} />
          </li>
        ))}
      </ul>
    </div>
  );
}
