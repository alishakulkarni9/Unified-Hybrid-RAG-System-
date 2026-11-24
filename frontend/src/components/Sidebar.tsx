import { useRef, useState } from "react";
import { ChevronRight, Database, FileText, FileUp, Loader2, MessageSquare, MessageSquarePlus, PanelLeftClose, X } from "lucide-react";
import { api } from "../api";
import type { Conversation } from "../history";
import type { DocInfo } from "../types";

function Section({ title, hint, open, onToggle, children }: {
  title: string; hint?: string; open: boolean; onToggle: () => void; children: React.ReactNode;
}) {
  return (
    <div>
      <button onClick={onToggle} aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left transition hover:bg-slate-100">
        <ChevronRight size={14} className={`shrink-0 text-slate-400 transition-transform ${open ? "rotate-90" : ""}`} />
        <span className="flex-1">
          <span className="block text-[13px] font-medium text-slate-800">{title}</span>
          {hint && <span className="block text-[11.5px] text-slate-500">{hint}</span>}
        </span>
      </button>
      {open && <div className="mb-1 ml-6 mt-0.5">{children}</div>}
    </div>
  );
}

function when(ts: number): string {
  const d = new Date(ts), now = new Date();
  return d.toDateString() === now.toDateString()
    ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { day: "numeric", month: "short" });
}

export function Sidebar({ onNewChat, onClose, docs, refreshDocs, history, activeId, onOpen, onDelete, busy }: {
  onNewChat: () => void; onClose: () => void; docs: DocInfo[]; refreshDocs: () => void;
  history: Conversation[]; activeId: number; onOpen: (c: Conversation) => void; onDelete: (id: number) => void; busy: boolean;
}) {
  const [kbOpen, setKbOpen] = useState(false);
  const [upload, setUpload] = useState<{ state: "idle" | "busy" | "ok" | "error"; msg?: string }>({ state: "idle" });
  const fileRef = useRef<HTMLInputElement>(null);
  const files = docs.filter((d) => d.doc_type !== "entity_card");
  const cards = docs.filter((d) => d.doc_type === "entity_card");

  async function onFile(f?: File) {
    if (!f) return;
    setUpload({ state: "busy", msg: `Indexing ${f.name}…` });
    try {
      const r = await api.upload(f);
      setUpload({ state: "ok", msg: `${f.name}: ${r.chunks} passages indexed` });
      refreshDocs();
    } catch (e) {
      setUpload({ state: "error", msg: `Upload failed: ${(e as Error).message}` });
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <aside className="flex h-full w-[280px] flex-col border-r border-slate-200 bg-slate-50/70">
      <div className="flex items-center gap-2 p-3">
        <button onClick={onNewChat}
          className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white py-2 text-[13px] font-medium text-slate-700 shadow-sm transition hover:border-blue-300 hover:text-blue-700">
          <MessageSquarePlus size={15} /> New conversation
        </button>
        <button onClick={onClose} title="Collapse sidebar" aria-label="Collapse sidebar"
          className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-200 hover:text-slate-800">
          <PanelLeftClose size={17} />
        </button>
      </div>

      <div className="scroll-thin flex-1 overflow-y-auto px-2 pb-3">
        <div className="px-2 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Recent conversations</div>
        {history.length === 0 && <p className="px-2 py-1.5 text-[12.5px] text-slate-500">Your conversations will appear here.</p>}
        <ul className="space-y-0.5">
          {history.map((c) => (
            <li key={c.id} className="group relative">
              <button onClick={() => onOpen(c)} disabled={busy} title={c.title}
                className={`flex w-full items-start gap-2 rounded-md px-2 py-1.5 pr-7 text-left transition disabled:opacity-60 ${c.id === activeId ? "bg-white text-blue-700 shadow-sm" : "text-slate-600 hover:bg-white hover:text-slate-900"}`}>
                <MessageSquare size={13} className="mt-0.5 shrink-0 text-slate-400" />
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 text-[12.5px] leading-snug">{c.title}</span>
                  <span className="block text-[11px] text-slate-400">{when(c.createdAt)} · {c.turns.length} question{c.turns.length === 1 ? "" : "s"}</span>
                </span>
              </button>
              <button onClick={() => onDelete(c.id)} title="Delete from history" aria-label="Delete conversation from history"
                className="absolute right-1 top-1.5 hidden rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 group-hover:block">
                <X size={13} />
              </button>
            </li>
          ))}
        </ul>

        <div className="mx-2 my-3 border-t border-slate-200" />
        <Section title="Knowledge base" hint={`${files.length} documents · ${cards.length} database catalogues`} open={kbOpen} onToggle={() => setKbOpen((o) => !o)}>
          <ul className="space-y-1 pr-1">
            {files.map((d) => (
              <li key={d.doc_id} className="flex items-start gap-1.5 text-[12px] text-slate-600" title={`${d.chunks} passages${d.table_chunks ? `, ${d.table_chunks} from tables` : ""}`}>
                <FileText size={12} className="mt-0.5 shrink-0 text-slate-400" /><span className="line-clamp-2">{d.title}</span>
              </li>
            ))}
            {cards.map((d) => (
              <li key={d.doc_id} className="flex items-start gap-1.5 text-[12px] text-slate-600" title="Generated from database rows (schema mapping)">
                <Database size={12} className="mt-0.5 shrink-0 text-slate-400" /><span>{d.title.replace(" (from database)", "")}</span>
              </li>
            ))}
          </ul>
          <input ref={fileRef} type="file" accept="application/pdf" hidden onChange={(e) => onFile(e.target.files?.[0])} />
          <button onClick={() => fileRef.current?.click()} disabled={upload.state === "busy"}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-slate-300 bg-white py-2 text-[12.5px] font-medium text-slate-600 transition hover:border-blue-400 hover:text-blue-700 disabled:opacity-60">
            {upload.state === "busy" ? <Loader2 size={14} className="animate-spin" /> : <FileUp size={14} />} Add a PDF document
          </button>
          {upload.msg && <p className={`mt-1.5 text-[11.5px] ${upload.state === "error" ? "text-rose-600" : "text-slate-500"}`}>{upload.msg}</p>}
        </Section>
      </div>

    </aside>
  );
}
