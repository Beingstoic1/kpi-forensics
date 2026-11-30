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
