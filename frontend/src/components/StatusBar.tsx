import type { Health } from "../types";
import { Dot } from "./ui";

/** Three independent indicators, each derived from a live /api/health response (never assumed). */
export function StatusBar({ health, error, forceOffline, onToggleOffline }: {
  health?: Health; error: boolean; forceOffline: boolean; onToggleOffline: () => void;
}) {
  const db = health?.database;
  const idx = health?.index;
  const llm = health?.llm_status;
  const item = "inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[12px] text-slate-600";

  const dbView = error ? { tone: "red" as const, text: "API unreachable" }
    : !health ? { tone: "slate" as const, text: "Checking…" }
    : db?.status === "connected" ? { tone: "green" as const, text: "Database connected" }
    : { tone: "red" as const, text: "Database unavailable" };
  const idxView = !idx || idx.status === "unknown" ? null
    : idx.status === "ready" ? { tone: "green" as const, text: `${idx.documents} documents · ${idx.embedded_chunks} indexed passages` }
    : { tone: "amber" as const, text: "Search index empty" };
  const aiAvailable = llm?.mode === "llm";
  const aiView = !health ? null
    : forceOffline ? { tone: "amber" as const, text: "Offline mode (forced)" }
    : aiAvailable ? { tone: "blue" as const, text: `AI: ${llm?.model} · ${llm?.provider}` }
    : { tone: "amber" as const, text: "Offline mode · no LLM configured" };

  return (
    <div className="flex flex-wrap items-center justify-end gap-1.5">
      <span className={item} title={db?.latency_ms ? `query latency ${db.latency_ms} ms · ${db.students} student records` : db?.error}>
        <Dot tone={dbView.tone} />{dbView.text}
      </span>
      {idxView && <span className={`${item} hidden md:inline-flex`} title={idx?.embedding_model}><Dot tone={idxView.tone} />{idxView.text}</span>}
      {aiView && (
        <button onClick={onToggleOffline} disabled={!aiAvailable}
          title={aiAvailable ? "Click to switch between the AI model and the deterministic offline mode"
            : "No LLM provider is configured on the server; answers quote evidence directly"}
          className={`${item} transition enabled:hover:border-blue-300`}>
          <Dot tone={aiView.tone} />{aiView.text}
          {llm?.fallback && !forceOffline && <span className="hidden text-slate-400 lg:inline">· fallback {llm.fallback.split(":")[0]}</span>}
        </button>
      )}
    </div>
  );
}
