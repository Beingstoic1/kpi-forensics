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

const INDIGO = "#4f46e5";
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

export function MetricChart({ series }: { series: SeriesPoint[] }) {
  const rows = series.map((p) => ({
    date: p.date.slice(5),
    value: p.value,
    baseline: p.baseline,
    lo: p.baseline !== null && p.band !== null ? p.baseline - p.band : null,
    width: p.band !== null ? 2 * p.band : null,
    incident: p.incident,
  }));
  const hit = rows.find((r) => r.incident);
  const ys = rows.flatMap((r) => [r.value, r.lo, r.lo !== null && r.width !== null ? r.lo + r.width : null]).filter((y): y is number => y !== null);
  const pad = (Math.max(...ys) - Math.min(...ys)) * 0.08;
  const domain: [number, number] = [Math.max(0, Math.min(...ys) - pad), Math.max(...ys) + pad];
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#f4f4f5" vertical={false} />
          <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#71717a" }} interval={6} tickLine={false} />
          <YAxis
            tickFormatter={pct}
            tick={{ fontSize: 11, fill: "#71717a" }}
            width={48}
            domain={domain}
            allowDataOverflow
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            formatter={(v: number, name: string) => (name === "band" ? null : [pct(v), name])}
            labelStyle={{ fontSize: 12 }}
            contentStyle={{ fontSize: 12 }}
          />
          <Area dataKey="lo" stackId="b" stroke="none" fill="transparent" isAnimationActive={false} legendType="none" tooltipType="none" />
          <Area dataKey="width" name="band" stackId="b" stroke="none" fill="#e4e4e7" fillOpacity={0.7} isAnimationActive={false} tooltipType="none" />
          <Line dataKey="baseline" name="baseline" stroke="#a1a1aa" strokeDasharray="4 3" dot={false} isAnimationActive={false} />
          <Line dataKey="value" name="metric" stroke="#18181b" strokeWidth={1.8} dot={false} isAnimationActive={false} />
          {hit && hit.value !== null && (
            <ReferenceDot x={hit.date} y={hit.value} r={5} fill={INDIGO} stroke="white" strokeWidth={2} />
          )}
          {hit && <ReferenceLine x={hit.date} stroke={INDIGO} strokeOpacity={0.3} />}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Waterfall({ items, kind }: { items: WaterfallItem[]; kind: "funnel" | "mixrate" }) {
  const tick = kind === "funnel" ? pct : (v: number) => `${(v * 100).toFixed(1)} pp`;
  const max = Math.max(...items.map((i) => Math.abs(i.value)), 0.01);
  const rows = items.map((i) => ({ ...i, short: i.label.replace("activated_48h_client", "activated") }));
  return (
    <div>
      <div className="h-40">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }}>
            <XAxis type="number" domain={[-max, max]} ticks={[-max, 0, max]} tickFormatter={tick} tick={{ fontSize: 11, fill: "#71717a" }} />
            <YAxis type="category" dataKey="short" width={190} tick={{ fontSize: 11, fill: "#3f3f46" }} />
            <ReferenceLine x={0} stroke="#a1a1aa" />
            <Bar dataKey="value" isAnimationActive={false}>
              {rows.map((r) => (
                <Cell key={r.ev_id} fill={Math.abs(r.value) === max ? INDIGO : "#a1a1aa"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 space-y-1 text-xs text-zinc-600">
        {items.map((i) => (
          <li key={i.ev_id} className="flex justify-between">
            <span className="font-mono">{i.label}</span>
            <Ev id={i.ev_id} />
          </li>
        ))}
      </ul>
    </div>
  );
}
