import { CLASS_LABEL } from "../data";

const TONE: Record<string, string> = {
  RATE_CHANGE_LOCALIZED: "bg-accent text-white border-transparent",
  MULTI_CAUSE: "bg-accent text-white border-transparent",
  RATE_CHANGE_BROAD: "bg-accentsoft text-accentink border-transparent",
  MIX_SHIFT: "bg-ink text-surface border-transparent",
  INSTRUMENTATION: "bg-surface2 text-ink border-line",
  DATA_PIPELINE: "bg-surface2 text-ink border-line",
  CALENDAR_EXPECTED: "bg-surface text-ink2 border-line",
  NO_ANOMALY: "bg-surface text-ink3 border-line",
  INCONCLUSIVE: "bg-surface text-ink3 border-line",
};

export function ClassBadge({ cls, size = "sm" }: { cls: string; size?: "sm" | "lg" }) {
  const pad = size === "lg" ? "px-2.5 py-1 text-xs" : "px-2 py-0.5 text-[10.5px]";
  return (
    <span
      className={`inline-flex items-center rounded-md border font-mono font-semibold tracking-tight ${pad} ${TONE[cls] ?? TONE.INCONCLUSIVE}`}
      title={CLASS_LABEL[cls] ?? cls}
    >
      {cls}
    </span>
  );
}

export function Card({
  title,
  children,
  right,
  className = "",
}: {
  title?: string;
  children: React.ReactNode;
  right?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`card p-5 ${className}`}>
      {title && (
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>
          {right && <div className="text-xs text-ink3">{right}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Status({ ok, children }: { ok: boolean | null; children: React.ReactNode }) {
  const tone = ok === null ? "bg-surface2 text-ink3" : ok ? "bg-goodsoft text-good" : "bg-critsoft text-crit";
  const icon = ok === null ? "–" : ok ? "✓" : "✕";
  return (
    <span className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${tone}`}>
      <span aria-hidden="true">{icon}</span>
      {children}
    </span>
  );
}
