import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, GraduationCap, Loader2, Moon, PanelLeftOpen, RotateCcw, Sun } from "lucide-react";
import { applyTheme, initialTheme, type Theme } from "./theme";
import { type Conversation, deleteConversation, loadHistory, upsertConversation } from "./history";
import { api } from "./api";
import { AnswerCard } from "./components/AnswerCard";
import { Sidebar } from "./components/Sidebar";
import { StatusBar } from "./components/StatusBar";
import { EXAMPLE_GROUPS } from "./examples";
import type { DocInfo, Health, Turn } from "./types";

const PROGRESS = ["Understanding your question", "Looking up records and documents", "Checking the evidence", "Writing the answer"];
const WELCOME_GROUPS = EXAMPLE_GROUPS.filter((g) => ["records", "policies", "hybrid"].includes(g.id));

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [health, setHealth] = useState<Health>();
  const [healthError, setHealthError] = useState(false);
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [forceOffline, setForceOffline] = useState(false);
  const [sidebar, setSidebar] = useState(() => window.innerWidth >= 1024);
  const [progress, setProgress] = useState(0);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  useEffect(() => applyTheme(theme), [theme]);
  const [history, setHistory] = useState<Conversation[]>(loadHistory);
  const [convId, setConvId] = useState(() => Date.now());          // id of the live conversation
  const [viewing, setViewing] = useState<Conversation | null>(null); // a past conversation (read-only)
  // save the live conversation whenever a turn finishes
  useEffect(() => {
    if (turns.length && !turns.some((t) => t.pending)) setHistory((h) => upsertConversation(h, convId, turns));
  }, [turns, convId]);
  function newConversation() { setTurns([]); setViewing(null); setConvId(Date.now()); }
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const busy = turns.some((t) => t.pending);

  const refreshHealth = useCallback(() => {
    api.health().then((h) => { setHealth(h); setHealthError(false); }).catch(() => setHealthError(true));
  }, []);
  const refreshDocs = useCallback(() => { api.documents().then(setDocs).catch(() => setDocs([])); }, []);
  useEffect(() => {
    refreshHealth(); refreshDocs();
    const t = setInterval(refreshHealth, 30000);
    return () => clearInterval(t);
  }, [refreshHealth, refreshDocs]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns]);
  useEffect(() => {
    if (!busy) return;
    setProgress(0);
    const t = setInterval(() => setProgress((p) => Math.min(p + 1, PROGRESS.length - 1)), 1100);
    return () => clearInterval(t);
  }, [busy]);
  useEffect(() => {  // auto-grow the input
    const el = inputRef.current;
    if (el) { el.style.height = "auto"; el.style.height = `${Math.min(el.scrollHeight, 160)}px`; }
  }, [input]);

  async function ask(q: string) {
    const question = q.trim();
    if (!question || busy) return;
    if (viewing) { newConversation(); }   // asking from a past conversation starts a new one
    const id = Date.now();
    setInput("");
    if (window.innerWidth < 1024) setSidebar(false);
    setTurns((ts) => [...ts, { id, question, pending: true }]);
    try {
      const response = await api.ask(question, forceOffline ? "mock" : undefined);
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, response, pending: false } : t)));
    } catch (e) {
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, error: (e as Error).message, pending: false } : t)));
    }
  }

  const shown = viewing ? viewing.turns : turns;
  const empty = shown.length === 0;

  return (
    <div className="flex h-full">
      {sidebar && (
        <>
          <div className="fixed inset-0 z-30 bg-slate-900/20 lg:hidden" onClick={() => setSidebar(false)} />
          <div className="fixed inset-y-0 left-0 z-40 lg:static">
            <Sidebar onNewChat={newConversation} onClose={() => setSidebar(false)} docs={docs} refreshDocs={refreshDocs}
              history={history} activeId={viewing?.id ?? convId} busy={busy}
              onOpen={(c) => { if (c.id === convId) setViewing(null); else setViewing(c); if (window.innerWidth < 1024) setSidebar(false); }}
              onDelete={(id) => { setHistory((h) => deleteConversation(h, id)); if (viewing?.id === id) setViewing(null); }} />
          </div>
        </>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          {!sidebar && (
            <button onClick={() => setSidebar(true)} title="Open sidebar" aria-label="Open sidebar"
              className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800">
              <PanelLeftOpen size={18} />
            </button>
          )}
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white"><GraduationCap size={19} /></div>
          <div className="min-w-0">
            <h1 className="truncate text-[15px] font-semibold text-slate-900">University Intelligence Assistant</h1>
            <p className="hidden truncate text-[12px] text-slate-500 sm:block">Your assistant for university records, academic policies and institutional information.</p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <StatusBar health={health} error={healthError} forceOffline={forceOffline} onToggleOffline={() => setForceOffline((o) => !o)} />
            <button onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} aria-label="Toggle colour theme"
              className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800">
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </button>
          </div>
        </header>

        <main className="scroll-thin flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
            {empty ? (
              <Welcome onAsk={ask} />
            ) : (
              <div className="space-y-8">
                {viewing && (
                  <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-[13px] text-slate-600">
                    <span className="flex-1">Past conversation from {new Date(viewing.createdAt).toLocaleString()} (read-only).</span>
                    <button onClick={newConversation}
                      className="rounded-lg bg-blue-600 px-3 py-1.5 text-[13px] font-medium text-white transition hover:bg-blue-700">Start a new conversation</button>
                  </div>
                )}
                {shown.map((t) => (
                  <section key={t.id} className="space-y-3">
                    <div className="flex justify-end">
                      <p className="max-w-[85%] rounded-2xl rounded-br-md bg-blue-600 px-4 py-2.5 text-[14.5px] leading-relaxed text-white">{t.question}</p>
                    </div>
                    {t.pending && (
                      <div className="flex items-center gap-2.5 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-[14px] text-slate-500">
                        <Loader2 size={16} className="animate-spin text-blue-600" /> {PROGRESS[progress]}…
                      </div>
                    )}
                    {t.error && viewing && (
                      <div className="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-[14px] text-rose-700">The request failed: {t.error}</div>
                    )}
                    {t.error && !viewing && (
                      <div className="flex items-center gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-[14px] text-rose-700">
                        <span className="flex-1">The request failed: {t.error}</span>
                        <button onClick={() => { setTurns((ts) => ts.filter((x) => x.id !== t.id)); ask(t.question); }}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-white px-2.5 py-1 text-[13px] font-medium hover:bg-rose-100">
                          <RotateCcw size={13} /> Retry
                        </button>
                      </div>
                    )}
                    {t.response && <AnswerCard r={t.response} />}
                  </section>
                ))}
                <div ref={endRef} />
              </div>
            )}
          </div>
        </main>

        <div className={`border-t border-slate-200 bg-white px-4 py-4 sm:px-6 ${viewing ? "hidden" : ""}`}>
          <form onSubmit={(e) => { e.preventDefault(); ask(input); }} className="mx-auto max-w-3xl">
            <div className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition focus-within:border-blue-500 focus-within:ring-4 focus-within:ring-blue-50">
              <textarea ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)} rows={1}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
                placeholder="Ask about student records, fees, courses or university policies…"
                aria-label="Your question"
                className="max-h-40 flex-1 resize-none bg-transparent px-2 py-2 text-[15px] outline-none placeholder:text-slate-400" />
              <button disabled={busy || !input.trim()} aria-label="Send"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white transition hover:bg-blue-700 disabled:bg-slate-200 disabled:text-slate-400">
                {busy ? <Loader2 size={17} className="animate-spin" /> : <ArrowUp size={18} />}
              </button>
            </div>
            <p className="mt-2 text-center text-[11.5px] text-slate-400">Answers are generated only from university records and documents, with sources.</p>
          </form>
        </div>
      </div>
    </div>
  );
}

function Welcome({ onAsk }: { onAsk: (q: string) => void }) {
  return (
    <div className="pt-6 sm:pt-12">
      <h2 className="text-center text-[28px] font-semibold tracking-tight text-slate-900">How can I help you today?</h2>
      <p className="mx-auto mt-2 max-w-lg text-center text-[15px] text-slate-500">
        Ask about student records, fees and courses, or about university policies — or questions that need both.
      </p>
      <div className="mt-10 grid gap-4 sm:grid-cols-3">
        {WELCOME_GROUPS.map((g) => (
          <div key={g.id}>
            <h3 className="mb-2 px-1 text-[12px] font-semibold uppercase tracking-wide text-slate-400">{g.title}</h3>
            <div className="space-y-2">
              {g.items.slice(0, 2).map((q) => (
                <button key={q} onClick={() => onAsk(q)}
                  className="block w-full rounded-xl border border-slate-200 bg-white px-3.5 py-3 text-left text-[13.5px] leading-snug text-slate-700 transition hover:border-blue-300 hover:bg-blue-50/40 hover:text-blue-800">
                  {q}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
