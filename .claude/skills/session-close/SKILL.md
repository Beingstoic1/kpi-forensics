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
