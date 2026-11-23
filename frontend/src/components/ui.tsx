import type { Route } from "../types";

export const ROUTE_META: Record<Route, { label: string; cls: string; dot: string; desc: string }> = {
  structured: { label: "Structured · SQL", cls: "bg-sky-50 text-sky-700 ring-sky-200", dot: "bg-sky-500", desc: "Answered from the relational database" },
  unstructured: { label: "Unstructured · Docs", cls: "bg-violet-50 text-violet-700 ring-violet-200", dot: "bg-violet-500", desc: "Answered from documents via hybrid search" },
  hybrid: { label: "Hybrid · SQL + Docs", cls: "bg-amber-50 text-amber-800 ring-amber-200", dot: "bg-amber-500", desc: "Joint query over records and documents" },
  out_of_scope: { label: "Out of scope", cls: "bg-slate-100 text-slate-600 ring-slate-200", dot: "bg-slate-400", desc: "Outside the university knowledge base" },
};

export function RouteBadge({ route }: { route: Route }) {
  const m = ROUTE_META[route];
  return (
    <span title={m.desc} className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${m.cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
      {m.label}
    </span>
  );
}

export function Chip({ children, tone = "slate", title }: { children: React.ReactNode; tone?: "slate" | "green" | "red" | "amber" | "blue"; title?: string }) {
  const tones = {
    slate: "bg-slate-100 text-slate-600",
    green: "bg-emerald-50 text-emerald-700",
    red: "bg-rose-50 text-rose-700",
    amber: "bg-amber-50 text-amber-700",
    blue: "bg-sky-50 text-sky-700",
  };
  return <span title={title} className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>;
}

export const SOURCE_TONE: Record<string, string> = {
  S: "bg-sky-100 text-sky-800 hover:bg-sky-200 ring-sky-300",
  D: "bg-violet-100 text-violet-800 hover:bg-violet-200 ring-violet-300",
  G: "bg-emerald-100 text-emerald-800 hover:bg-emerald-200 ring-emerald-300",
};
