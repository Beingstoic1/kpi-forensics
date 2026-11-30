import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CLASS_LABEL, METRIC_LABEL, filterLabel, fmt, useJson } from "../data";
import type { RunRecord } from "../types";
import { Card, ClassBadge } from "../components/ClassBadge";
import { Ev, LedgerCtx, Prose } from "../components/Ev";
import { MetricChart, Waterfall } from "../components/Charts";
import { IconBack, IconCheck, IconSearch } from "../components/Icons";

function Ledger({ run }: { run: RunRecord }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ql = q.toLowerCase();
  const rows = run.evidence.filter((e) => !ql || `${e.ev_id} ${e.label} ${e.formula} ${e.created_by_tool}`.toLowerCase().includes(ql));
  return (
    <Card
      title="Evidence ledger"
      right={
        <button className="text-accent hover:underline" onClick={() => setOpen(!open)}>
          {open ? "Hide" : `Show all ${run.evidence.length} entries`}
        </button>
      }
    >
      <p className="text-sm text-ink2">
        Every number above comes from this table. The memo is stored with {"{{ev:NNNN}}"} placeholders and rendered
        from it, so prose and table cannot disagree.
      </p>
      {open && (
        <div className="mt-4">
          <label className="relative mb-3 flex items-center">
            <IconSearch className="pointer-events-none absolute left-2.5 h-4 w-4 text-ink3" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter by id, label, formula or tool"
              className="w-full rounded-lg border border-line bg-surface py-1.5 pl-8 pr-3 text-sm text-ink placeholder:text-ink3 focus:border-accent focus:outline-none"
            />
          </label>
          <div className="max-h-[28rem] overflow-auto rounded-lg border border-line">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-surface2 text-left text-ink3">
                <tr>
                  <th className="px-3 py-2 font-medium">ev_id</th>
                  <th className="px-3 py-2 font-medium">label</th>
                  <th className="px-3 py-2 text-right font-medium">value</th>
                  <th className="px-3 py-2 font-medium">formula</th>
                  <th className="px-3 py-2 font-medium">tool</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.ev_id} className="border-t border-line align-top">
                    <td className="px-3 py-1.5 font-mono text-accentink">{e.ev_id}</td>
                    <td className="px-3 py-1.5 text-ink">{e.label}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular-nums text-ink">{fmt(e)}</td>
                    <td className="px-3 py-1.5 font-mono text-ink2">{e.formula}</td>
                    <td className="px-3 py-1.5 font-mono text-ink3">{e.created_by_tool}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Card>
  );
}

export default function Incident() {
  const { id = "" } = useParams();
  const { data: run, error } = useJson<RunRecord>(`runs/${id}.json`);
  const ledger = useMemo(() => new Map((run?.evidence ?? []).map((e) => [e.ev_id, e])), [run]);
  if (error) return <p className="text-crit">Could not load {id}: {error}</p>;
  if (!run) return <p className="text-ink3">Loading…</p>;
  const v = run.verdict;
  const m = run.memo;
  const exp = run.expected?.class;
  const maxShare = Math.max(...run.segments.map((s) => Math.abs(s.explained_share.value)), 0.01);
  return (
    <LedgerCtx.Provider value={ledger}>
      <Link to="/inbox" className="inline-flex items-center gap-1.5 text-sm text-ink3 hover:text-ink">
        <IconBack className="h-3.5 w-3.5" /> All incidents
      </Link>

      {/* Verdict: above the fold */}
      <section className="card mt-3 overflow-hidden">
        <div className="border-b border-line p-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <ClassBadge cls={v.class} size="lg" />
            <span className="text-sm font-medium text-ink2">{CLASS_LABEL[v.class]}</span>
            <span className="ml-auto flex flex-wrap items-center gap-2 text-xs text-ink3">
              {exp && (
                <span className={exp === v.class ? "text-good" : "text-crit"}>
                  {exp === v.class ? "✓ matches answer key" : `✕ answer key: ${exp}`}
                </span>
              )}
              <span className="font-mono">rule {v.rule}</span>
              <span className="font-mono">{run.scenario_id}</span>
            </span>
          </div>
          <h1 className="mt-4 text-2xl font-semibold leading-snug tracking-tight">
            <Prose text={m.title.replace(/^\[[A-Z_]+\]\s*/, "").replace(run.metric, METRIC_LABEL[run.metric] ?? run.metric)} />
          </h1>
          <p className="mt-3 max-w-4xl text-[15px] leading-relaxed text-ink2">
            <Prose text={m.tldr} />
          </p>
        </div>
        <dl className="grid grid-cols-2 divide-line md:grid-cols-4 md:divide-x" style={{ background: "color-mix(in srgb, var(--surface-2) 45%, transparent)" }}>
          <div className="p-5">
            <dt className="eyebrow">Explained share</dt>
            <dd className="mt-1.5 text-2xl font-semibold">{v.explained_share ? <Ev id={v.explained_share.ev_id} /> : <span className="text-ink3">n/a</span>}</dd>
          </div>
          <div className="p-5">
            <dt className="eyebrow">Confidence</dt>
            <dd className="mt-1.5 text-2xl font-semibold capitalize">{v.confidence}</dd>
          </div>
          <div className="p-5">
            <dt className="eyebrow">Owner</dt>
            <dd className="mt-2 font-mono text-sm text-ink">{v.owner}</dd>
          </div>
          <div className="p-5">
            <dt className="eyebrow">Action</dt>
            <dd className="mt-2 text-sm leading-snug text-ink">{v.action}</dd>
          </div>
        </dl>
        {v.reasons.length > 0 && (
          <p className="border-t border-line px-6 py-3 text-xs text-ink3">
            <span className="font-medium text-ink2">Why this class:</span> {v.reasons.join("; ")}.
          </p>
        )}
      </section>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title={METRIC_LABEL[run.metric] ?? run.metric} right="band: baseline ± 3σ · dot: incident day" className="lg:col-span-2">
          <MetricChart series={run.series} />
        </Card>
        <Card title="What moved">
          <ul className="space-y-3 text-sm leading-relaxed text-ink2">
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
          title={run.waterfall.kind === "funnel" ? "Funnel step contributions" : `Mix vs rate · ${run.waterfall.dim}`}
          right={run.waterfall.kind === "funnel" ? "share of the log change" : "effect on the metric"}
        >
          <Waterfall items={run.waterfall.items} kind={run.waterfall.kind} />
        </Card>
        <Card title="Where: segments ranked by explained share" right="adapted Adtributor">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-ink3">
                  <th className="pb-2 font-normal">Segment</th>
                  <th className="pb-2 font-normal">Explained</th>
                  <th className="pb-2 text-right font-normal">Users</th>
                  <th className="pb-2 text-right font-normal">Surprise</th>
                </tr>
              </thead>
              <tbody>
                {run.segments.map((s, i) => (
                  <tr key={i} className="border-t border-line">
                    <td className="py-2 pr-2 font-mono text-xs text-ink">{filterLabel(s.segment_filter)}</td>
                    <td className="py-2 pr-2">
                      <div className="flex items-center gap-2">
                        <span className="inline-block h-1.5 w-14 overflow-hidden rounded-full bg-surface2">
                          <span
                            className="block h-full rounded-full"
                            style={{
                              width: `${(Math.min(Math.abs(s.explained_share.value), maxShare) / maxShare) * 100}%`,
                              background: s.explained_share.value >= 0 ? "var(--accent)" : "var(--neg)",
                            }}
                          />
                        </span>
                        <Ev id={s.explained_share.ev_id} />
                      </div>
                    </td>
                    <td className="py-2 pr-2 text-right">
                      <Ev id={s.users_affected_share.ev_id} />
                    </td>
                    <td className="py-2 text-right">
                      <Ev id={s.surprise.ev_id} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Ruled out" right={`${m.ruled_out.length} checks`}>
          <ul className="space-y-2.5 text-sm text-ink2">
            {m.ruled_out.map((t, i) => (
              <li key={i} className="flex gap-2.5">
                <span className="mt-0.5 flex h-4 w-4 flex-none items-center justify-center rounded-full bg-goodsoft text-good">
                  <IconCheck className="h-3 w-3" />
                </span>
                <span>
                  <Prose text={t} />
                </span>
              </li>
            ))}
          </ul>
          {m.where.length > 0 && (
            <>
              <h3 className="eyebrow mb-2 mt-6">Where</h3>
              <ul className="space-y-1.5 text-sm text-ink2">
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
              <h3 className="eyebrow mb-2 mt-6">Why · leads</h3>
              <ul className="space-y-1.5 text-sm text-ink2">
                {m.why.map((t, i) => (
                  <li key={i}>
                    <Prose text={t} />
                  </li>
                ))}
                {m.unverified_leads.map((t, i) => (
                  <li key={`u${i}`} className="text-ink3">
                    Unverified: <Prose text={t} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
        <Card title="Agent trace" right={`${run.trace.length} tool calls · ${run.agent} · memo: ${m.source}`}>
          <ol className="relative ml-1 space-y-3 border-l border-line pl-5">
            {run.trace.map((t, i) => (
              <li key={i} className="relative text-xs">
                <span className="absolute -left-[25px] top-0.5 flex h-[9px] w-[9px] rounded-full border-2 border-surface bg-accent" style={{ boxShadow: "0 0 0 2px var(--surface)" }} />
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-mono font-semibold text-ink">{t.tool}</span>
                  <span className="font-mono text-ink3">
                    {Object.entries(t.args)
                      .map(([k, a]) => `${k}=${typeof a === "string" ? a : JSON.stringify(a)}`)
                      .join(" ")}
                  </span>
                </div>
                {t.ev_ids.length > 0 && (
                  <div className="mt-0.5 text-ink3">
                    → {t.ev_ids.length} evidence rows · ev:{t.ev_ids[0]}
                    {t.ev_ids.length > 1 ? `…${t.ev_ids[t.ev_ids.length - 1]}` : ""}
                  </div>
                )}
              </li>
            ))}
          </ol>
        </Card>
      </div>

      {run.context_events.length > 0 && (
        <div className="mt-4">
          <Card title="Context in the ten days before" right="deploys · experiments · campaigns · vendor incidents">
            <ul className="divide-y divide-line text-xs">
              {run.context_events.map((e) => (
                <li key={e.event_id} className="grid grid-cols-[8.5rem_7rem_1fr] gap-3 py-2 max-sm:grid-cols-1 max-sm:gap-0.5">
                  <span className="font-mono text-ink3">{e.ts.replace("T", " ")}</span>
                  <span className="text-ink3">{e.source.replace("_", " ")}</span>
                  <span className="text-ink2">
                    <span className="mr-2 font-mono text-ink">{e.event_id}</span>
                    {e.note}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}

      <div className="mt-4">
        <Ledger run={run} />
      </div>
    </LedgerCtx.Provider>
  );
}
