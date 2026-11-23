import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AlertTriangle, ChevronDown, Clock, Database, FileText, GitBranch, ShieldCheck, ShieldOff } from "lucide-react";
import type { AskResponse } from "../types";
import { Inspector } from "./Inspector";
import { Pill, ROUTE_META, generationLabel, sourceLabel } from "./ui";

/** [S1] / [D2] / [G1] citations become small numbered references that open the inspector at that source. */
function linkCitations(md: string) {
  return md.replace(/\[([SDG]\d+)\](?!\()/g, "[$1](#cite-$1)");
}

export function AnswerCard({ r }: { r: AskResponse }) {
  const [open, setOpen] = useState(false);
  const [focus, setFocus] = useState<{ id: string; n: number }>();
  const openAt = (id: string) => { setOpen(true); setFocus({ id, n: Date.now() }); };
  const cited = r.sources.filter((s) => s.cited);
  const gen = generationLabel(r.generation_mode);

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] sm:p-6">
      <header className="mb-3 flex flex-wrap items-center gap-2">
        <span className={`rounded-full px-2.5 py-0.5 text-[12px] font-medium ${ROUTE_META[r.route].cls}`}>{ROUTE_META[r.route].label}</span>
        {r.abstained ? (
          <Pill tone="slate"><ShieldOff size={12} /> Not answered</Pill>
        ) : r.grounded ? (
          <Pill tone="green" title={`${r.verification.checked ?? 0} figure(s) checked against the evidence`}><ShieldCheck size={12} /> Verified against sources</Pill>
        ) : (
          <Pill tone="red" title={`Unsupported figures: ${r.verification.unsupported?.join(", ")}`}><AlertTriangle size={12} /> Some figures unverified</Pill>
        )}
        {r.partial && <Pill tone="amber">Partially answered</Pill>}
      </header>

      <div className="answer">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ href, children }) => {
              if (href?.startsWith("#cite-")) {
                const id = href.slice(6);
                const src = r.sources.find((s) => s.id === id);
                return (
                  <button onClick={() => openAt(id)} title={src ? sourceLabel(src) : id}
                    className="mx-0.5 inline-flex -translate-y-px items-center rounded-md bg-blue-50 px-1.5 align-middle font-mono text-[10.5px] font-semibold text-blue-700 ring-1 ring-blue-200 transition hover:bg-blue-100">
                    {id}
                  </button>
                );
              }
              return <a href={href} target="_blank" rel="noreferrer" className="text-blue-700 underline">{children}</a>;
            },
          }}
        >
          {linkCitations(r.answer)}
        </ReactMarkdown>
      </div>

      {cited.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-3">
          <span className="mr-1 text-[12px] font-medium text-slate-500">Sources</span>
          {cited.map((s) => (
            <button key={s.id} onClick={() => openAt(s.id)}
              className="inline-flex max-w-[280px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[12px] text-slate-600 transition hover:border-blue-300 hover:text-blue-700">
              {s.type === "sql" ? <Database size={12} /> : s.type === "graph" ? <GitBranch size={12} /> : <FileText size={12} />}
              <span className="font-mono text-[10.5px] text-slate-400">{s.id}</span>
              <span className="truncate">{sourceLabel(s)}</span>
            </button>
          ))}
        </div>
      )}

      <footer className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[12px] text-slate-500">
        <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="inline-flex items-center gap-1 font-medium text-blue-700 hover:text-blue-800">
          <ChevronDown size={14} className={`transition-transform ${open ? "rotate-180" : ""}`} />
          {open ? "Hide how this answer was generated" : "View how this answer was generated"}
        </button>
        <span className="ml-auto inline-flex items-center gap-1"><Clock size={12} /> {(r.total_ms / 1000).toFixed(1)} s</span>
        <span className={gen.tone === "amber" ? "text-amber-700" : ""}>{gen.text}</span>
      </footer>

      {open && <Inspector r={r} focus={focus} />}
    </article>
  );
}
