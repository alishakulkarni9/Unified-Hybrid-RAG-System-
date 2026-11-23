import { Fragment, useEffect, useRef, useState } from "react";
import { CheckCircle2, CircleAlert, Database, FileText, GitBranch, MinusCircle, XCircle } from "lucide-react";
import type { AskResponse, DocSource, SqlSource, TraceStep } from "../types";
import { Pill, ROUTE_META, generationLabel, intentLabel } from "./ui";

type Tab = "overview" | "records" | "documents" | "graph" | "trace";

/** Evaluator view of ONE answer. Everything shown is taken from that answer's own API response and trace. */
export function Inspector({ r, focus }: { r: AskResponse; focus?: { id: string; n: number } }) {
  const sql = r.sources.filter((s): s is SqlSource => s.type === "sql");
  const docs = r.sources.filter((s): s is DocSource => s.type === "document" || s.type === "entity_card");
  const hasGraph = !!r.graph?.facts?.length;
  const tabs: [Tab, string][] = [
    ["overview", "Overview"],
    ["records", `Database (${sql.length})`],
    ["documents", `Documents (${docs.length})`],
    ...(hasGraph ? [["graph", "Graph"] as [Tab, string]] : []),
    ["trace", `Trace (${r.trace.length})`],
  ];
  const [tab, setTab] = useState<Tab>("overview");
  useEffect(() => {
    if (focus) setTab(focus.id.startsWith("S") ? "records" : focus.id.startsWith("G") ? "graph" : "documents");
  }, [focus]);

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-50/50">
      <div className="scroll-thin flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-2">
        {tabs.map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)}
            className={`whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition ${tab === t ? "border-blue-600 text-blue-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
            {label}
          </button>
        ))}
      </div>
      <div className="scroll-thin max-h-[560px] overflow-y-auto p-4">
        {tab === "overview" && <Overview r={r} />}
        {tab === "records" && <Records sql={sql} trace={r.trace} focus={focus?.id} />}
        {tab === "documents" && <Documents docs={docs} trace={r.trace} focus={focus?.id} />}
        {tab === "graph" && r.graph && <Graph g={r.graph} />}
        {tab === "trace" && <Trace trace={r.trace} />}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ overview
function Check({ ok, title, detail }: { ok: boolean | null; title: string; detail?: React.ReactNode }) {
  const icon = ok === null ? <MinusCircle size={16} className="text-slate-400" />
    : ok ? <CheckCircle2 size={16} className="text-emerald-600" /> : <XCircle size={16} className="text-rose-600" />;
  return (
    <li className="flex gap-2.5 py-2">
      <span className="mt-0.5 shrink-0">{icon}</span>
      <div className="min-w-0 text-[13px]"><div className="font-medium text-slate-800">{title}</div>
        {detail && <div className="mt-0.5 text-[12.5px] text-slate-500">{detail}</div>}</div>
    </li>
  );
}

function Overview({ r }: { r: AskResponse }) {
  const step = (name: string) => r.trace.filter((t) => t.step === name);
  const res = step("entity_resolution")[0];
  const validations = step("sql_validation");
  const grades = step("evidence_grading");
  const lastGrade = grades[grades.length - 1];
  const retrievals = step("hybrid_retrieval");
  const v = r.verification;
  const scores = Object.entries(r.route_detail.scores).sort((a, b) => b[1] - a[1]);
  const max = Math.max(0.001, ...scores.map(([, s]) => s));
  const ents = Object.entries(r.entities ?? {}).filter(([, v]) => v.length);
  const gen = generationLabel(r.generation_mode);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h4 className="mb-1 text-[13px] font-semibold text-slate-800">Query classification</h4>
        <p className="mb-3 text-[12.5px] text-slate-500">{ROUTE_META[r.route].tech} — {r.route_detail.reason}</p>
        {scores.map(([k, s]) => (
          <div key={k} className="mb-1.5 flex items-center gap-2 text-[12px]">
            <span className="w-28 text-slate-600">{ROUTE_META[k as keyof typeof ROUTE_META]?.label ?? k}</span>
            <div className="h-1.5 flex-1 rounded-full bg-slate-100">
              <div className={`h-1.5 rounded-full ${k === r.route ? "bg-blue-600" : "bg-slate-300"}`} style={{ width: `${Math.max(3, (s / max) * 100)}%` }} />
            </div>
            <span className="w-11 text-right font-mono text-[11px] text-slate-500">{s.toFixed(3)}</span>
          </div>
        ))}
        {ents.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {ents.map(([k, vals]) => vals.map((x) => <Pill key={k + x} tone="blue">{k.replace(/_/g, " ").replace(/s$/, "")}: {x}</Pill>))}
          </div>
        )}
      </section>
      <section className="rounded-lg border border-slate-200 bg-white px-4 py-2">
        <h4 className="pt-2 text-[13px] font-semibold text-slate-800">Checks performed</h4>
        <ul className="divide-y divide-slate-100">
          {res && <Check ok={!(res.missing as string[]).length} title="Student ID resolution"
            detail={`found: ${(res.found as string[]).join(", ") || "—"}${(res.missing as string[]).length ? ` · not found: ${(res.missing as string[]).join(", ")}` : ""}`} />}
          {r.sources.some((s) => s.type === "sql") && (
            <Check ok={validations.length ? validations[validations.length - 1].ok as boolean : true} title="SQL safety"
              detail={validations.length ? `LLM-generated SQL validated (${validations.length} attempt${validations.length > 1 ? "s" : ""}); executed read-only`
                : "Parameterised query template; executed under the read-only role"} />)}
          {retrievals.length > 0 && <Check ok={true} title="Document retrieval"
            detail={retrievals.map((t) => `${t.strategy}: ${t.candidates} candidates, best similarity ${(t.max_dense_sim as number)?.toFixed(3)}`).join(" → ")} />}
          {lastGrade && <Check ok={lastGrade.decision !== "abstain"} title="Evidence grading"
            detail={`${lastGrade.method ?? "rule"} · ${lastGrade.relevant ?? 0} of ${lastGrade.candidates ?? 0} passages relevant · decision: ${lastGrade.decision}${r.retries ? ` · ${r.retries} retr${r.retries > 1 ? "ies" : "y"}` : ""}`} />}
          {!r.abstained && <Check ok={v.grounded ?? true} title="Figures verified against evidence"
            detail={`${v.checked ?? 0} figure(s) checked${v.derived?.length ? ` · calculated: ${v.derived.join(", ")}` : ""}${v.unsupported?.length ? ` · unsupported: ${v.unsupported.join(", ")}` : ""}`} />}
          {!r.abstained && <Check ok={!(v.unknown_citations?.length)} title="Citations valid"
            detail={v.citations?.length ? `cites ${v.citations.join(", ")}` : "no citations in answer"} />}
          <Check ok={null} title="Answer generation" detail={`${gen.text} · ${r.llm === "mock" ? "no LLM" : r.llm} · ${(r.total_ms / 1000).toFixed(1)} s`} />
        </ul>
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ records
function Records({ sql, trace, focus }: { sql: SqlSource[]; trace: TraceStep[]; focus?: string }) {
  const refs = useScrollTo(focus);
  if (!sql.length) return <Empty text="No database records were used for this answer." />;
  const guard = trace.filter((t) => t.step === "record_guard");
  return (
    <div className="space-y-4">
      {guard.length > 0 && <Pill tone="amber"><CircleAlert size={12} /> record guard removed rows of other students</Pill>}
      {sql.map((s) => (
        <div key={s.id} ref={(el) => { refs.current[s.id] = el; }}
          className={`rounded-lg border bg-white p-4 ${focus === s.id ? "border-blue-400 ring-2 ring-blue-100" : "border-slate-200"}`}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="font-mono text-[11px] font-semibold text-blue-700">{s.id}</span>
            <Database size={14} className="text-slate-400" />
            <span className="text-[13px] font-semibold text-slate-800">{intentLabel(s.intent)}</span>
            <Pill tone={s.origin === "llm" ? "blue" : "slate"}>{s.origin === "llm" ? "LLM Text-to-SQL · validated" : "parameterised template"}</Pill>
            <Pill>{s.row_count} row{s.row_count === 1 ? "" : "s"}</Pill>
            {s.cited && <Pill tone="green">cited</Pill>}
          </div>
          <pre className="scroll-thin mb-3 max-h-44 overflow-auto rounded-md bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-100">{s.sql}</pre>
          <div className="scroll-thin max-h-60 overflow-auto rounded-md border border-slate-200">
            <table className="w-full text-[12px]">
              <thead className="sticky top-0 bg-slate-50"><tr>{s.columns.map((c) => <th key={c} className="whitespace-nowrap px-2.5 py-1.5 text-left font-semibold text-slate-600">{c}</th>)}</tr></thead>
              <tbody>{s.rows.map((row, i) => (
                <tr key={i} className="border-t border-slate-100">{row.map((v, j) => <td key={j} className="whitespace-nowrap px-2.5 py-1.5 text-slate-700">{fmt(v)}</td>)}</tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ documents
function Documents({ docs, trace, focus }: { docs: DocSource[]; trace: TraceStep[]; focus?: string }) {
  const refs = useScrollTo(focus);
  const attempts = trace.filter((t) => t.step === "hybrid_retrieval");
  return (
    <div className="space-y-4">
      {docs.length === 0 && <Empty text="No document passages were used for this answer." />}
      {docs.map((s) => {
        const card = s.type === "entity_card";
        return (
          <div key={s.id} ref={(el) => { refs.current[s.id] = el; }}
            className={`rounded-lg border bg-white p-4 ${focus === s.id ? "border-blue-400 ring-2 ring-blue-100" : "border-slate-200"}`}>
            <div className="mb-1 flex flex-wrap items-center gap-2">
              <span className="font-mono text-[11px] font-semibold text-indigo-700">{s.id}</span>
              {card ? <Database size={14} className="text-slate-400" /> : <FileText size={14} className="text-slate-400" />}
              <span className="text-[13px] font-semibold text-slate-800">{s.title}</span>
              {s.cited ? <Pill tone="green">cited</Pill> : <Pill>context only</Pill>}
            </div>
            <div className="mb-2 text-[12px] text-slate-500">
              {card ? `Entity card from ${String(s.metadata.source_table)} (key ${String(s.metadata.pk)})` : `Page ${s.page} · ${s.section}`}
              {s.chunk_type === "table" && " · table converted to text"}
            </div>
            <p className="mb-3 whitespace-pre-line text-[12.5px] leading-relaxed text-slate-600">{s.content}</p>
            <div className="flex flex-wrap gap-1.5">
              <Pill tone="blue" title="pgvector cosine similarity">Dense {s.scores.dense_rank ? `rank ${s.scores.dense_rank} · sim ${s.scores.dense_sim?.toFixed(3)}` : "not retrieved"}</Pill>
              <Pill tone="amber" title="Postgres full-text search rank">Keyword {s.scores.kw_rank ? `rank ${s.scores.kw_rank}` : "not retrieved"}</Pill>
              <Pill title="Reciprocal Rank Fusion score (k=60)">RRF {s.scores.rrf.toFixed(4)}</Pill>
            </div>
          </div>
        );
      })}
      {attempts.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h4 className="mb-2 text-[13px] font-semibold text-slate-800">Top retrieval candidates (before grading)</h4>
          {attempts.map((a, i) => (
            <div key={i} className="mb-3 last:mb-0">
              <div className="mb-1 text-[12px] text-slate-500">Attempt {i + 1}: <b>{String(a.strategy)}</b>
                {a.rewritten_query ? ` · rewritten query “${String(a.rewritten_query)}”` : ""}{a.hyde_passage ? " · HyDE passage used" : ""}
                {Object.keys((a.filters as object) ?? {}).length ? ` · filters ${JSON.stringify(a.filters)}` : ""}</div>
              <table className="w-full text-[11.5px]">
                <thead><tr className="text-left text-slate-500"><th className="py-1 font-medium">Chunk</th><th className="font-medium">Dense</th><th className="font-medium">Keyword</th><th className="font-medium">Similarity</th><th className="font-medium">RRF</th></tr></thead>
                <tbody>{(a.top as { chunk: string; dense: number | null; kw: number | null; sim: number | null; rrf: number }[]).map((c) => (
                  <tr key={c.chunk} className="border-t border-slate-100 text-slate-600">
                    <td className="py-1 font-mono">{c.chunk}</td><td>{c.dense ?? "—"}</td><td>{c.kw ?? "—"}</td><td>{c.sim?.toFixed(3) ?? "—"}</td><td>{c.rrf.toFixed(4)}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ graph & trace
function Graph({ g }: { g: NonNullable<AskResponse["graph"]> }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[13px]">
        <span className="font-semibold text-slate-800">Knowledge graph expansion</span>
        <Pill tone={g.used_as_evidence ? "green" : "slate"}>{g.used_as_evidence ? "used as evidence" : "not relevant · not used"}</Pill>
        <Pill>{g.nodes} nodes · {g.edges} edges</Pill>
      </div>
      <p className="mb-2 text-[12px] text-slate-500">Seeds: {g.seeds.join(", ") || "—"}</p>
      <ul className="space-y-1.5 text-[12.5px] text-slate-700">
        {g.facts.map((f, i) => <li key={i} className="flex gap-2"><GitBranch size={13} className="mt-0.5 shrink-0 text-slate-400" />{f}</li>)}
      </ul>
    </div>
  );
}

const STEP_LABEL: Record<string, string> = {
  route: "Query classification", entity_resolution: "Student ID resolution", sql_templates: "SQL intent matching",
  sql_templates_empty: "Template returned no rows", schema_linking: "Schema linking", sql_validation: "SQL validation",
  sql_execution: "SQL execution", sql_template_fallback: "Template fallback", text_to_sql: "Text-to-SQL",
  record_guard: "Record guard", structured_retrieval: "Database retrieval", hybrid_retrieval: "Document retrieval (dense + keyword → RRF)",
  graph_rag: "Knowledge-graph expansion", evidence_grading: "Evidence grading", generation: "Answer generation",
  verification: "Grounding verification", abstain: "Abstention",
};

function Trace({ trace }: { trace: TraceStep[] }) {
  return (
    <ol className="relative ml-1 space-y-3 border-l border-slate-200 pl-5">
      {trace.map((t, i) => {
        const { step, ms, ...rest } = t;
        const details = Object.entries(rest).filter(([k, v]) => v !== null && v !== undefined && v !== "" && !["top", "scores", "signals"].includes(k));
        return (
          <li key={i} className="relative">
            <span className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-blue-600 ring-4 ring-white" />
            <div className="flex items-center justify-between gap-2 text-[13px] font-medium text-slate-800">
              {STEP_LABEL[step] ?? step}{typeof ms === "number" && <span className="font-mono text-[11px] font-normal text-slate-400">{ms} ms</span>}
            </div>
            {details.length > 0 && (
              <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[12px]">
                {details.map(([k, v]) => (
                  <Fragment key={k}><dt className="text-slate-400">{k.replace(/_/g, " ")}</dt><dd className="break-words text-slate-600">{short(v)}</dd></Fragment>
                ))}
              </dl>
            )}
          </li>
        );
      })}
    </ol>
  );
}

// ------------------------------------------------------------------ helpers
function useScrollTo(focus?: string) {
  const refs = useRef<Record<string, HTMLDivElement | null>>({});
  useEffect(() => { if (focus) refs.current[focus]?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [focus]);
  return refs;
}
const Empty = ({ text }: { text: string }) => <p className="py-6 text-center text-[13px] text-slate-500">{text}</p>;
const short = (v: unknown) => { const s = typeof v === "string" ? v : JSON.stringify(v); return s.length > 240 ? s.slice(0, 240) + "…" : s; };
const fmt = (v: unknown) => v === null ? "—" : typeof v === "number" && !Number.isInteger(v)
  ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : String(v);
