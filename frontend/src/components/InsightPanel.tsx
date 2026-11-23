import { useEffect, useRef, useState } from "react";
import { Database, FileText, GitBranch, Layers, Network, Workflow } from "lucide-react";
import type { AskResponse, DocSource, GraphSource, Source, SqlSource, TraceStep } from "../types";
import { Chip, SOURCE_TONE } from "./ui";

type Tab = "evidence" | "trace";

export function InsightPanel({ r, focus }: { r?: AskResponse; focus?: string }) {
  const [tab, setTab] = useState<Tab>("evidence");
  useEffect(() => { if (focus) setTab("evidence"); }, [focus]);
  if (!r) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-8 text-center text-sm text-slate-400">
        <Layers className="mb-3 text-slate-300" size={36} />
        Ask a question to inspect the evidence, SQL and the reasoning trace behind each answer.
      </div>
    );
  }
  return (
    <div className="flex h-full flex-col">
      <div className="flex gap-1 border-b border-slate-200 px-4 pt-3">
        {([["evidence", `Evidence (${r.sources.length})`], ["trace", "Reasoning trace"]] as [Tab, string][]).map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)}
            className={`rounded-t-lg px-3 py-2 text-sm font-medium transition ${tab === t ? "border-b-2 border-indigo-600 text-indigo-700" : "text-slate-500 hover:text-slate-800"}`}>
            {label}
          </button>
        ))}
      </div>
      <div className="scroll-thin flex-1 overflow-y-auto p-4">
        {tab === "evidence" ? <Evidence sources={r.sources} focus={focus} /> : <Trace r={r} />}
      </div>
    </div>
  );
}

function Evidence({ sources, focus }: { sources: Source[]; focus?: string }) {
  const refs = useRef<Record<string, HTMLDivElement | null>>({});
  useEffect(() => { if (focus) refs.current[focus]?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [focus]);
  if (!sources.length) return <p className="text-sm text-slate-500">No evidence was used — the assistant abstained.</p>;
  return (
    <div className="space-y-3">
      {sources.map((s) => (
        <div key={s.id} ref={(el) => { refs.current[s.id] = el; }}
          className={`rounded-xl border bg-white p-3.5 shadow-sm transition ${focus === s.id ? "border-indigo-400 ring-2 ring-indigo-100" : "border-slate-200"}`}>
          {s.type === "sql" ? <SqlCard s={s} /> : s.type === "graph" ? <GraphCard s={s} /> : <DocCard s={s} />}
        </div>
      ))}
    </div>
  );
}

function Head({ id, icon, title, sub, cited }: { id: string; icon: React.ReactNode; title: string; sub?: string; cited: boolean }) {
  return (
    <div className="mb-2 flex items-start gap-2">
      <span className={`mt-0.5 rounded px-1.5 py-px font-mono text-[10.5px] font-bold ring-1 ${SOURCE_TONE[id[0]]}`}>{id}</span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 text-[13px] font-semibold text-slate-800">{icon}<span className="truncate">{title}</span></div>
        {sub && <div className="truncate text-[11.5px] text-slate-500">{sub}</div>}
      </div>
      {cited ? <Chip tone="green">cited</Chip> : <Chip>context</Chip>}
    </div>
  );
}

function SqlCard({ s }: { s: SqlSource }) {
  return (
    <>
      <Head id={s.id} icon={<Database size={13} className="text-sky-600" />} title={s.intent.replace(/_/g, " ")}
        sub={`${s.origin === "llm" ? "LLM Text-to-SQL · validated" : "Parameterised template"} · ${s.row_count} row${s.row_count === 1 ? "" : "s"} · read-only role`} cited={s.cited} />
      <pre className="scroll-thin mb-2 max-h-40 overflow-auto rounded-lg bg-slate-900 p-2.5 font-mono text-[10.5px] leading-relaxed text-slate-100">{s.sql}</pre>
      <div className="scroll-thin max-h-56 overflow-auto rounded-lg border border-slate-200">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-slate-50"><tr>{s.columns.map((c) => <th key={c} className="whitespace-nowrap px-2 py-1 text-left font-semibold text-slate-600">{c}</th>)}</tr></thead>
          <tbody>{s.rows.map((row, i) => (
            <tr key={i} className="border-t border-slate-100">{row.map((v, j) => <td key={j} className="whitespace-nowrap px-2 py-1 text-slate-700">{fmt(v)}</td>)}</tr>
          ))}</tbody>
        </table>
      </div>
    </>
  );
}

function DocCard({ s }: { s: DocSource }) {
  const isCard = s.type === "entity_card";
  const where = isCard ? `${String(s.metadata.source_table)} · pk ${String(s.metadata.pk)}` : `page ${s.page} · ${s.section}`;
  return (
    <>
      <Head id={s.id} icon={isCard ? <Database size={13} className="text-violet-600" /> : <FileText size={13} className="text-violet-600" />}
        title={s.title} sub={`${where}${s.chunk_type === "table" ? " · table→text" : ""}`} cited={s.cited} />
      <p className="mb-2 line-clamp-6 whitespace-pre-line text-[12px] leading-relaxed text-slate-600">{s.content}</p>
      <div className="flex flex-wrap gap-1.5">
        <Chip tone="blue" title="Cosine similarity (pgvector)">dense {s.scores.dense_rank ? `#${s.scores.dense_rank} · ${s.scores.dense_sim?.toFixed(3)}` : "—"}</Chip>
        <Chip tone="amber" title="Postgres full-text rank">keyword {s.scores.kw_rank ? `#${s.scores.kw_rank}` : "—"}</Chip>
        <Chip title="Reciprocal Rank Fusion score">RRF {s.scores.rrf.toFixed(4)}</Chip>
      </div>
    </>
  );
}

function GraphCard({ s }: { s: GraphSource }) {
  return (
    <>
      <Head id={s.id} icon={<Network size={13} className="text-emerald-600" />} title="Knowledge graph" sub={`seeds: ${s.seeds.join(", ")}`} cited={s.cited} />
      <ul className="space-y-1 text-[12px] text-slate-600">{s.facts.map((f, i) => <li key={i} className="flex gap-1.5"><GitBranch size={12} className="mt-0.5 shrink-0 text-emerald-500" />{f}</li>)}</ul>
    </>
  );
}

const STEP_LABEL: Record<string, string> = {
  route: "Semantic routing", sql_templates: "SQL intent matching", schema_linking: "Schema linking",
  sql_validation: "SQL validation (sqlglot)", sql_execution: "SQL execution", sql_template_fallback: "Template fallback",
  text_to_sql: "Text-to-SQL", structured_retrieval: "Structured retrieval", hybrid_retrieval: "Hybrid retrieval (dense + keyword → RRF)",
  graph_rag: "Graph RAG expansion", evidence_grading: "Self-RAG evidence grading", generation: "Grounded generation",
  verification: "Numeric grounding check", abstain: "Abstention",
};

function Trace({ r }: { r: AskResponse }) {
  const scores = Object.entries(r.route_detail.scores).sort((a, b) => b[1] - a[1]);
  const max = Math.max(...scores.map(([, v]) => v));
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-3.5">
        <div className="mb-2 flex items-center gap-1.5 text-[13px] font-semibold"><Workflow size={14} className="text-indigo-600" /> Router decision</div>
        {scores.map(([k, v]) => (
          <div key={k} className="mb-1 flex items-center gap-2 text-[11.5px]">
            <span className="w-24 text-slate-600">{k}</span>
            <div className="h-2 flex-1 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${k === r.route ? "bg-indigo-500" : "bg-slate-300"}`} style={{ width: `${Math.max(4, (v / max) * 100)}%` }} /></div>
            <span className="w-12 text-right font-mono text-slate-500">{v.toFixed(3)}</span>
          </div>
        ))}
        <p className="mt-2 text-[11.5px] text-slate-500">{r.route_detail.reason}</p>
      </div>
      <ol className="relative space-y-2 border-l-2 border-indigo-100 pl-4">
        {r.trace.map((t, i) => <TraceItem key={i} t={t} />)}
      </ol>
    </div>
  );
}

function TraceItem({ t }: { t: TraceStep }) {
  const { step, ms, ...rest } = t;
  const details = Object.entries(rest).filter(([k, v]) => v !== null && v !== undefined && v !== "" && !["top", "entities", "scores", "signals"].includes(k));
  return (
    <li className="relative">
      <span className="absolute -left-[22px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-indigo-500" />
      <div className="flex items-center justify-between text-[12.5px] font-semibold text-slate-800">
        {STEP_LABEL[step] || step}{typeof ms === "number" && <span className="font-mono text-[10.5px] font-normal text-slate-400">{ms} ms</span>}
      </div>
      {details.length > 0 && (
        <div className="mt-0.5 space-y-0.5 text-[11px] text-slate-500">
          {details.map(([k, v]) => <div key={k}><span className="text-slate-400">{k.replace(/_/g, " ")}:</span> <span className="break-words">{short(v)}</span></div>)}
        </div>
      )}
    </li>
  );
}

const short = (v: unknown) => { const s = typeof v === "string" ? v : JSON.stringify(v); return s.length > 220 ? s.slice(0, 220) + "…" : s; };
const fmt = (v: unknown) => v === null ? "—" : typeof v === "number" && !Number.isInteger(v) ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : String(v);
