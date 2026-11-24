export type Route = "structured" | "unstructured" | "hybrid" | "out_of_scope";

export interface SqlAttempt {
  attempt: number; outcome: string; sql?: string; error?: string; rows?: number; plan_cost?: number; ms?: number;
}
export interface SqlLink { mention: string; table: string; column: string; value: string; label: string }
export interface SqlSource {
  id: string; type: "sql"; intent: string; origin: "template" | "template_fallback" | "llm" | "record"; sql: string;
  columns: string[]; rows: (string | number | null)[][]; row_count: number; cited: boolean;
  // dynamic Text-to-SQL provenance (absent for template evidence)
  tables?: string[]; assumptions?: string[]; attempts?: SqlAttempt[]; plan_cost?: number | null;
  join_paths?: string[]; linked?: { links: SqlLink[]; ambiguous: string[] };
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
  route_detail: { route: Route; scores: Record<string, number>; signals: Record<string, boolean>; reason: string;
                  nearest?: Record<string, string> | null };
  abstained: boolean; partial: boolean; grounded: boolean;
  verification: { grounded?: boolean; checked?: number; derived?: number[]; unsupported?: number[]; citations?: string[]; unknown_citations?: string[] };
  retries: number; sources: Source[]; trace: TraceStep[]; llm: string; total_ms: number;
  generation_mode?: string | null;
  entities?: Record<string, string[]>;
  graph?: { seeds: string[]; facts: string[]; nodes: number; edges: number; used_as_evidence: boolean } | null;
}

export interface Health {
  status: string; llm: string; llm_available: boolean;
  llm_status?: { mode: "llm" | "offline_extractive"; provider: string; model: string | null; fallback: string | null };
  database?: { status: "connected" | "unavailable"; latency_ms?: number; students?: number; error?: string };
  index?: { status: "ready" | "empty" | "unknown"; documents?: number; chunks?: number; embedded_chunks?: number; schema_tables?: number; embedding_model?: string };
}
export interface DocInfo { doc_id: string; title: string; doc_type: string; dept: string | null; year: number | null; chunks: number; table_chunks: number }

export interface Turn { id: number; question: string; response?: AskResponse; error?: string; pending?: boolean }
