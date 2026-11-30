import { Link } from "react-router-dom";
import { filterLabel, useJson } from "../data";
import type { Calibration, DemoReport, EvalReport, EvalSummary, Target } from "../types";
import { Card, Status } from "../components/ClassBadge";

const p = (v: number | null | undefined, d = 1) => (v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(d)}%`);
const SHORT: Record<string, string> = {
  DATA_PIPELINE: "PIPE",
  INSTRUMENTATION: "INSTR",
  NO_ANOMALY: "NONE",
  CALENDAR_EXPECTED: "CAL",
  MIX_SHIFT: "MIX",
  MULTI_CAUSE: "MULTI",
  RATE_CHANGE_LOCALIZED: "LOCAL",
  RATE_CHANGE_BROAD: "BROAD",
  INCONCLUSIVE: "INCONC",
};

function Confusion({ s }: { s: EvalSummary }) {
  const cls = s.classes;
  const max = Math.max(1, ...Object.values(s.confusion).flatMap((r) => Object.values(r)));
  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-0.5 text-xs">
        <thead>
          <tr>
            <th className="p-1 text-left font-normal text-ink3">expected ↓ / predicted →</th>
            {cls.map((c) => (
              <th key={c} className="p-1 font-mono font-normal text-ink3" title={c}>
                {SHORT[c] ?? c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cls
            .filter((e) => s.confusion[e])
            .map((e) => (
              <tr key={e}>
                <td className="p-1 font-mono text-ink2">{e}</td>
                {cls.map((c) => {
                  const n = s.confusion[e]?.[c] ?? 0;
                  const diag = e === c;
                  const share = Math.round((diag ? 18 + 72 * (n / max) : 14 + 40 * (n / max)) * 10) / 10;
                  const bg = n === 0 ? "transparent" : `color-mix(in srgb, ${diag ? "var(--accent)" : "var(--neg)"} ${share}%, var(--surface))`;
                  return (
                    <td key={c} className="h-9 w-14 rounded text-center font-mono" title={`expected ${e}, predicted ${c}: ${n}`} style={{ background: bg, color: n && diag && n / max > 0.5 ? "white" : "var(--ink)" }}>
                      {n || ""}
                    </td>
                  );
                })}
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}

function Targets({ ts }: { ts: Target[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <tbody>
          {ts.map((t) => (
            <tr key={t.metric} className="border-t border-line">
              <td className="py-1.5 font-mono text-xs">{t.metric}</td>
              <td className="py-1.5 text-right tabular-nums">{t.value === null ? "n/a" : t.value}</td>
              <td className="py-1.5 pl-3 text-xs text-ink3">{t.target}</td>
              <td className="py-1.5 text-right">
                <Status ok={t.met}>{t.met === null ? "n/a" : t.met ? "met" : "miss"}</Status>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Evals() {
  const dev = useJson<EvalReport>("/evals/dev.json");
  const hold = useJson<EvalReport>("/evals/holdout.json");
  const cal = useJson<Calibration>("/evals/calibration.json");
  const demo = useJson<DemoReport>("/evals/demo_fintech-demo.json");
  if (dev.error) return <p className="text-red-600">Could not load dev report: {dev.error}</p>;
  if (!dev.data) return <p className="text-ink3">Loading…</p>;
  const det = dev.data.agents.deterministic;
  const s = det.summary;
  const llm = dev.data.agents.llm;
  const hs = hold.data?.agents.deterministic?.summary;
  const lint = Object.values(dev.data.agents).reduce((a, b) => a + b.summary.linter_violations, 0);
  const rows: [string, (x: EvalSummary) => string][] = [
    ["Class accuracy", (x) => p(x.class_accuracy)],
    ["Top-1 segment (easy + medium)", (x) => p(x.top1_accuracy_easy_medium)],
    ["Top-3 segment", (x) => p(x.top3_accuracy)],
    ["False-alarm rate", (x) => p(x.false_alarm_rate)],
    ["Explained-share error (median)", (x) => (x.explained_share_error_median === null ? "n/a" : x.explained_share_error_median.toFixed(3))],
    ["Action accuracy", (x) => p(x.action_accuracy)],
    ["Linter violations", (x) => String(x.linter_violations)],
    ["Memo fidelity", (x) => p(x.memo_fidelity)],
    ["Tool calls (mean)", (x) => x.tool_calls_mean.toFixed(1)],
    ["Tokens (mean)", (x) => Math.round(x.tokens_mean).toLocaleString("en-US")],
  ];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Evaluation</h1>
          <p className="mt-1 text-sm text-ink2">
            {s.n} dev scenarios, seed {dev.data.seed}, report {dev.data.created}. Misses are explained in eval/FAILURES.md.
          </p>
        </div>
        <span className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold text-white ${lint === 0 ? "bg-good" : "bg-crit"}`}>
          <span aria-hidden="true">{lint === 0 ? "✓" : "✕"}</span> Linter violations: {lint}
        </span>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Targets (deterministic agent, dev)">
          <Targets ts={det.targets} />
        </Card>
        <Card title="Accuracy by tier" right="class accuracy">
          <div className="space-y-2">
            {["easy", "medium", "hard"].map((t) => {
              const b = s.by_tier[t];
              if (!b) return null;
              return (
                <div key={t} className="flex items-center gap-3 text-sm">
                  <span className="w-16 text-ink2">{t}</span>
                  <div className="h-2.5 flex-1 rounded-full bg-surface2">
                    <div className="h-2.5 rounded-full bg-accent" style={{ width: `${b.class_accuracy * 100}%` }} />
                  </div>
                  <span className="w-24 text-right tabular-nums">
                    {p(b.class_accuracy, 0)} <span className="text-xs text-ink3">n={b.n}</span>
                  </span>
                </div>
              );
            })}
          </div>
          <h3 className="mb-2 mt-5 text-xs font-semibold uppercase tracking-wide text-ink3">By metric</h3>
          {Object.entries(s.by_metric).map(([m, b]) => (
            <div key={m} className="flex justify-between text-sm">
              <span className="font-mono text-xs">{m}</span>
              <span className="tabular-nums">
                {p(b.class_accuracy, 0)} <span className="text-xs text-ink3">n={b.n}</span>
              </span>
            </div>
          ))}
        </Card>
      </div>

      <Card title="Confusion matrix (dev, deterministic)">
        <Confusion s={s} />
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Dev vs holdout">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-ink3">
                  <th className="pb-2 font-normal" />
                  <th className="pb-2 text-right font-normal">dev</th>
                  <th className="pb-2 text-right font-normal">holdout</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, 6).map(([label, f]) => (
                  <tr key={label} className="border-t border-line">
                    <td className="py-1.5">{label}</td>
                    <td className="py-1.5 text-right tabular-nums">{f(s)}</td>
                    <td className="py-1.5 text-right tabular-nums text-ink3">{hs ? f(hs) : "pending"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!hs && (
            <p className="mt-3 text-xs text-ink3">
              The holdout split is authored separately and run once; it has not been run yet.
            </p>
          )}
        </Card>
        <Card title="Ablation: deterministic vs LLM agent">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-ink3">
                  <th className="pb-2 font-normal" />
                  <th className="pb-2 text-right font-normal">deterministic</th>
                  <th className="pb-2 text-right font-normal">LLM</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, f]) => (
                  <tr key={label} className="border-t border-line">
                    <td className="py-1.5">{label}</td>
                    <td className="py-1.5 text-right tabular-nums">{f(s)}</td>
                    <td className="py-1.5 text-right tabular-nums text-ink3">{llm ? f(llm.summary) : "not run"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!llm && (
            <p className="mt-3 text-xs text-ink3">
              The LLM column needs a recorded run (`kf eval --agent both --record`) with an API key; none was available
              for this build.
            </p>
          )}
        </Card>
      </div>

      {demo.data && <Demo rep={demo.data} />}

      {cal.data && (
        <Card title="Null calibration" right={cal.data.inside_ci ? "inside 95% CI" : "outside 95% CI"}>
          <p className="text-sm text-ink2">
            On {cal.data.n_days} pure-noise days the z-rule fired {cal.data.z_alerts} times and CUSUM {cal.data.cusum_alarms}{" "}
            times. The threshold's binomial 95% interval is {cal.data.ci95_count[0]}–{cal.data.ci95_count[1]} alerts
            (expected rate {p(cal.data.expected_rate, 2)}).
          </p>
        </Card>
      )}

      <Card title="Per-scenario results (dev)">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-ink3">
                <th className="pb-2 font-normal">Scenario</th>
                <th className="pb-2 font-normal">Tier</th>
                <th className="pb-2 font-normal">Expected</th>
                <th className="pb-2 font-normal">Predicted</th>
                <th className="pb-2 text-right font-normal">Effect σ</th>
                <th className="pb-2 text-right font-normal">Top-1</th>
              </tr>
            </thead>
            <tbody>
              {det.scenarios.map((r) => (
                <tr key={r.id} className={`border-t border-line ${r.class_correct ? "" : "bg-warnsoft"}`}>
                  <td className="py-1 font-mono">{r.id}</td>
                  <td className="py-1">{r.tier}</td>
                  <td className="py-1 font-mono">{r.expected}</td>
                  <td className="py-1 font-mono">{r.predicted}</td>
                  <td className="py-1 text-right tabular-nums">{r.effect_sigmas?.toFixed(1)}</td>
                  <td className="py-1 text-right tabular-nums">{r.top1 === null ? "" : r.top1}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function Demo({ rep }: { rep: DemoReport }) {
  const s = rep.summary;
  return (
    <Card title="Scan-first demo on raw warehouse files" right={rep.dataset}>
      <p className="mb-3 text-sm text-ink2">
        {rep.notes}. The engine scanned every day by itself, then investigated each alert; the answer key was used
        only to score the result. Detected {s.detected}/{s.incidents} · class correct {s.class_correct}/{s.incidents} ·
        {" "}{s.unexplained_alert_days} new alerts outside the key · linter violations {s.linter_violations}.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-ink3">
              <th className="pb-2 font-normal">Incident</th>
              <th className="pb-2 font-normal">Date</th>
              <th className="pb-2 font-normal">Detected</th>
              <th className="pb-2 font-normal">Expected</th>
              <th className="pb-2 font-normal">Predicted</th>
              <th className="pb-2 font-normal">Top segment</th>
            </tr>
          </thead>
          <tbody>
            {rep.incidents.map((i) => (
              <tr key={i.id} className={`border-t border-line ${i.class_correct ? "" : "bg-warnsoft"}`}>
                <td className="py-1 font-mono">
                  <Link to={`/incident/${i.run_id}`} className="text-accent hover:underline">
                    {i.id}
                  </Link>{" "}
                  <span className="text-ink3">{i.origin}</span>
                </td>
                <td className="py-1 font-mono">{i.date}</td>
                <td className="py-1">{i.detected ? "yes" : "no"}</td>
                <td className="py-1 font-mono">{i.expected}</td>
                <td className="py-1 font-mono">{i.predicted}</td>
                <td className="py-1 font-mono">{i.top_segment ? filterLabel(i.top_segment) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
