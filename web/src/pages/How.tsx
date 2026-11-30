import { Link } from "react-router-dom";
import { REPO_URL } from "../data";
import { Card } from "../components/ClassBadge";

const Box = ({ x, title, sub, accent }: { x: number; title: string; sub: string; accent?: boolean }) => (
  <g>
    <rect x={x} y={34} width={176} height={84} rx={12} fill={accent ? "var(--accent-soft)" : "var(--surface)"} stroke={accent ? "var(--accent)" : "var(--line)"} strokeWidth={1.5} />
    <text x={x + 88} y={70} textAnchor="middle" fontSize="14" fontWeight={600} fill="var(--ink)">
      {title}
    </text>
    <text x={x + 88} y={92} textAnchor="middle" fontSize="11.5" fill="var(--ink-3)">
      {sub}
    </text>
  </g>
);
const Arrow = ({ x }: { x: number }) => <path d={`M${x} 76 h22`} stroke="var(--ink-3)" strokeWidth={1.5} markerEnd="url(#arrow)" />;

const CLASSES: [string, string][] = [
  ["DATA_PIPELINE", "A source partition is short, or the cohort hasn't had its 48 hours yet. Checked first."],
  ["INSTRUMENTATION", "Client events vanished while the server ledger held: a tracking bug, not a business problem."],
  ["CALENDAR_EXPECTED", "A bank holiday or payday cycle, inside the band of its own prior occurrences."],
  ["NO_ANOMALY", "Within noise: robust z and CUSUM both quiet."],
  ["MIX_SHIFT", "Segment rates held; more traffic from a lower-converting segment moved the average."],
  ["MULTI_CAUSE", "Two independent segments each explain a material, verified share."],
  ["RATE_CHANGE_LOCALIZED", "One small segment explains most of the move: route to its owner."],
  ["RATE_CHANGE_BROAD", "Rates fell everywhere: escalate to the product owner of the step that moved."],
];

export default function How() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">How it works</h1>
        <p className="mt-2 max-w-3xl text-[15px] leading-relaxed text-ink2">
          Project #1 (compliance MCP server) controls what an AI agent is allowed to <em>do</em>. KPI Forensics controls
          what an AI agent is allowed to <em>claim</em>: arithmetic stays in Python and SQL, and language models only
          arrange citations.
        </p>
      </div>

      <Card title="Architecture: the numeric firewall">
        <div className="overflow-x-auto">
          <svg viewBox="0 0 800 150" className="w-full min-w-[640px]" role="img" aria-label="Deterministic engine feeds the evidence ledger; the agent writes placeholders; the linter and renderer produce the memo">
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M0 0 L10 5 L0 10z" fill="var(--ink-3)" />
              </marker>
            </defs>
            <Box x={2} title="Deterministic engine" sub="DuckDB · pandas · scipy" />
            <Arrow x={180} />
            <Box x={208} title="Evidence ledger" sub="ev_id · formula · inputs" accent />
            <Arrow x={386} />
            <Box x={414} title="Agent (LLM or not)" sub="tools in, {{ev:NNNN}} out" />
            <Arrow x={592} />
            <Box x={620} title="Linter + renderer" sub="no bare digits pass" accent />
            <text x={400} y={144} textAnchor="middle" fontSize="12" fill="var(--ink-3)">
              The class comes from a fixed decision table over ledger facts, never from the model.
            </text>
          </svg>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="The firewall in one example">
          <div className="space-y-3 text-sm">
            <div>
              <div className="eyebrow mb-1">Model drafts</div>
              <div className="rounded-lg border border-line bg-surface2 p-3 font-mono text-[12.5px] leading-relaxed text-ink">
                Activation fell {"{{ev:0003}}"} on Android 5.4, which explains {"{{ev:0185}}"} of the move.
              </div>
            </div>
            <div>
              <div className="eyebrow mb-1">Rejected by the linter</div>
              <div className="rounded-lg border border-line bg-critsoft p-3 font-mono text-[12.5px] leading-relaxed text-ink">
                Activation fell <mark className="rounded bg-transparent px-0.5 text-crit underline decoration-wavy">12%</mark> on Android 5.4, roughly{" "}
                <mark className="rounded bg-transparent px-0.5 text-crit underline decoration-wavy">double</mark> the usual noise.
              </div>
              <p className="mt-1 text-xs text-ink3">Bare digits and number words fail; after two retries a deterministic template writes the memo.</p>
            </div>
            <div>
              <div className="eyebrow mb-1">Reader sees</div>
              <div className="rounded-lg border border-line bg-surface p-3 text-ink">
                Activation fell <span className="border-b border-dotted border-accent font-medium">−12.6%</span> on Android 5.4, which explains <span className="border-b border-dotted border-accent font-medium">103.3%</span> of the move.
              </div>
              <p className="mt-1 text-xs text-ink3">Values are rendered from the ledger; hover any number on an incident page for its formula and inputs.</p>
            </div>
          </div>
        </Card>
        <Card title="The decision table" right="first matching rule wins">
          <ol className="space-y-2 text-sm">
            {CLASSES.map(([c, d], i) => (
              <li key={c} className="flex gap-3">
                <span className="mt-0.5 w-5 flex-none text-right font-mono text-xs text-ink3">{i + 1}</span>
                <span>
                  <span className="font-mono text-xs font-semibold text-ink">{c}</span>
                  <span className="block text-ink2">{d}</span>
                </span>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card title="1 · Compute">
          <p className="text-sm leading-relaxed text-ink2">
            Same-weekday median baseline, robust z, binomial z and CUSUM; funnel and mix/rate decomposition; adapted
            Adtributor with hierarchy collapse; completeness, maturity, calendar and client/server reconciliation.
          </p>
        </Card>
        <Card title="2 · Cite">
          <p className="text-sm leading-relaxed text-ink2">
            Every number a tool returns is registered with its formula, inputs hash and code reference. The agent sees
            ev_ids only and may write placeholders such as {"{{ev:0042}}"}.
          </p>
        </Card>
        <Card title="3 · Gate">
          <p className="text-sm leading-relaxed text-ink2">
            CI fails on a single linter violation or an unresolved placeholder. Memo fidelity is checked on every run:
            each rendered value must equal its ledger entry exactly.
          </p>
        </Card>
      </div>

      <Card title="Run it on your data">
        <div className="grid gap-4 text-sm text-ink2 md:grid-cols-2">
          <p>
            The engine needs additive daily counts by segment. A YAML mapping turns any CSV or Parquet dataset into
            that shape with DuckDB SQL: mappings for PaySim, Sparkov credit-card and IEEE-CIS fraud ship with the repo.
          </p>
          <pre className="overflow-x-auto rounded-lg bg-surface2 p-3 font-mono text-[12.5px] leading-relaxed text-ink">{`uv run kf datasets
uv run kf ingest <name>
uv run kf demo --dataset <name>`}</pre>
        </div>
        <p className="mt-3 text-sm">
          <a href={REPO_URL} className="text-accent hover:underline">
            Repository and README →
          </a>{" "}
          <span className="mx-2 text-ink3">·</span>
          <Link to="/evals" className="text-accent hover:underline">
            Evaluation →
          </Link>
        </p>
      </Card>
    </div>
  );
}
