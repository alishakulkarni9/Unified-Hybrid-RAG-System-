export type Route = "structured" | "unstructured" | "hybrid" | "out_of_scope";

export interface SqlSource {
  id: string; type: "sql"; intent: string; origin: "template" | "llm"; sql: string;
  columns: string[]; rows: (string | number | null)[][]; row_count: number; cited: boolean;
}
export interface DocSource {
  id: string; type: "document" | "entity_card"; doc_id: string; title: string; page: number;
  section: string; chunk_type: string; content: string; metadata: Record<string, unknown>;
  scores: { dense_rank: number | null; dense_sim: number | null; kw_rank: number | null; rrf: number };
  cited: boolean;
}
export interface GraphSource { id: string; type: "graph"; facts: string[]; seeds: string[]; cited: boolean }
export type Source = SqlSource | DocSource | GraphSource;

export interface TraceStep { step: string; ms?: number; [k: string]: unknown }

export interface AskResponse {
  question: string; answer: string; route: Route;
  route_detail: { route: Route; scores: Record<string, number>; signals: Record<string, boolean>; reason: string };
  abstained: boolean; partial: boolean; grounded: boolean;
  verification: { grounded?: boolean; checked?: number; derived?: number[]; unsupported?: number[]; citations?: string[] };
  retries: number; sources: Source[]; trace: TraceStep[]; llm: string; total_ms: number;
}

export interface Health { status: string; llm: string; llm_available: boolean; students?: number; documents?: number; chunks?: number }
export interface DocInfo { doc_id: string; title: string; doc_type: string; dept: string | null; year: number | null; chunks: number; table_chunks: number }

export interface Turn { id: number; question: string; response?: AskResponse; error?: string; pending?: boolean }
