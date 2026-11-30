# KPI Forensics — Claude Code setup, kickoff and Gemini Flash prompts

Order of operations:
1. Install the tools in §1.
2. Create the repo and put `SPEC.md` at the root.
3. Add the `.claude/` files from §2 and the `CLAUDE.md` from §3.
4. Install the plugins in §4.
5. Paste the kickoff message from §5 **in plan mode** (press Shift+Tab until the status bar shows plan mode).

---

## 1. Local tools (install once)

| Tool | Why | Install |
|---|---|---|
| git + GitHub CLI `gh` | repo, PRs, Actions (no GitHub MCP needed) | `brew install gh` or the OS package; then `gh auth login` |
| `uv` | Python 3.12 + deps + lockfile | `curl -LsSf https://astral.sh/uv/install.sh \| sh` then `uv python install 3.12` |
| Node 22 LTS | Vite web app, LSP servers | nodejs.org or `nvm install 22` |
| `jq` | the hooks below parse JSON with it | `brew install jq` / `apt-get install jq` |
| `pyright` | needed by the pyright-lsp plugin | `npm i -g pyright` |
| `typescript-language-server` + `typescript` | needed by the typescript-lsp plugin | `npm i -g typescript-language-server typescript` |
| Vercel CLI | static deploy on Day 9 | `npm i -g vercel` |
| DuckDB CLI (optional) | poke at cubes by hand | `brew install duckdb` |

**API keys for the app's own LLM calls:** your Claude Code subscription does not cover API calls made by the code you build.
- Create `ANTHROPIC_API_KEY` in the Anthropic Console and set a low monthly spend limit.
- Get `GEMINI_API_KEY` free from Google AI Studio.
- Put both in `.env`; the settings below stop Claude Code from reading that file.

---

## 2. `.claude/` configuration (commit all of it)

### 2.1 `.claude/settings.json`
```json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "permissions": {
    "allow": [
      "Bash(uv run *)", "Bash(uv add *)", "Bash(uv sync *)",
      "Bash(git add *)", "Bash(git commit *)", "Bash(git status *)", "Bash(git diff *)",
      "Bash(npm run *)", "Bash(npm install *)"
    ],
    "deny": [
      "Read(./.env)", "Read(./.env.*)",
      "Read(./eval/holdout/**)", "Edit(./eval/holdout/**)"
    ]
  },
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [{ "type": "command", "command": "bash .claude/hooks/py-lint.sh" }]
      }
    ],
    "Stop": [
      {
        "hooks": [{ "type": "command", "command": "bash .claude/hooks/stop-tests.sh" }]
      }
    ]
  }
}
```
The holdout deny rule is a second line of defence. The real protection is keeping the holdout files outside the repo until Day 7 (SPEC §9.5): deny rules don't stop `grep -r` or a Python script from reading files.

### 2.2 `.claude/hooks/py-lint.sh` — auto-format and lint every Python edit
```bash
#!/usr/bin/env bash
f=$(jq -r '.tool_input.file_path // empty')
case "$f" in
  *.py)
    uv run ruff format "$f" >/dev/null 2>&1
    if ! out=$(uv run ruff check --fix "$f" 2>&1); then
      echo "ruff found issues in $f:" >&2; echo "$out" >&2
      exit 2   # exit 2 feeds the errors back to Claude
    fi ;;
esac
exit 0
```

### 2.3 `.claude/hooks/stop-tests.sh` — Claude can't end a turn with fast tests failing
```bash
#!/usr/bin/env bash
input=$(cat)
# avoid infinite loops: if this Stop was already triggered by the hook, let it stop
[ "$(echo "$input" | jq -r '.stop_hook_active')" = "true" ] && exit 0
[ -d tests ] || exit 0
if ! out=$(uv run pytest -q -x -m "not slow" 2>&1 | tail -25); then
  echo "Fast tests are failing. Fix them before finishing:" >&2; echo "$out" >&2
  exit 2
fi
exit 0
```
Mark the generator, null-calibration and full-eval tests with `@pytest.mark.slow` so this hook stays under about 20 seconds.

### 2.4 `.claude/agents/stats-reviewer.md` — independent math review
```markdown
---
name: stats-reviewer
description: Read-only reviewer for statistical and metric math. Use after any change to src/kf/detect, src/kf/decompose or src/kf/triage.
tools: Read, Grep, Glob
model: opus
---
You are a skeptical principal data scientist reviewing a root-cause analysis engine.
Compare the implementation against the formulas in SPEC.md §6 line by line. Check for:
- ratio-of-averages vs sum(num)/sum(den);
- divide-by-zero and empty-segment handling;
- an off-by-one in the baseline window, or holidays leaking into the baseline;
- mix/rate midpoint weights;
- log-decomposition when a step rate is 0;
- JS-divergence with zero probabilities;
- Adtributor thresholds;
- CUSUM direction and reset;
- decision-table rule order;
- tests that are tautological (they compute the expected value with the same code under test).
Output a table: file:line | issue | severity (bug / risk / nit) | concrete fix. Do not edit files.
```

### 2.5 `.claude/agents/eval-integrity-auditor.md` — catches self-grading
```markdown
---
name: eval-integrity-auditor
description: Read-only auditor for evaluation honesty. Use before every eval report is committed.
tools: Read, Grep, Glob
model: sonnet
---
Audit the repo for anything that would make the eval results untrustworthy:
- scenario IDs or expected labels referenced anywhere in src/kf (other than src/kf/inject and src/kf/eval);
- engine code that reads the scenario's `expected` block;
- thresholds that differ from SPEC.md §6 and §10 without a note in PLAN.md;
- tests that assert hard-coded results copied from a run;
- any path touching eval/holdout outside `kf eval --split holdout`;
- numbers in memo templates that bypass the ledger.
Output PASS/FAIL per check, with file:line evidence. Do not edit files.
```

### 2.6 `.claude/skills/session-close/SKILL.md` — end-of-day ritual, run as `/session-close`
```markdown
---
name: session-close
description: End-of-session checklist for KPI Forensics
disable-model-invocation: true
---
1. Run the full suite: `uv run pytest -q` (including slow tests). Report the pass/fail counts.
2. If anything under src/kf/{detect,decompose,triage} changed today, run the stats-reviewer subagent and fix every "bug" item.
3. If an eval report was produced today, run the eval-integrity-auditor subagent.
4. Update PLAN.md: done today, next session's first task, blockers, and any spec deviations with reasons.
5. Commit with a conventional commit message.
6. Print a 5-line summary for Shubham.
```

---

## 3. `CLAUDE.md` (repo root — keep it short; it loads every session)

```markdown
# KPI Forensics — standing instructions

The source of truth is SPEC.md. Do not load the whole spec every session: read §1 (numeric firewall), §14 (working agreements) and the §12 row for the current day, plus any section that row references.

Hard rules:
- All math is deterministic Python/SQL. The LLM never produces numbers; it writes {{ev:NNNN}} placeholders only.
- Metric definitions live only in config/metrics.yaml.
- Never read eval/holdout/**. Never hard-code scenario answers or special-case scenario IDs.
- Never relax a threshold, target or MUST to make a test pass. Stop and explain instead.
- TDD for src/kf/{decompose,detect,triage,ledger}.
- Use Context7 for library APIs (DuckDB, Pydantic v2, Typer, Recharts, Vite) instead of guessing.
- Log every eval miss in eval/FAILURES.md.
- End every session with /session-close.

Commands:
- uv run pytest -q -m "not slow"   # fast
- uv run pytest -q                 # full
- uv run kf generate --seed 42
- uv run kf eval --split dev
- uv run kf export-demo
```
Don't `@import` SPEC.md into CLAUDE.md. That would load about 9k tokens into every session.

---

## 4. Plugins (official marketplace) — install only these

| Plugin | When | Install | Why |
|---|---|---|---|
| `pyright-lsp` | Day 0, keep on | `/plugin install pyright-lsp@claude-plugins-official` | Live type errors after each edit; catches Pydantic and interface drift |
| `context7` | Day 0, keep on | `/plugin install context7@claude-plugins-official` | Current library docs; stops hallucinated DuckDB and Recharts APIs |
| `typescript-lsp` | Day 8 | `/plugin install typescript-lsp@claude-plugins-official` | Web app type safety |
| `frontend-design` | Day 8 | `/plugin install frontend-design@claude-plugins-official` | Better UI than default Tailwind templates |
| `playwright` | Days 8–9 | `/plugin install playwright@claude-plugins-official` | Claude clicks through the 30-second recruiter path and screenshots it |

- **Skip:** a GitHub MCP (use `gh`), a DuckDB MCP (Claude can run the CLI or Python), and a Vercel MCP (use the CLI).
- **Keep the count low.** Every plugin adds context to each turn; check the cost with `claude plugin details <name>`, and disable the UI plugins outside Days 8–9.
- **Bundled skills worth using:** `/code-review` at the end of Days 3, 5 and 6.

**Model and effort:**
- Opus for the kickoff, Day 3 (decomposition), Day 5 (ledger and linter) and Day 6 (agent loop).
- Sonnet is fine for Days 1, 2, 4, 8 and 9.
- Switch with `/model`. Run one session per day and `/clear` between days; PLAN.md is the handoff.

---

## 5. Kickoff message for Claude Code (paste in plan mode)

```text
You are the lead engineer on KPI Forensics, a portfolio project that must hold up to scrutiny from a Lead Product Analyst / Senior PM hiring panel at a fintech (Revolut / Stripe / Tide calibre).

Read SPEC.md end to end (this one time only). Then produce a plan containing:
1. your restatement of the product in 5 lines;
2. the milestones from SPEC §12, with your estimate in hours for each;
3. every ambiguity or contradiction you found in the spec, each with a proposed resolution;
4. the top 5 technical risks and how you'll de-risk each early (especially: non-trivial scenarios, Adtributor on ratio metrics, counterfactual ground truth, and keeping the Stop-hook test suite fast);
5. the exact Pydantic models for Evidence, CandidateCause, Verdict and Memo, and the tool signatures from SPEC §7.1, as code.

When I approve the plan, write it to PLAN.md, then execute Day 0 and Day 1 only:
- Day 0: skeleton, pyproject, CI. The .claude/ config, hooks and CLAUDE.md are already in place; verify the hooks fire by making a deliberate ruff violation, then fixing it.
- Day 1: SPEC §12 Day 1, TDD for math modules, committing at each acceptance criterion.

Finish with /session-close, then report:
(a) what was built;
(b) the pytest summary;
(c) observed base rates vs SPEC §4 targets, in a table;
(d) the next step.
```

### Per-day messages (start each in plan mode after `/clear`)

**Day 2 — detection**
```text
Read PLAN.md and SPEC §12 Day 2 with its referenced sections. Write the unit tests first for robust z, CUSUM, completeness and reconciliation, using small hand-built series where the expected values are computed by hand (show the hand calculations as comments). Then implement. Finish with the 200-day null calibration (mark it slow) and report the alert rate with its binomial 95% CI. End with /session-close.
```

**Day 3 — decomposition and the decision table (Opus)**
```text
Read PLAN.md and SPEC §6.5–6.8. Start with Hypothesis property tests for the mix/rate identity and funnel share sums. Implement Adtributor per §6.7, including the ratio-metric EP via mix/rate contributions and the parsimony pair drill, then the decision table per §6.8. Build a Simpson's-paradox fixture (every segment flat, aggregate down because of mix) and prove it classifies as MIX_SHIFT. Show me 3 example CandidateCause outputs. Run the stats-reviewer subagent before /session-close.
```

**Day 4 — injector and scenarios**
```text
Read PLAN.md and SPEC §9. Implement the injector with counterfactual ground truth: generate the world twice with the same seed (with and without injections) and compute explained_share from the diff. Validate the Flash-generated YAMLs in scenarios/dev/ against the schema. Report a table per scenario: tier, effect in σ units, affected traffic share and computed explained_share. Flag any scenario whose tier label disagrees with SPEC §9.3. End with /session-close.
```

**Day 5 — ledger, linter and deterministic agent (Opus)**
```text
Read PLAN.md and SPEC §1, §7.3 and §8. Build the ledger, renderer and number linter, with adversarial linter tests ("6%", "~6", "six percent", "a third", "doubled", a version number that is in the allowlist, a date). Then build the deterministic baseline agent and the template memo, and run them on all dev scenarios. Paste one rendered memo. Run /code-review, then /session-close.
```

**Day 6 — LLM agent and evals (Opus)**
```text
Read PLAN.md and SPEC §7, §10. Build the LLM agent loop with the replay cache (use KF_CHEAP_MODEL while developing), then the eval harness and ablation. Run on dev only. Give me the results table vs SPEC §10 targets, the confusion matrix, accuracy by tier and the ablation. Log every miss in eval/FAILURES.md. Run the eval-integrity-auditor subagent, then /session-close.
```

**Day 7 — iterate, freeze, holdout**
```text
Read PLAN.md and eval/FAILURES.md. You may make at most 3 improvement rounds on the dev set; propose each change and wait for my OK before any threshold change. Then freeze: tag the commit `eval-freeze`. I will then copy the holdout into eval/holdout/. Run `uv run kf eval --split holdout` exactly once with KF_AGENT_MODEL, and commit the report unedited. Run the eval-integrity-auditor, then /session-close.
```

**Day 8 — web app (enable the typescript-lsp, frontend-design and playwright plugins)**
```text
Read PLAN.md and SPEC §11. Run export-demo, then build the web app. The recruiter path is: inbox → top incident → verdict card visible without scrolling → hover a number to see its formula → Evals tab. When it builds, use Playwright to click through that path at 1440×900 and 390×844, screenshot each step, and fix anything broken or ugly. End with /session-close.
```

**Day 9 — README and deploy**
```text
Write README.md per SPEC §15:
- an opening line and the Project #1 positioning sentence;
- a GIF placeholder;
- the results table (dev, holdout, ablation) generated from the report JSON, not typed by hand;
- a Mermaid architecture diagram;
- "How the numeric firewall works" in under 150 words;
- honest limitations;
- "What changes with real data".
Deploy the static site with the Vercel CLI. Use Playwright to time a cold load of the 30-second path and report it. End with /session-close.
```

---

## 6. Gemini Flash prompts

### F1 — dev scenario YAMLs (before Day 4)
```text
You are generating test scenarios for a root-cause analysis engine on a synthetic neobank. Output ONLY valid YAML documents separated by `---`. No prose.

Schema (follow exactly):
<paste SPEC §9.1 schema block>

Allowed injection types and their fields:
<paste SPEC §9.2>

Dimension values:
- country: UK, IE, DE, FR
- platform: ios, android, web
- app_version: ios 7.1-7.5, android 5.0-5.4
- channel: organic, paid_social, referral, app_store_search, partner
- device_tier: low, mid, high, n/a
- kyc_vendor: vendor_a (UK, IE), vendor_b (DE, FR)
- bin_range: BIN_R1..BIN_R6
- txn_type: pos, online, atm
- three_ds: y, n
- acquirer_route: route_1, route_2

Data window: 2026-01-05 to 2026-04-04. Incident dates must fall between 2026-02-02 and 2026-04-01 (the engine needs 4 weeks of history).

Produce 30 scenarios by expanding these templates into 2 variants each (vary segment, magnitude, date and tier):
<paste SPEC §9.4 table>

Rules:
- Balance tiers at roughly 10 easy / 12 medium / 8 hard.
- Include at least 3 NO_ANOMALY nulls, 2 CALENDAR_EXPECTED and 2 MULTI_CAUSE scenarios.
- Every scenario must have 1-3 context_events. At least 8 scenarios must include a distractor context event (a deploy or campaign that is NOT the cause).
- Set expected.explained_share to null; the injector computes it.
- Context notes must read like real release notes or ops messages: specific and terse, no hints such as "this will cause a drop".
- Never mention the expected class inside a context note.
```

### F2 — blind holdout (separate Flash chat, any time before Day 7)
```text
<paste the F1 prompt body>

Changes for this batch: generate 20 NEW scenarios for a blind holdout.
- Use dates and segment combinations that differ from typical choices; widen magnitudes, including effects between 2σ and 3σ.
- Include 4 scenarios combining the country/kyc_vendor confound with a distractor deploy.
- Set split: holdout.
```
Save the output to `~/kf-holdout/`, **outside the repo**, and don't mention it to Claude Code until Day 7.

### F3 — context corpus (before Day 4)
```text
Generate realistic operational context CSVs for a UK/EU neobank between 2026-01-05 and 2026-04-04. Output four CSV code blocks only.

1. deploy_log.csv: ts, platform, version, rollout_pct, owner_team, note
   - iOS 7.1 to 7.5 and Android 5.0 to 5.4, one release about every 14 days per platform, each with rollout rows at 1/10/50/100% over 7 days.
   - Notes are terse release-note style ("Card activation screen: new illustration; analytics SDK 3.9 to 4.0"). Most releases are harmless.
2. experiment_log.csv: experiment_id, start, end, surface, allocation, primary_metric, owner, description (12 experiments).
3. marketing_calendar.csv: campaign_id, start, end, channel, country, daily_budget_gbp, description (10 campaigns, including 2 large paid_social bursts).
4. vendor_incidents.csv: ts_start, ts_end, vendor, component, severity, status_page_text (6 incidents, 4 of them minor and irrelevant).

Then append the rows needed to support these scenario context_events:
<paste the context_events from the dev YAMLs>
Keep their IDs and timestamps consistent.
```

### F4 — parametrized test boilerplate (Day 6)
```text
Write pytest code only. Create tests/test_scenarios_dev.py that:
- discovers every YAML in scenarios/dev/;
- for each, calls kf.inject.load_scenario(path), kf.inject.apply(world, scenario) and kf.agent.run_deterministic(alert);
- asserts the Verdict.class_ equals scenario.expected.class;
- asserts the top candidate segment is among expected.root_segments when the class is RATE_CHANGE_LOCALIZED or INSTRUMENTATION;
- asserts there are 0 linter violations in the rendered memo.
Use pytest.mark.parametrize with ids=scenario.id, mark the module with pytest.mark.slow, and use a session-scoped fixture for the base world (seed 42).
Do not invent functions beyond these interfaces:
<paste the Pydantic models and function signatures from PLAN.md>
```

### F5 — web components (Day 8)
```text
Write React + TypeScript + Tailwind components only (no backend).
Read the run JSON shape below and build:
- AlertCard;
- VerdictCard (class badge colour map, TL;DR, explained share, confidence, owner, action);
- MetricChart (Recharts line with a baseline band and an anomaly dot);
- ContributionWaterfall;
- SegmentTable;
- EvidenceNumber (inline number whose hover tooltip shows ev_id, formula and inputs);
- TraceTimeline;
- ConfusionMatrix.
Neutral greys, one indigo accent, dense layout, and accessible contrast.
JSON shape:
<paste export-demo JSON schema>
```
