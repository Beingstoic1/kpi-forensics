import { useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import { filterLabel, useJson } from "../data";
import type { RunRecord } from "../types";
import { Card, ClassBadge } from "../components/ClassBadge";
import { Ev, LedgerCtx, Prose } from "../components/Ev";
import { MetricChart, Waterfall } from "../components/Charts";

export default function Incident() {
  const { id = "" } = useParams();
  const { data: run, error } = useJson<RunRecord>(`/runs/${id}.json`);
  const ledger = useMemo(() => new Map((run?.evidence ?? []).map((e) => [e.ev_id, e])), [run]);
  if (error) return <p className="text-red-600">Could not load {id}: {error}</p>;
  if (!run) return <p className="text-zinc-500">Loading…</p>;
  const v = run.verdict;
  const m = run.memo;
  const maxShare = Math.max(...run.segments.map((s) => Math.abs(s.explained_share.value)), 0.01);
  return (
    <LedgerCtx.Provider value={ledger}>
      <Link to="/" className="text-xs text-zinc-500 hover:text-zinc-900">
        ← Inbox
      </Link>

      {/* Verdict card: above the fold */}
      <section className="mt-2 rounded-lg border border-zinc-200 bg-white p-5">
        <div className="flex flex-wrap items-center gap-3">
          <ClassBadge cls={v.class} size="lg" />
          <span className="font-mono text-sm text-zinc-700">{run.metric}</span>
          <span className="font-mono text-sm text-zinc-500">{run.date}</span>
          <span className="ml-auto text-xs text-zinc-500">
            decision rule {v.rule} · {run.scenario_id}
          </span>
        </div>
        <h1 className="mt-3 text-lg font-semibold leading-snug tracking-tight">
          <Prose text={m.title.replace(/^\[[A-Z_]+\]\s*/, "")} />
        </h1>
        <p className="mt-2 max-w-4xl text-[15px] leading-relaxed text-zinc-700">
          <Prose text={m.tldr} />
        </p>
        <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-zinc-100 pt-4 text-sm md:grid-cols-4">
          <div>
            <dt className="text-xs text-zinc-500">Explained share</dt>
            <dd className="mt-0.5 text-xl font-semibold">{v.explained_share ? <Ev id={v.explained_share.ev_id} /> : "n/a"}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Confidence</dt>
            <dd className="mt-0.5 text-xl font-semibold capitalize">{v.confidence}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Owner</dt>
            <dd className="mt-0.5 font-mono text-sm">{v.owner}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Action</dt>
            <dd className="mt-0.5 text-sm text-zinc-800">{v.action}</dd>
          </div>
        </dl>
        {v.reasons.length > 0 && (
          <p className="mt-3 text-xs text-zinc-500">Why this class: {v.reasons.join("; ")}.</p>
        )}
      </section>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card title="Metric vs baseline" right="grey band: baseline ± 3σ · dot: incident day">
            <MetricChart series={run.series} />
          </Card>
        </div>
        <Card title="What moved">
          <ul className="space-y-2 text-sm leading-relaxed text-zinc-700">
            {m.what_moved.map((t, i) => (
              <li key={i}>
                <Prose text={t} />
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card
          title={run.waterfall.kind === "funnel" ? "Funnel step contributions" : `Mix vs rate (${run.waterfall.dim})`}
          right={run.waterfall.kind === "funnel" ? "share of log change" : "effect on the metric"}
        >
          <Waterfall items={run.waterfall.items} kind={run.waterfall.kind} />
        </Card>
        <Card title="Segments ranked by explained share" right="adapted Adtributor">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-zinc-500">
                <th className="pb-2 font-normal">Segment</th>
                <th className="pb-2 font-normal">Explained</th>
                <th className="pb-2 font-normal">Users</th>
                <th className="pb-2 text-right font-normal">Surprise</th>
              </tr>
            </thead>
            <tbody>
              {run.segments.map((s, i) => (
                <tr key={i} className="border-t border-zinc-100">
                  <td className="py-1.5 pr-2 font-mono text-xs">{filterLabel(s.segment_filter)}</td>
                  <td className="py-1.5 pr-2">
                    <div className="flex items-center gap-2">
                      <span className="inline-block h-1.5 rounded bg-indigo-500" style={{ width: `${(Math.min(Math.abs(s.explained_share.value), maxShare) / maxShare) * 48}px` }} />
                      <Ev id={s.explained_share.ev_id} />
                    </div>
                  </td>
                  <td className="py-1.5 pr-2">
                    <Ev id={s.users_affected_share.ev_id} />
                  </td>
                  <td className="py-1.5 text-right">
                    <Ev id={s.surprise.ev_id} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Ruled out">
          <ul className="space-y-2 text-sm text-zinc-700">
            {m.ruled_out.map((t, i) => (
              <li key={i} className="flex gap-2">
                <span className="mt-0.5 inline-flex h-4 w-4 flex-none items-center justify-center rounded border border-zinc-300 text-[10px] text-indigo-600">
                  ✓
                </span>
                <span>
                  <Prose text={t} />
                </span>
              </li>
            ))}
          </ul>
          {m.where.length > 0 && (
            <>
              <h3 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-zinc-500">Where</h3>
              <ul className="space-y-1 text-sm text-zinc-700">
                {m.where.map((t, i) => (
                  <li key={i}>
                    <Prose text={t} />
                  </li>
                ))}
              </ul>
            </>
          )}
          {(m.why.length > 0 || m.unverified_leads.length > 0) && (
            <>
              <h3 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-zinc-500">Why / leads</h3>
              <ul className="space-y-1 text-sm text-zinc-700">
                {m.why.map((t, i) => (
                  <li key={i}>
                    <Prose text={t} />
                  </li>
                ))}
                {m.unverified_leads.map((t, i) => (
                  <li key={`u${i}`} className="text-zinc-500">
                    Unverified: <Prose text={t} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
        <Card title="Agent trace" right={`${run.trace.length} tool calls · ${run.agent} agent · memo: ${m.source}`}>
          <ol className="relative space-y-2 border-l border-zinc-200 pl-4">
            {run.trace.map((t, i) => (
              <li key={i} className="relative text-xs">
                <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-indigo-500" />
                <div className="flex items-baseline gap-2">
                  <span className="font-mono font-semibold text-zinc-900">{t.tool}</span>
                  <span className="font-mono text-zinc-500">
                    {Object.entries(t.args)
                      .map(([k, a]) => `${k}=${typeof a === "string" ? a : JSON.stringify(a)}`)
                      .join(" ")}
                  </span>
                </div>
                {t.ev_ids.length > 0 && (
                  <div className="mt-0.5 text-zinc-400">
                    → {t.ev_ids.length} evidence rows (ev:{t.ev_ids[0]}
                    {t.ev_ids.length > 1 ? `…${t.ev_ids[t.ev_ids.length - 1]}` : ""})
                  </div>
                )}
              </li>
            ))}
          </ol>
        </Card>
      </div>

      {run.context_events.length > 0 && (
        <div className="mt-4">
          <Card title="Context events in the 10 days before" right="deploys · experiments · marketing · vendor incidents">
            <ul className="divide-y divide-zinc-100 text-xs">
              {run.context_events.map((e) => (
                <li key={e.event_id} className="flex gap-3 py-1.5">
                  <span className="w-32 flex-none font-mono text-zinc-500">{e.ts}</span>
                  <span className="w-28 flex-none text-zinc-500">{e.source}</span>
                  <span className="font-mono text-zinc-800">{e.event_id}</span>
                  <span className="text-zinc-600">{e.note}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </LedgerCtx.Provider>
  );
}
