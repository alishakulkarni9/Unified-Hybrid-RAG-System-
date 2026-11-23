import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, GraduationCap, Loader2 } from "lucide-react";
import { api } from "./api";
import { AnswerCard } from "./components/AnswerCard";
import { InsightPanel } from "./components/InsightPanel";
import { Sidebar } from "./components/Sidebar";
import type { DocInfo, Health, Turn } from "./types";

const STAGES = ["Routing question", "Retrieving records & documents", "Grading evidence", "Generating grounded answer"];

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [health, setHealth] = useState<Health>();
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [selected, setSelected] = useState<number>();
  const [focus, setFocus] = useState<string>();
  const [offline, setOffline] = useState(false);
  const [stage, setStage] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);
  const busy = turns.some((t) => t.pending);

  const refreshDocs = useCallback(() => { api.documents().then(setDocs).catch(() => {}); }, []);
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth({ status: "down", llm: "-", llm_available: false })); refreshDocs(); }, [refreshDocs]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [turns]);
  useEffect(() => {
    if (!busy) return;
    setStage(0);
    const t = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), 900);
    return () => clearInterval(t);
  }, [busy]);

  async function ask(q: string) {
    const question = q.trim();
    if (!question || busy) return;
    const id = Date.now();
    setInput("");
    setTurns((ts) => [...ts, { id, question, pending: true }]);
    try {
      const response = await api.ask(question, offline ? "mock" : undefined);
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, response, pending: false } : t)));
      setSelected(id);
      setFocus(undefined);
    } catch (e) {
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, error: (e as Error).message, pending: false } : t)));
    }
  }

  const current = turns.find((t) => t.id === selected)?.response;

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-5 py-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-sky-500 text-white shadow"><GraduationCap size={20} /></div>
        <div>
          <h1 className="text-[15px] font-bold leading-tight text-slate-900">Halvorsen University Intelligence</h1>
          <p className="text-[11.5px] text-slate-500">Unified hybrid RAG over student records and university documents</p>
        </div>
        <div className="ml-auto flex items-center gap-2 text-[11.5px]">
          <span className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 font-medium ${health?.status === "ok" ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${health?.status === "ok" ? "bg-emerald-500" : "bg-rose-500"}`} />
            {health?.status === "ok" ? `Postgres · ${health.students} students · ${health.chunks} chunks` : "Backend unavailable"}
          </span>
          <button onClick={() => setOffline((o) => !o)} title="Toggle between the LLM and the deterministic offline pipeline"
            className={`rounded-full px-2.5 py-1 font-medium ring-1 transition ${offline || !health?.llm_available ? "bg-slate-100 text-slate-600 ring-slate-200" : "bg-indigo-50 text-indigo-700 ring-indigo-200"}`}>
            {offline || !health?.llm_available ? "Offline mode" : `LLM · ${health.llm.split(" → ")[0].replace("groq:", "")}`}
          </button>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-[290px_minmax(0,1fr)_430px]">
        <Sidebar onAsk={ask} docs={docs} refreshDocs={refreshDocs} busy={busy} />

        <main className="flex min-h-0 flex-col">
          <div className="scroll-thin flex-1 space-y-6 overflow-y-auto px-8 py-6">
            {turns.length === 0 && (
              <div className="mx-auto mt-16 max-w-xl text-center">
                <h2 className="text-2xl font-bold text-slate-800">Ask anything about the university</h2>
                <p className="mt-2 text-sm text-slate-500">
                  The assistant routes each question to the student database, the document collection, or both,
                  then grades its evidence and verifies every figure before answering.
                </p>
              </div>
            )}
            {turns.map((t) => (
              <div key={t.id} className="space-y-3">
                <div className="flex justify-end"><div className="max-w-[80%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2.5 text-[14px] text-white shadow-sm">{t.question}</div></div>
                {t.pending && (
                  <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500 shadow-sm">
                    <Loader2 size={15} className="animate-spin text-indigo-600" /> {STAGES[stage]}<span className="pulse-dot">…</span>
                  </div>
                )}
                {t.error && <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{t.error}</div>}
                {t.response && (
                  <div onClick={() => setSelected(t.id)} className="cursor-pointer">
                    <AnswerCard r={t.response} active={t.id === selected} onCite={(cid) => { setSelected(t.id); setFocus(cid + ":" + Date.now()); }} />
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>
          <form onSubmit={(e) => { e.preventDefault(); ask(input); }} className="border-t border-slate-200 bg-white px-8 py-4">
            <div className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-sm focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-100">
              <textarea value={input} onChange={(e) => setInput(e.target.value)} rows={1}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
                placeholder="e.g. Is HU2024-0057 eligible to take more than 24 credits?"
                className="max-h-32 flex-1 resize-none bg-transparent px-2 py-1.5 text-[14px] outline-none placeholder:text-slate-400" />
              <button disabled={busy || !input.trim()} className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white transition hover:bg-indigo-700 disabled:bg-slate-300">
                {busy ? <Loader2 size={16} className="animate-spin" /> : <ArrowUp size={17} />}
              </button>
            </div>
          </form>
        </main>

        <aside className="min-h-0 border-l border-slate-200 bg-slate-50/60">
          <InsightPanel r={current} focus={focus?.split(":")[0]} key={selected} />
        </aside>
      </div>
    </div>
  );
}
