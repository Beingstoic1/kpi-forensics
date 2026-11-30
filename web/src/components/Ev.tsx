import { createContext, Fragment, useContext, useRef, useState } from "react";
import type { Evidence } from "../types";
import { fmt } from "../data";

export const LedgerCtx = createContext<Map<string, Evidence>>(new Map());

/** A ledger-backed number. Hover or focus shows its ev_id, label, formula and inputs. */
export function Ev({ id, ev: given }: { id?: string; ev?: Evidence }) {
  const ledger = useContext(LedgerCtx);
  const ev = given ?? (id ? ledger.get(id) : undefined);
  const [open, setOpen] = useState(false);
  const [right, setRight] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  if (!ev) return <span className="text-crit">[missing ev:{id}]</span>;
  const show = () => {
    const r = ref.current?.getBoundingClientRect();
    setRight(!!r && r.left > window.innerWidth - 340);
    setOpen(true);
  };
  return (
    <span
      ref={ref}
      className="ev"
      tabIndex={0}
      onMouseEnter={show}
      onMouseLeave={() => setOpen(false)}
      onFocus={show}
      onBlur={() => setOpen(false)}
      aria-describedby={open ? `ev-${ev.ev_id}` : undefined}
    >
      {fmt(ev)}
      {open && (
        <span
          id={`ev-${ev.ev_id}`}
          role="tooltip"
          className={`absolute top-full z-40 mt-1.5 block w-80 rounded-lg border border-line bg-surface p-3 text-left text-xs font-normal leading-relaxed text-ink2 shadow-pop ${right ? "right-0" : "left-0"}`}
        >
          <span className="mb-1.5 flex items-center justify-between">
            <span className="rounded bg-accentsoft px-1.5 py-0.5 font-mono text-[11px] text-accentink">ev:{ev.ev_id}</span>
            <span className="font-mono text-[11px] text-ink3">{ev.created_by_tool}</span>
          </span>
          <span className="block font-medium text-ink">{ev.label}</span>
          <span className="mt-1.5 block rounded bg-surface2 px-2 py-1 font-mono text-[11px] text-ink">{ev.formula}</span>
          <span className="mt-1.5 block font-mono text-[11px] text-ink3">
            {Object.entries(ev.inputs)
              .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
              .join("  ")}
          </span>
          <span className="mt-1 block font-mono text-[10px] text-ink3">
            {ev.sql_or_code_ref} · inputs {ev.inputs_hash}
          </span>
        </span>
      )}
    </span>
  );
}

const PH = /\{\{ev:(\d{4})\}\}/g;

/** Memo prose: {{ev:NNNN}} placeholders become hoverable ledger values. */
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
      {parts.map((p, i) => (typeof p === "string" ? <Fragment key={i}>{p}</Fragment> : <Ev key={i} id={p.id} />))}
    </>
  );
}
