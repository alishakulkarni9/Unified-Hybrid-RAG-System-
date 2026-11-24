// Read-only conversation history, stored in this browser only (localStorage). Old conversations can be
// viewed but not continued. Storage failures (private mode, quota) never break the app.
import type { Turn } from "./types";

export interface Conversation { id: number; title: string; createdAt: number; turns: Turn[] }

const KEY = "uia-history";
const MAX = 25;

export function loadHistory(): Conversation[] {
  try {
    const raw = localStorage.getItem(KEY);
    const list = raw ? (JSON.parse(raw) as Conversation[]) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function save(list: Conversation[]): void {
  let items = list.slice(0, MAX);
  while (items.length) {
    try { localStorage.setItem(KEY, JSON.stringify(items)); return; }
    catch { items = items.slice(0, -1); }          // quota exceeded: drop the oldest and retry
  }
  try { localStorage.removeItem(KEY); } catch { /* storage unavailable */ }
}

/** Insert or update a conversation (most recent first). Only finished turns are stored. */
export function upsertConversation(list: Conversation[], id: number, turns: Turn[]): Conversation[] {
  const done = turns.filter((t) => !t.pending && (t.response || t.error)).map(({ pending: _p, ...t }) => t);
  if (!done.length) return list;
  const prev = list.find((c) => c.id === id);
  const conv: Conversation = { id, title: done[0].question, createdAt: prev?.createdAt ?? id, turns: done };
  const next = [conv, ...list.filter((c) => c.id !== id)];
  save(next);
  return next;
}

export function deleteConversation(list: Conversation[], id: number): Conversation[] {
  const next = list.filter((c) => c.id !== id);
  save(next);
  return next;
}
