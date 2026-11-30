const TONE: Record<string, string> = {
  RATE_CHANGE_LOCALIZED: "bg-indigo-600 text-white",
  RATE_CHANGE_BROAD: "bg-indigo-100 text-indigo-800",
  MULTI_CAUSE: "bg-indigo-100 text-indigo-800",
  MIX_SHIFT: "bg-zinc-800 text-white",
  INSTRUMENTATION: "bg-zinc-200 text-zinc-800",
  DATA_PIPELINE: "bg-zinc-200 text-zinc-800",
  CALENDAR_EXPECTED: "bg-zinc-100 text-zinc-700 ring-1 ring-zinc-300",
  NO_ANOMALY: "bg-zinc-100 text-zinc-500 ring-1 ring-zinc-200",
  INCONCLUSIVE: "bg-white text-zinc-600 ring-1 ring-zinc-300",
};

export function ClassBadge({ cls, size = "sm" }: { cls: string; size?: "sm" | "lg" }) {
  const pad = size === "lg" ? "px-2.5 py-1 text-sm" : "px-2 py-0.5 text-[11px]";
  return (
    <span className={`inline-block rounded font-mono font-semibold tracking-tight ${pad} ${TONE[cls] ?? TONE.INCONCLUSIVE}`}>
      {cls}
    </span>
  );
}

export function Card({ title, children, right }: { title?: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4">
      {title && (
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold text-zinc-900">{title}</h2>
          {right && <div className="text-xs text-zinc-500">{right}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
