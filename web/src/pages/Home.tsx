import { Link } from "react-router-dom";
import { CLASS_LABEL, METRIC_LABEL, REPO_URL, pctText, useJson } from "../data";
import type { DemoReport, EvalReport, IndexEntry } from "../types";
import { ClassBadge } from "../components/ClassBadge";
import { Ev, LedgerCtx, Prose } from "../components/Ev";
import { Spark } from "../components/Spark";
import { IconArrow, IconGithub, IconShield } from "../components/Icons";

function Stat({ value, label, sub }: { value: string; label: string; sub?: string }) {
  return (
    <div className="card p-4">
      <div className="text-2xl font-semibold tracking-tight tabular-nums">{value}</div>
      <div className="mt-1 text-sm text-ink2">{label}</div>
      {sub && <div className="mt-0.5 text-xs text-ink3">{sub}</div>}
    </div>
  );
}

const STEPS = [
  ["Detect", "A same-weekday median baseline, robust z and CUSUM flag the day. Completeness, cohort maturity, calendar and client/server checks run before any blame is assigned."],
  ["Decompose", "Funnel log-decomposition, mix versus rate, and an adapted Adtributor search over every dimension find where the move lives."],
  ["Cite", "Every number lands in an evidence ledger with its formula and inputs. The agent sees ev_ids and writes {{ev:0042}}, never digits."],
  ["Gate", "A linter rejects any memo that contains a number the engine did not compute. A fixed decision table, not the model, picks the class."],
];

export default function Home() {
  const idx = useJson<IndexEntry[]>("runs/index.json");
  const dev = useJson<EvalReport>("evals/dev.json");
  const demo = useJson<DemoReport>("evals/demo_fintech-demo.json");
  const s = dev.data?.agents.deterministic.summary;
  const d = demo.data?.summary;
  const hero = idx.data?.find((r) => r.id.startsWith("S01")) ?? idx.data?.[0];
  return (
    <div className="space-y-16">
      <section className="grid items-center gap-10 pt-4 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1 text-xs text-ink2">
            <IconShield className="h-3.5 w-3.5 text-accent" /> Numeric firewall · zero invented numbers
          </span>
          <h1 className="mt-5 text-4xl font-semibold leading-[1.1] tracking-tight sm:text-5xl">
            Why did the KPI move?
            <br />
            <span className="text-accent">Answers that cite every number.</span>
          </h1>
          <p className="mt-5 max-w-xl text-[17px] leading-relaxed text-ink2">
            KPI Forensics investigates drops in fintech metrics such as card activation and authorisation rate. It
            separates tracking loss, late data, calendar effects and traffic mix from real product problems, then
            writes the memo. The AI may only cite numbers the engine computed.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to={hero ? `/incident/${hero.id}` : "/inbox"} className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white shadow-card transition hover:opacity-90">
              Open an investigation <IconArrow />
            </Link>
            <Link to="/inbox" className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2.5 text-sm font-medium text-ink transition hover:bg-surface2">
              Browse all incidents
            </Link>
            <a href={REPO_URL} className="inline-flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm text-ink2 transition hover:text-ink">
              <IconGithub /> Source
            </a>
          </div>
          <p className="mt-6 text-sm text-ink3">
            Project #1 (compliance MCP server) controls what an AI agent is allowed to <em>do</em>. KPI Forensics
            controls what it is allowed to <em>claim</em>.
          </p>
        </div>

        {hero && (
          <Link to={`/incident/${hero.id}`} className="card group block p-5 transition hover:border-accent">
            <div className="flex items-center justify-between">
              <span className="eyebrow">Featured incident</span>
              <span className="font-mono text-xs text-ink3">{hero.date}</span>
            </div>
            <div className="mt-3 flex items-center gap-2">
              <ClassBadge cls={hero.class} size="lg" />
              <span className="text-sm text-ink2">{CLASS_LABEL[hero.class]}</span>
            </div>
            <div className="mt-4 flex items-end justify-between gap-4">
              <div>
                <div className="text-sm text-ink2">{METRIC_LABEL[hero.metric] ?? hero.metric}</div>
                <div className="mt-1 text-3xl font-semibold tracking-tight">
                  <Ev ev={hero.delta_rel} />
                </div>
              </div>
              {hero.spark && <Spark values={hero.spark} w={180} h={56} />}
            </div>
            <p className="mt-4 border-t border-line pt-4 text-sm leading-relaxed text-ink2">
              <LedgerCtx.Provider value={new Map(hero.evidence.map((e) => [e.ev_id, e]))}>
                <Prose text={hero.tldr} />
              </LedgerCtx.Provider>
            </p>
            <div className="mt-4 flex items-center justify-between text-xs text-ink3">
              <span>Routed to {hero.owner} · confidence {hero.confidence}</span>
              <span className="inline-flex items-center gap-1 text-accent transition group-hover:translate-x-0.5">
                Read the memo <IconArrow className="h-3.5 w-3.5" />
              </span>
            </div>
          </Link>
        )}
      </section>

      <section>
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="text-lg font-semibold tracking-tight">Results</h2>
          <Link to="/evals" className="text-sm text-accent hover:underline">
            Full evaluation →
          </Link>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat value={s ? pctText(s.class_accuracy, 0) : "…"} label="Root-cause class accuracy" sub={s ? `${s.n} scenarios, target 85%` : undefined} />
          <Stat value={d ? `${d.detected}/${d.incidents}` : "…"} label="Incidents found unaided" sub="scan-first run on raw files" />
          <Stat value={s ? String(s.linter_violations) : "…"} label="Invented numbers in memos" sub="the hard gate" />
          <Stat value={s ? pctText(s.false_alarm_rate, 0) : "…"} label="False-alarm rate" sub="on no-anomaly scenarios" />
        </div>
      </section>

      <section>
        <h2 className="mb-4 text-lg font-semibold tracking-tight">How an answer is built</h2>
        <ol className="grid gap-3 md:grid-cols-4">
          {STEPS.map(([t, body], i) => (
            <li key={t} className="card p-5">
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-accentsoft font-mono text-xs font-semibold text-accentink">{i + 1}</div>
              <h3 className="mt-3 font-semibold">{t}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-ink2">{body}</p>
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-ink3">
          <Link to="/how" className="text-accent hover:underline">
            Architecture and the numeric firewall →
          </Link>
        </p>
      </section>

      <section className="card flex flex-col items-start justify-between gap-4 p-6 md:flex-row md:items-center">
        <div>
          <h2 className="font-semibold">Run it yourself</h2>
          <p className="mt-1 text-sm text-ink2">
            One command generates a 3.4M-row fintech warehouse export, ingests it, scans every day and scores the
            findings.
          </p>
        </div>
        <code className="rounded-lg bg-surface2 px-3 py-2 font-mono text-sm text-ink">uv sync && uv run kf demo</code>
      </section>
    </div>
  );
}
