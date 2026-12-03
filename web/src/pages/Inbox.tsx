import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CLASS_LABEL, METRIC_LABEL, useJson } from "../data";
import type { IndexEntry } from "../types";
import { ClassBadge } from "../components/ClassBadge";
import { Ev, LedgerCtx, Prose } from "../components/Ev";
import { Spark } from "../components/Spark";
import { IconSearch } from "../components/Icons";

const SOURCE_TITLE: Record<string, [string, string]> = {
  synthetic: ["Gallery", "One incident per synthetic world: the clearest example of each root-cause class."],
  "fintech-demo": [
    "Scan-first demo",
    "Every alert the engine found by itself in a 90-day raw warehouse export with several overlapping incidents.",
  ],
  "ieee-cis": [
    "Real data: IEEE-CIS card payments",
    "Every fraud-rate alert the engine found in six months of real card-not-present payments (Vesta, via Kaggle). No ground truth exists, so these are not scored.",
  ],
  "sparkov-cc": [
    "Public data: Sparkov simulated card payments",
    "Every alert in 18 months of simulated US card transactions (Sparkov generator by Brandon Harris; Kaggle kartik2112/fraud-detection, CC0). Fraud arrives in per-card sprees, so most moves are broad.",
  ],
  paysim: [
    "Public data: PaySim mobile money",
    "Both alerts in PaySim's 31 days (Lopez-Rojas, Elmir and Axelsson, 2016; Kaggle ealaxi/paysim1, CC BY-SA 4.0). Legitimate volume collapses after day 17 while fraud stays flat, and the engine calls it a data problem.",
  ],
};

function IncidentCard({ r }: { r: IndexEntry }) {
  const scored = r.expected_class && r.source !== "synthetic";
  const right = r.expected_class === r.class;
  return (
    <Link to={`/incident/${r.id}`} className="card group flex flex-col p-4 transition hover:border-accent">
      <div className="flex items-center justify-between gap-2">
        <ClassBadge cls={r.class} />
        <span className="font-mono text-xs text-ink3">{r.date}</span>
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-xs text-ink3">{METRIC_LABEL[r.metric] ?? r.metric}</div>
          <div className="mt-0.5 text-xl font-semibold tracking-tight">
            <Ev ev={r.delta_rel} />
          </div>
        </div>
        {r.spark && <Spark values={r.spark} />}
      </div>
      <p className="mt-3 flex-1 text-sm leading-relaxed text-ink2">
        <LedgerCtx.Provider value={new Map(r.evidence.map((e) => [e.ev_id, e]))}>
          <Prose text={r.tldr} />
        </LedgerCtx.Provider>
      </p>
      <div className="mt-3 flex items-center justify-between gap-2 border-t border-line pt-3 text-xs text-ink3">
        <span className="truncate">→ {r.owner}</span>
        {scored ? (
          <span className={right ? "text-good" : "text-crit"}>{right ? "✓ matches answer key" : `✕ key: ${r.expected_class}`}</span>
        ) : (
          <span>confidence {r.confidence}</span>
        )}
      </div>
    </Link>
  );
}

export default function Inbox() {
  const { data, error } = useJson<IndexEntry[]>("runs/index.json");
  const [q, setQ] = useState("");
  const [cls, setCls] = useState<string | null>(null);
  const [metric, setMetric] = useState<string | null>(null);
  const all = data ?? [];
  const classes = useMemo(() => [...new Set(all.map((r) => r.class))].sort(), [all]);
  const metrics = useMemo(() => [...new Set(all.map((r) => r.metric))].sort(), [all]);
  if (error) return <p className="text-crit">Could not load runs: {error}. Run `uv run kf export-demo`.</p>;
  if (!data) return <p className="text-ink3">Loading…</p>;
  const ql = q.trim().toLowerCase();
  const shown = all.filter(
    (r) =>
      (!cls || r.class === cls) &&
      (!metric || r.metric === metric) &&
      (!ql || `${r.id} ${r.tldr} ${r.owner} ${r.date}`.toLowerCase().includes(ql)),
  );
  const groups = Object.entries(
    shown.reduce<Record<string, IndexEntry[]>>((acc, r) => {
      (acc[r.source ?? "synthetic"] ??= []).push(r);
      return acc;
    }, {}),
  );
  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight">Incidents</h1>
        <p className="mt-1 max-w-3xl text-sm text-ink2">
          {all.length} investigations. Each was run by the deterministic engine; the class comes from a fixed decision
          table and every number in the memo is a ledger value you can hover.
        </p>
      </div>

      <div className="mb-6 flex flex-wrap items-center gap-2">
        <label className="relative mr-1 flex items-center">
          <IconSearch className="pointer-events-none absolute left-2.5 h-4 w-4 text-ink3" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search incidents"
            className="w-56 rounded-full border border-line bg-surface py-1.5 pl-8 pr-3 text-sm text-ink placeholder:text-ink3 focus:border-accent focus:outline-none"
          />
        </label>
        {metrics.map((m) => (
          <button key={m} className="chip" aria-pressed={metric === m} onClick={() => setMetric(metric === m ? null : m)}>
            {METRIC_LABEL[m] ?? m}
          </button>
        ))}
        <span className="mx-1 h-4 w-px bg-line" />
        {classes.map((c) => (
          <button key={c} className="chip" aria-pressed={cls === c} onClick={() => setCls(cls === c ? null : c)} title={c}>
            {CLASS_LABEL[c] ?? c}
          </button>
        ))}
        {(cls || metric || q) && (
          <button className="text-xs text-accent hover:underline" onClick={() => (setCls(null), setMetric(null), setQ(""))}>
            Clear
          </button>
        )}
      </div>

      {groups.length === 0 && <p className="text-sm text-ink3">No incidents match these filters.</p>}
      {groups.map(([source, rows]) => {
        const [title, blurb] = SOURCE_TITLE[source] ?? [source, ""];
        return (
          <section key={source} className="mb-10">
            <div className="mb-3">
              <h2 className="text-base font-semibold">
                {title} <span className="font-normal text-ink3">· {rows.length}</span>
              </h2>
              {blurb && <p className="text-sm text-ink3">{blurb}</p>}
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {rows.map((r) => (
                <IncidentCard key={r.id} r={r} />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
