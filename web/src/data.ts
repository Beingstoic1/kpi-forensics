import { useEffect, useState } from "react";
import type { Evidence } from "./types";

/** Mirrors kf.ledger.renderer.fmt exactly, so the page shows the same strings as the memo. */
export function fmt(e: Pick<Evidence, "value" | "unit">): string {
  const v = e.value;
  switch (e.unit) {
    case "pct":
      return `${(v * 100).toFixed(1)}%`;
    case "pp":
      return `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)} pp`;
    case "count":
      return Math.round(v).toLocaleString("en-US");
    case "z":
      return `${v >= 0 ? "+" : ""}${v.toFixed(1)}σ`;
    case "hours":
      return `${v.toFixed(0)}h`;
    default:
      return v.toFixed(2);
  }
}

export const REPO_URL = "https://github.com/Beingstoic1/kpi-forensics";

/** Static files live next to index.html; BASE_URL is "./" so this works under any sub-path. */
export const asset = (p: string) => `${import.meta.env.BASE_URL}${p.replace(/^\//, "")}`;

export function useJson<T>(path: string): { data: T | null; error: string | null } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    fetch(asset(path))
      .then((r) => {
        if (!r.ok) throw new Error(`${r.status} ${path}`);
        return r.json() as Promise<T>;
      })
      .then((d) => live && setData(d))
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [path]);
  return { data, error };
}

export const filterLabel = (f: Record<string, string>) =>
  Object.entries(f)
    .map(([k, v]) => `${k}=${v}`)
    .join(" × ");

export const pctText = (v: number | null | undefined, d = 1) =>
  v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(d)}%`;

export const CLASS_LABEL: Record<string, string> = {
  RATE_CHANGE_LOCALIZED: "Localized rate change",
  RATE_CHANGE_BROAD: "Broad rate change",
  MULTI_CAUSE: "Multiple causes",
  MIX_SHIFT: "Traffic mix shift",
  INSTRUMENTATION: "Tracking artefact",
  DATA_PIPELINE: "Data pipeline",
  CALENDAR_EXPECTED: "Expected calendar effect",
  NO_ANOMALY: "No anomaly",
  INCONCLUSIVE: "Inconclusive",
};

export const METRIC_LABEL: Record<string, string> = {
  activation_rate_48h: "Card activation within 48h",
  card_auth_rate: "Card authorisation rate",
  fraud_rate: "Fraud rate",
  paysim_fraud_rate: "Mobile-money fraud rate",
  card_fraud_rate: "Card fraud rate",
};
