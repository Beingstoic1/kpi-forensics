import { createContext, Fragment, useContext, useState } from "react";
import type { Evidence } from "../types";
import { fmt } from "../data";

export const LedgerCtx = createContext<Map<string, Evidence>>(new Map());

/** A ledger-backed number. Hover or focus shows ev_id, label, formula and inputs. */
export function Ev({ id, ev: given }: { id?: string; ev?: Evidence }) {
  const ledger = useContext(LedgerCtx);
  const ev = given ?? (id ? ledger.get(id) : undefined);
  const [open, setOpen] = useState(false);
  if (!ev) return <span className="text-red-600">[missing ev:{id}]</span>;
  return (
    <span
      className="ev"
      tabIndex={0}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {fmt(ev)}
      {open && (
        <span
          role="tooltip"
          className="absolute left-0 top-full z-20 mt-1 block w-80 rounded-md border border-zinc-200 bg-white p-3 text-left text-xs font-normal leading-relaxed text-zinc-700 shadow-lg"
        >
          <span className="mb-1 flex items-center justify-between">
            <span className="font-mono text-indigo-700">ev:{ev.ev_id}</span>
            <span className="font-mono text-zinc-400">{ev.created_by_tool}</span>
          </span>
          <span className="block font-medium text-zinc-900">{ev.label}</span>
          <span className="mt-1 block font-mono text-[11px] text-zinc-600">{ev.formula}</span>
          <span className="mt-1 block font-mono text-[11px] text-zinc-500">
            {Object.entries(ev.inputs)
              .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
              .join("  ")}
          </span>
          <span className="mt-1 block font-mono text-[10px] text-zinc-400">
            {ev.sql_or_code_ref} · inputs {ev.inputs_hash}
          </span>
        </span>
      )}
    </span>
  );
}

const PH = /\{\{ev:(\d{4})\}\}/g;

/** Renders memo prose, replacing {{ev:NNNN}} placeholders with hoverable ledger values. */
export function Prose({ text }: { text: string }) {
  const parts: (string | { id: string })[] = [];
  let last = 0;
  for (const m of text.matchAll(PH)) {
    parts.push(text.slice(last, m.index));
    parts.push({ id: m[1] });
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return (
    <>
      {parts.map((p, i) =>
        typeof p === "string" ? <Fragment key={i}>{p}</Fragment> : <Ev key={i} id={p.id} />,
      )}
    </>
  );
}
