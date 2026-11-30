# Bring any public dataset

KPI Forensics needs only one thing from a dataset: **additive daily counts by segment**.

Each cube row is `(date, dim_1 … dim_k, numerator count, denominator count)`. Anything event-level with a timestamp, a few categorical columns and a binary outcome fits. Examples:
- fraud flags;
- approvals and declines;
- conversions;
- churn;
- loan defaults by origination day;
- chargebacks.

## Three steps

1. **Download the files.** Put them in `data/raw/<name>/`. The folder is git-ignored, so licence-restricted data is never committed.

2. **Write a mapping**, `config/datasets/<name>.yaml`. It holds DuckDB SQL expressions:

   ```yaml
   name: my-dataset
   source_url: https://...
   license: CC BY 4.0
   files: {tx: "transactions*.csv"}  # alias -> file (glob ok); CSV or Parquet
   cube: cube_my_daily
   metrics: [my_rate]
   from: tx                          # or a join: "tx LEFT JOIN acct USING (account_id)"
   date: "CAST(strptime(ts, '%Y-%m-%d %H:%M:%S') AS DATE)"
   dims:                             # labels must not contain digits (the number linter
     channel: "lower(channel)"       # would reject them in memos): bucket amounts into words
     amount_band: "CASE WHEN CAST(amt AS DOUBLE) < 50 THEN 'small' ELSE 'large' END"
   measures:                         # additive aggregates only
     txns: "count(*)"
     bad: "sum(CAST(is_bad AS INTEGER))"
   partitions: {transactions: "count(*)"}  # per-day row counts for the completeness check
   ```

   CSV columns are read as text (`all_varchar`), so cast numbers before comparing them.

3. **Define the metric** in `config/metrics.yaml`, the only place metric formulas live:

   ```yaml
   my_rate:
     cube: cube_my_daily
     numerator: bad
     denominator: txns
     dims: [channel, amount_band]
     direction: lower_is_better
     sources: [transactions]
     calendar: []
     owner: risk-team
   ```

   Then add each new dimension, with its owner and action keyword, to `config/dimensions.yaml`.

Then run:

```bash
uv run kf ingest my-dataset && uv run kf scan my-dataset
```

```bash
uv run kf analyze my-dataset --date 2024-05-14 --export
```

```bash
uv run kf demo --dataset my-dataset
```

`uv run kf datasets` lists every known dataset and shows whether its raw files are present.

## What makes a dataset a good fit

- **History.** At least 6 to 8 weeks of daily data: the baseline uses the same weekday over 4 weeks, and σ needs about 14 residual days. PaySim covers only 31 days, so it is too short for anything but its last few days.
- **Volume.** Enough events per day that the daily rate is not pure noise. Roughly 30 or more numerator events per day is a good start.
- **Dimensions.** 3 to 8 categorical dimensions with a handful of values each. Bucket continuous columns.
- **A real timestamp.** Anonymised offsets work if you pick an anchor date. Only the date labels then depend on it.

Ready mappings: `paysim.yaml` (PaySim, CC BY-SA) and `sparkov_cc.yaml` (simulated card data, CC0). IEEE-CIS has its own adapter (`kf ingest ieee-cis`) because it joins two files and needs custom bucketing.

Other public sources worth mapping:
- Kaggle's "Bank Account Fraud" suite (NeurIPS 2022): applications with a fraud label and a month column.
- Lending Club loans: default rate by grade and purpose, monthly.
- UCI Bank Marketing: conversion by channel and month.
- Credit Card Fraud (ULB): only 2 days long, so too short.

Check each licence before you publish exported runs.
