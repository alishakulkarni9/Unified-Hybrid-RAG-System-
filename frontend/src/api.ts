import type { AskResponse, DocInfo, Health } from "./types";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  health: () => fetch("/api/health").then((r) => json<Health>(r)),
  documents: () => fetch("/api/documents").then((r) => json<DocInfo[]>(r)),
  ask: (question: string, provider?: string) =>
    fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, provider }),
    }).then((r) => json<AskResponse>(r)),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return fetch("/api/documents/upload", { method: "POST", body: fd }).then((r) => json<{ doc_id: string; chunks: number }>(r));
  },
};
