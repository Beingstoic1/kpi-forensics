import { Card } from "../components/ClassBadge";

const Box = ({ x, title, sub, accent }: { x: number; title: string; sub: string; accent?: boolean }) => (
  <g>
    <rect x={x} y={40} width={170} height={84} rx={8} fill={accent ? "#eef2ff" : "white"} stroke={accent ? "#4f46e5" : "#d4d4d8"} />
    <text x={x + 85} y={74} textAnchor="middle" fontSize="14" fontWeight={600} fill="#18181b">
      {title}
    </text>
    <text x={x + 85} y={96} textAnchor="middle" fontSize="11" fill="#71717a">
      {sub}
    </text>
  </g>
);
const Arrow = ({ x }: { x: number }) => <path d={`M${x} 82 h28`} stroke="#a1a1aa" strokeWidth={1.5} markerEnd="url(#a)" />;

export default function How() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">How it works</h1>
        <p className="mt-2 max-w-3xl text-[15px] leading-relaxed text-zinc-700">
          Project #1 (compliance MCP server) controls what an AI agent is allowed to <em>do</em>. KPI Forensics
          controls what an AI agent is allowed to <em>claim</em>.
        </p>
      </div>
      <Card title="Architecture: the numeric firewall">
        <div className="overflow-x-auto">
          <svg viewBox="0 0 800 170" className="w-full min-w-[640px]" role="img" aria-label="Deterministic engine feeds the evidence ledger; the LLM writes placeholders; the linter and renderer produce the memo">
            <defs>
              <marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M0 0 L10 5 L0 10z" fill="#a1a1aa" />
              </marker>
            </defs>
            <Box x={4} title="Deterministic engine" sub="DuckDB · pandas · scipy" />
            <Arrow x={176} />
            <Box x={206} title="Evidence ledger" sub="ev_id · formula · inputs" accent />
            <Arrow x={378} />
            <Box x={408} title="LLM agent" sub="tools in, {{ev:NNNN}} out" />
            <Arrow x={580} />
            <Box x={610} title="Linter + renderer" sub="no bare digits pass" accent />
            <text x={400} y={154} textAnchor="middle" fontSize="11" fill="#71717a">
              The class comes from a fixed decision table over ledger facts, never from the model.
            </text>
          </svg>
        </div>
      </Card>
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="1 · Compute">
          <p className="text-sm text-zinc-700">
            Detection (same-weekday median baseline, robust z, CUSUM), funnel and mix/rate decomposition, adapted
            Adtributor localisation, completeness, calendar and client/server checks. All in Python and SQL.
          </p>
        </Card>
        <Card title="2 · Cite">
          <p className="text-sm text-zinc-700">
            Every number a tool returns is registered in the ledger with its formula, inputs and code reference. The
            model sees ev_ids and may only write placeholders such as {"{{ev:0042}}"}.
          </p>
        </Card>
        <Card title="3 · Gate">
          <p className="text-sm text-zinc-700">
            The linter rejects any digit or number word in prose that is not a placeholder or an allowed name. After
            retries, a deterministic template takes over. The renderer fills values from the ledger.
          </p>
        </Card>
      </div>
    </div>
  );
}
