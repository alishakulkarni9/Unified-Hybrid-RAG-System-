import { useEffect, useRef, useState } from "react";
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
    ["trace", "Steps"],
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
  const attempts = step("sql_attempt");
  const okOutcomes = ["ok", "confirmed", "empty_result", "missing_record_keys"];
  const sql = r.sources.filter((s): s is SqlSource => s.type === "sql");
  const sqlSrc = sql[0];
  const aiSql = sql.some((s) => s.origin === "llm");
  const grades = step("evidence_grading");
  const lastGrade = grades[grades.length - 1];
  const retrievals = step("hybrid_retrieval");
  const v = r.verification;
  const scores = Object.entries(r.route_detail.scores).sort((a, b) => b[1] - a[1]);
  const max = Math.max(0.001, ...scores.map(([, s]) => s));
  const ents = Object.entries(r.entities ?? {}).filter(([, v]) => v.length);
  const gen = generationLabel(r.generation_mode);
  const sg = r.route_detail.signals ?? {};
  const detected = [
    sg.student_named && "mentions a student by name",
    sg.entity_id && !sg.student_named && "mentions a student or course ID",
    sg.self_described && "describes your own situation (year, grades, income…)",
    sg.needs_identity && "asks for your personal records",
    sg.policy_terms && "asks about rules, eligibility or a policy",
    sg.record_terms && "asks about records (fees, grades, enrolment…)",
    sg.aggregation && "asks for a count, average or ranking",
    sg.unsafe_request && "unsafe request: blocked",
  ].filter(Boolean) as string[];

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h4 className="mb-1 text-[13px] font-semibold text-slate-800">Query classification</h4>
        <p className="mb-3 text-[12.5px] text-slate-500">Answered from: <b className="font-medium text-slate-700">{ROUTE_META[r.route].label}</b>. How closely the question matched each source:</p>
        {scores.map(([k, s]) => (
          <div key={k} className="mb-1.5 flex items-center gap-2 text-[12px]">
            <span className="w-28 text-slate-600">{ROUTE_META[k as keyof typeof ROUTE_META]?.label ?? k}</span>
            <div className="h-1.5 flex-1 rounded-full bg-slate-100">
              <div className={`h-1.5 rounded-full ${k === r.route ? "bg-blue-600" : "bg-slate-300"}`} style={{ width: `${Math.max(3, (s / max) * 100)}%` }} />
            </div>
          </div>
        ))}
        {detected.length > 0 && (
          <div className="mt-3">
            <div className="mb-1 text-[12px] text-slate-500">What the assistant noticed in your question:</div>
            <div className="flex flex-wrap gap-1.5">{detected.map((d) => <Pill key={d} tone="slate">{d}</Pill>)}</div>
          </div>
        )}
        {r.route_detail.nearest?.[r.route] && (
          <p className="mt-3 text-[12px] text-slate-500">Closest known question type: <i className="text-slate-700">“{r.route_detail.nearest[r.route]}”</i></p>
        )}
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
          {sqlSrc && (
            <Check ok={!aiSql || okOutcomes.includes(String(attempts[attempts.length - 1]?.outcome))} title="Database lookup"
              detail={[sql.some((s) => s.origin === "record") && "complete student record retrieved",
                aiSql && `query written by the AI from your question, safety-checked and run read-only${attempts.length > 1 ? ` (self-corrected, ${attempts.length} attempts)` : ""}`,
                sql.some((s) => s.origin === "template_fallback") && "standard query used (AI temporarily unavailable)",
                sql.some((s) => s.origin === "template") && "standard read-only query (offline mode)"].filter(Boolean).join(" · ")} />)}
          {retrievals.length > 0 && <Check ok={true} title="Document search"
            detail={`searched the university documents by meaning and keywords${retrievals.length > 1 ? ` (${retrievals.length} attempts)` : ""}`} />}
          {lastGrade && <Check ok={lastGrade.decision !== "abstain"} title="Evidence check"
            detail={`${lastGrade.relevant ?? 0} of ${lastGrade.candidates ?? 0} passages judged relevant${lastGrade.decision === "abstain" ? " · not enough evidence to answer" : ""}`} />}
          {!r.abstained && <Check ok={v.grounded ?? true} title="Figures verified against evidence"
            detail={`${v.checked ?? 0} figure(s) checked${v.derived?.length ? ` · calculated: ${v.derived.join(", ")}` : ""}${v.unsupported?.length ? ` · unsupported: ${v.unsupported.join(", ")}` : ""}`} />}
          {!r.abstained && <Check ok={!(v.unknown_citations?.length)} title="Citations valid"
            detail={v.citations?.length ? `cites ${v.citations.join(", ")}` : "no citations in answer"} />}
          <Check ok={null} title="Answer" detail={`${gen.text} · ${(r.total_ms / 1000).toFixed(1)} s`} />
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
            <Pill tone={s.origin === "llm" ? "blue" : s.origin === "template_fallback" ? "amber" : "slate"}>
              {s.origin === "llm" ? "written by the AI · safety-checked" : s.origin === "record" ? "complete student record"
                : s.origin === "template_fallback" ? "standard query (AI unavailable)" : "standard query"}</Pill>
            <Pill>{s.row_count} row{s.row_count === 1 ? "" : "s"}</Pill>
            {s.cited && <Pill tone="green">cited</Pill>}
          </div>
          {s.origin === "llm" && <SqlProvenance s={s} />}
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

const OUTCOME: Record<string, { label: string; tone: "green" | "amber" | "red" | "slate" }> = {
  ok: { label: "executed", tone: "green" }, confirmed: { label: "model confirmed result", tone: "green" },
  validation_error: { label: "rejected by validator", tone: "red" }, db_error: { label: "database error", tone: "red" },
  cost_rejected: { label: "plan too expensive", tone: "red" }, empty_result: { label: "0 rows: re-checked", tone: "amber" },
  missing_record_keys: { label: "missing record keys: repaired", tone: "amber" }, cannot_answer: { label: "schema cannot answer", tone: "slate" },
  llm_error: { label: "AI service error", tone: "red" },
};

function SqlProvenance({ s }: { s: SqlSource }) {
  const links = s.linked?.links ?? [];
  return (
    <div className="mb-3 space-y-2 text-[12px]">
      {(links.length > 0 || (s.linked?.ambiguous.length ?? 0) > 0) && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-slate-500">Resolved values:</span>
          {links.map((l) => <Pill key={l.table + l.value} tone="blue">{l.mention} → {l.table}.{l.column} = {l.value}</Pill>)}
          {s.linked?.ambiguous.map((a) => <Pill key={a} tone="amber">{a}</Pill>)}
        </div>
      )}
      {(s.tables?.length ?? 0) > 0 && <div className="text-slate-600"><span className="text-slate-500">Tables: </span>{s.tables!.join(", ")}</div>}
      {(s.assumptions?.length ?? 0) > 0 && (
        <div><span className="text-slate-500">Assumptions stated by the model:</span>
          <ul className="ml-4 list-disc text-slate-600">{s.assumptions!.map((a, i) => <li key={i}>{a}</li>)}</ul></div>
      )}
      {(s.attempts?.length ?? 0) > 0 && (
        <div><span className="text-slate-500">Generation attempts (validate → cost check → execute → self-correct):</span>
          <ol className="mt-1 space-y-1">{s.attempts!.map((a) => {
            const o = OUTCOME[a.outcome] ?? { label: a.outcome, tone: "slate" as const };
            return (
              <li key={a.attempt} className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-[11px] text-slate-400">#{a.attempt}</span>
                <Pill tone={o.tone}>{o.label}</Pill>
                {a.rows != null && <span className="text-slate-500">{a.rows} rows</span>}
                {a.ms != null && <span className="font-mono text-[11px] text-slate-400">{Math.round(a.ms)} ms</span>}
                {a.error && <span className="break-all text-slate-500">{a.error}</span>}
              </li>
            );
          })}</ol></div>
      )}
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
              {s.scores.dense_rank != null && <Pill tone="blue">matched by meaning (#{s.scores.dense_rank})</Pill>}
              {s.scores.kw_rank != null && <Pill tone="amber">matched by keywords (#{s.scores.kw_rank})</Pill>}
            </div>
          </div>
        );
      })}
      {attempts.length > 1 && <p className="text-[12px] text-slate-500">The first search was not conclusive, so the search was repeated with a broader query ({attempts.length} searches in total).</p>}
    </div>
  );
}

// ------------------------------------------------------------------ graph & trace
function Graph({ g }: { g: NonNullable<AskResponse["graph"]> }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[13px]">
        <span className="font-semibold text-slate-800">Related people, courses and documents</span>
        <Pill tone={g.used_as_evidence ? "green" : "slate"}>{g.used_as_evidence ? "used in the answer" : "not relevant · not used"}</Pill>
      </div>
      <p className="mb-2 text-[12px] text-slate-500">Starting from: {g.seeds.join(", ") || "—"}</p>
      <ul className="space-y-1.5 text-[12.5px] text-slate-700">
        {g.facts.map((f, i) => <li key={i} className="flex gap-2"><GitBranch size={13} className="mt-0.5 shrink-0 text-slate-400" />{f}</li>)}
      </ul>
    </div>
  );
}

// Plain-language step names; internal details (scores, model names, raw parameters) are not shown to end users.
const STEP_LABEL: Record<string, string> = {
  route: "Understood the question", entity_resolution: "Checked the student ID exists", sql_templates: "Looked up the records",
  schema_linking: "Found the relevant database tables", sql_attempt: "AI wrote a database query, checked it for safety and ran it",
  student_record: "Retrieved the complete student record", text_to_sql: "Database query step", sql_template_fallback: "Used a standard query",
  record_guard: "Removed records of other students", structured_retrieval: "Collected the database results",
  hybrid_retrieval: "Searched the university documents", graph_rag: "Looked up related people, courses and documents",
  evidence_grading: "Checked the evidence is relevant", generation: "Wrote the answer", verification: "Verified figures and citations",
  abstain: "Declined to answer (not enough evidence)",
};
const OUTCOME_TEXT: Record<string, string> = {
  validation_error: "query rejected by the safety check, AI corrected it", db_error: "database reported an error, AI corrected it",
  cost_rejected: "query too expensive, AI corrected it", empty_result: "no rows found, AI re-checked the filters",
  missing_record_keys: "AI added record identifiers", confirmed: "AI confirmed the result", cannot_answer: "the database does not hold this information",
  llm_error: "AI service unavailable",
};

function Trace({ trace }: { trace: TraceStep[] }) {
  return (
    <ol className="relative ml-1 space-y-3 border-l border-slate-200 pl-5">
      {trace.map((t, i) => {
        const note = t.step === "sql_attempt" ? OUTCOME_TEXT[String(t.outcome)] : undefined;
        return (
          <li key={i} className="relative">
            <span className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-blue-600 ring-4 ring-white" />
            <div className="flex items-center justify-between gap-2 text-[13px] font-medium text-slate-800">
              {STEP_LABEL[t.step] ?? t.step.replace(/_/g, " ")}
              {typeof t.ms === "number" && <span className="font-mono text-[11px] font-normal text-slate-400">{t.ms} ms</span>}
            </div>
            {note && <div className="mt-0.5 text-[12px] text-slate-500">{note}</div>}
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
const fmt = (v: unknown) => v === null ? "—" : typeof v === "number" && !Number.isInteger(v)
  ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : String(v);
