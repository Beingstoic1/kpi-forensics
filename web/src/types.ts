export type Unit = "pct" | "pp" | "count" | "z" | "hours" | "ratio";

export interface Evidence {
  ev_id: string;
  label: string;
  value: number;
  unit: Unit;
  formula: string;
  inputs_hash: string;
  inputs: Record<string, unknown>;
  sql_or_code_ref: string;
  created_by_tool: string;
}

export interface Num {
  ev_id: string;
  value: number;
  unit: Unit;
}

export interface Candidate {
  segment_filter: Record<string, string>;
  explained_share: Num;
  surprise: Num;
  users_affected_share: Num;
  ev_ids: string[];
}

export interface Verdict {
  class: string;
  rule: number;
  confidence: string;
  owner: string;
  action: string;
  action_keyword: string | null;
  explained_share: Num | null;
  root_segments: Candidate[];
  reasons: string[];
}

export interface Memo {
  title: string;
  tldr: string;
  what_moved: string[];
  where: string[];
  why: string[];
  ruled_out: string[];
  unverified_leads: string[];
  source: string;
  lint_violations: unknown[];
}

export interface TraceStep {
  tool: string;
  args: Record<string, unknown>;
  ev_ids: string[];
  tokens: number;
  latency_ms: number;
}

export interface SeriesPoint {
  date: string;
  value: number | null;
  baseline: number | null;
  band: number | null;
  incident: boolean;
}

export interface WaterfallItem {
  label: string;
  ev_id: string;
  value: number;
}

export interface ContextEvent {
  event_id: string;
  source: string;
  ts: string;
  fields: Record<string, unknown>;
  note: string;
}

export interface RunRecord {
  scenario_id: string;
  agent: string;
  metric: string;
  date: string;
  tier: string;
  verdict: Verdict;
  memo: Memo;
  evidence: Evidence[];
  trace: TraceStep[];
  series: SeriesPoint[];
  waterfall: { kind: "funnel" | "mixrate"; dim?: string; items: WaterfallItem[] };
  segments: Candidate[];
  scores: Record<string, unknown>;
  context_events: ContextEvent[];
  expected: { class?: string };
}

export interface IndexEntry {
  id: string;
  metric: string;
  date: string;
  class: string;
  confidence: string;
  delta_rel: Evidence;
  tldr: string;
  owner: string;
  evidence: Evidence[];
  source?: string;
  tier?: string;
  expected_class?: string | null;
  spark?: (number | null)[];
}

export interface Target {
  metric: string;
  value: number | null;
  target: string;
  met: boolean | null;
}

export interface EvalSummary {
  n: number;
  class_accuracy: number;
  top1_accuracy_easy_medium: number;
  top3_accuracy: number;
  false_alarm_rate: number;
  explained_share_error_median: number | null;
  action_accuracy: number;
  linter_violations: number;
  memo_fidelity: number | null;
  tool_calls_mean: number;
  tokens_mean: number;
  seconds_mean: number;
  by_tier: Record<string, { n: number; class_accuracy: number }>;
  by_metric: Record<string, { n: number; class_accuracy: number }>;
  confusion: Record<string, Record<string, number>>;
  classes: string[];
  subsets: Record<string, number | null>;
}

export interface EvalScenario {
  id: string;
  metric: string;
  tier: string;
  expected: string;
  predicted: string;
  class_correct: boolean;
  top1: number | null;
  effect_sigmas: number;
}

export interface EvalReport {
  split: string;
  created: string;
  seed: number;
  agents: Record<string, { summary: EvalSummary; targets: Target[]; scenarios: EvalScenario[] }>;
}

export interface Calibration {
  n_days: number;
  expected_rate: number;
  ci95_count: [number, number];
  z_alerts: number;
  cusum_alarms: number;
  full_alert_rate: number;
  inside_ci: boolean;
}

export interface DemoIncident {
  id: string;
  origin: string;
  metric: string;
  date: string;
  detected: boolean;
  expected: string;
  predicted: string;
  class_correct: boolean;
  top_segment: Record<string, string> | null;
  run_id: string;
}

export interface DemoReport {
  dataset: string;
  notes: string;
  summary: {
    incidents: number;
    detected: number;
    class_correct: number;
    top1_mean: number | null;
    alert_days: Record<string, number>;
    unexplained_alert_days: number;
    ongoing_cusum_days: number;
    investigations: number;
    linter_violations: number;
  };
  incidents: DemoIncident[];
  unexplained_alerts: { metric: string; date: string; kind: string; z: number; predicted: string; run_id: string }[];
}
