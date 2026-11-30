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

export function useJson<T>(path: string): { data: T | null; error: string | null } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    fetch(path)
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
