import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AlertTriangle, CheckCircle2, Clock, Cpu, RotateCcw, ShieldAlert } from "lucide-react";
import type { AskResponse } from "../types";
import { Chip, RouteBadge, SOURCE_TONE } from "./ui";

/** Turns [S1] / [D2] / [G1] citations into clickable chips. */
function linkCitations(md: string) {
  return md.replace(/\[([SDG]\d+)\](?!\()/g, "[$1](#cite-$1)");
}

export function AnswerCard({ r, active, onCite }: { r: AskResponse; active: boolean; onCite: (id: string) => void }) {
  const v = r.verification || {};
  return (
    <div className={`rounded-2xl border bg-white p-5 shadow-sm transition ${active ? "border-indigo-300 ring-2 ring-indigo-100" : "border-slate-200"}`}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <RouteBadge route={r.route} />
        {r.abstained ? (
          <Chip tone="amber"><ShieldAlert size={12} /> Abstained</Chip>
        ) : r.grounded ? (
          <Chip tone="green" title={`${v.checked ?? 0} figures checked against evidence${v.derived?.length ? `; derived: ${v.derived.join(", ")}` : ""}`}>
            <CheckCircle2 size={12} /> Grounded{v.derived?.length ? " · calc verified" : ""}
          </Chip>
        ) : (
          <Chip tone="red" title={`Unsupported figures: ${v.unsupported?.join(", ")}`}><AlertTriangle size={12} /> Unverified figures</Chip>
        )}
        {r.retries > 0 && <Chip tone="blue"><RotateCcw size={12} /> {r.retries} self-correction{r.retries > 1 ? "s" : ""}</Chip>}
        {r.partial && <Chip tone="amber">Partial evidence</Chip>}
        <span className="ml-auto flex items-center gap-2">
          <Chip><Clock size={12} /> {(r.total_ms / 1000).toFixed(1)}s</Chip>
          <Chip title="Language model used"><Cpu size={12} /> {r.llm === "mock" ? "offline" : r.llm.split(" → ")[0].replace("groq:", "")}</Chip>
        </span>
      </div>
      <div className="prose-answer">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ href, children }) => {
              if (href?.startsWith("#cite-")) {
                const id = href.slice(6);
                return (
                  <button onClick={() => onCite(id)} className={`mx-0.5 inline-flex items-center rounded px-1.5 py-px align-baseline font-mono text-[10.5px] font-semibold ring-1 transition ${SOURCE_TONE[id[0]]}`}>
                    {id}
                  </button>
                );
              }
              return <a href={href} target="_blank" rel="noreferrer" className="text-indigo-600 underline">{children}</a>;
            },
          }}
        >
          {linkCitations(r.answer)}
        </ReactMarkdown>
      </div>
    </div>
  );
}
