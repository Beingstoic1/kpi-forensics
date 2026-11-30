import { Link } from "react-router-dom";
import { useJson } from "../data";
import type { IndexEntry } from "../types";
import { ClassBadge } from "../components/ClassBadge";
import { Ev, LedgerCtx, Prose } from "../components/Ev";

const SOURCE_TITLE: Record<string, string> = {
  synthetic: "Gallery: one incident per world",
  "fintech-demo": "Scan-first demo: every alert found in the raw warehouse export",
};

export default function Inbox() {
  const { data, error } = useJson<IndexEntry[]>("/runs/index.json");
  if (error) return <p className="text-red-600">Could not load runs: {error}. Run `uv run kf export-demo`.</p>;
  if (!data) return <p className="text-zinc-500">Loading…</p>;
  const groups = Object.entries(
    data.reduce<Record<string, IndexEntry[]>>((acc, r) => {
      (acc[r.source ?? "synthetic"] ??= []).push(r);
      return acc;
    }, {}),
  );
  return (
    <div>
      <div className="mb-5">
        <h1 className="text-xl font-semibold tracking-tight">Alert inbox</h1>
        <p className="mt-1 max-w-3xl text-sm text-zinc-600">
          Incidents on fintech metrics. Each was investigated by the deterministic engine; the
          memo cites only ledger values, and the class comes from a fixed decision table.
        </p>
      </div>
      {groups.map(([source, rows]) => (
        <section key={source} className="mb-6">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">
            {SOURCE_TITLE[source] ?? source} <span className="font-normal normal-case">· {rows.length}</span>
          </h2>
          <div className="grid gap-3 md:grid-cols-2">
            {rows.map((r) => (
              <Link
                key={r.id}
                to={`/incident/${r.id}`}
                className="group rounded-lg border border-zinc-200 bg-white p-4 transition hover:border-indigo-300 hover:shadow-sm"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2">
                    <ClassBadge cls={r.class} />
                    {r.source && r.source !== "synthetic" && (
                      <span className="rounded border border-indigo-200 px-1.5 py-0.5 text-[11px] text-indigo-700">
                        {r.source}
                      </span>
                    )}
                  </span>
                  <span className="font-mono text-xs text-zinc-500">{r.date}</span>
                </div>
                <div className="mt-3 flex items-baseline gap-3">
                  <span className="font-mono text-sm text-zinc-800">{r.metric}</span>
                  <span className="text-lg font-semibold">
                    <Ev ev={r.delta_rel} />
                  </span>
                </div>
                <p className="mt-2 text-sm text-zinc-600">
                  <LedgerCtx.Provider value={new Map(r.evidence.map((e) => [e.ev_id, e]))}>
                    <Prose text={r.tldr} />
                  </LedgerCtx.Provider>
                </p>
                <div className="mt-3 flex justify-between text-xs text-zinc-500">
                  <span>owner: {r.owner}</span>
                  <span>confidence: {r.confidence}</span>
                </div>
              </Link>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
