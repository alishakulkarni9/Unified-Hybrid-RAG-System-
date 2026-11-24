import type { Route, Source } from "../types";

/** Plain-language labels: users see what the answer is based on, not the retrieval technique. */
export const ROUTE_META: Record<Route, { label: string; tech: string; cls: string }> = {
  structured: { label: "Student records", tech: "Structured · Text-to-SQL", cls: "bg-blue-50 text-blue-700" },
  unstructured: { label: "University documents", tech: "Unstructured · hybrid search", cls: "bg-indigo-50 text-indigo-700" },
  hybrid: { label: "Records + policy", tech: "Hybrid · SQL + documents", cls: "bg-sky-50 text-sky-800" },
  out_of_scope: { label: "Not supported", tech: "Out of scope / blocked", cls: "bg-slate-100 text-slate-600" },
};

export function Pill({ children, tone = "slate", title, className = "" }: {
  children: React.ReactNode; tone?: "slate" | "green" | "red" | "amber" | "blue"; title?: string; className?: string;
}) {
  const tones = {
    slate: "bg-slate-100 text-slate-600",
    green: "bg-emerald-50 text-emerald-700",
    red: "bg-rose-50 text-rose-700",
    amber: "bg-amber-50 text-amber-800",
    blue: "bg-blue-50 text-blue-700",
  };
  return <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11.5px] font-medium ${tones[tone]} ${className}`}>{children}</span>;
}

export function Dot({ tone }: { tone: "green" | "red" | "amber" | "slate" | "blue" }) {
  const c = { green: "bg-emerald-500", red: "bg-rose-500", amber: "bg-amber-500", slate: "bg-slate-400", blue: "bg-blue-500" }[tone];
  return <span className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${c}`} />;
}

const INTENT_LABEL: Record<string, string> = {
  student_fee_balance: "Fee account", student_profile: "Student profile", student_current_courses: "Current courses",
  student_timetable: "Timetable", student_grades: "Grades", course_overview: "Course details",
  course_timetable: "Course schedule", course_enrolment_ranking: "Enrolment ranking", dept_student_stats: "Department statistics",
  outstanding_by_dept: "Outstanding fees", low_attendance: "Attendance report", scholarship_recipients: "Scholarship recipients",
  text_to_sql: "Database query", student_record: "Student record",
};

/** Human-friendly name of a source, used in answer chips. */
export function sourceLabel(s: Source): string {
  if (s.type === "sql") return `Records · ${INTENT_LABEL[s.intent] ?? s.intent.replace(/_/g, " ")}`;
  if (s.type === "graph") return "Relationship graph";
  if (s.type === "entity_card") return s.title.replace(" (from database)", "");
  return s.page ? `${s.title} · p.${s.page}` : s.title;
}

export const intentLabel = (i: string) => INTENT_LABEL[i] ?? i.replace(/_/g, " ");

export function generationLabel(mode?: string | null): { text: string; tone: "blue" | "amber" | "slate" } {
  if (!mode) return { text: "—", tone: "slate" };
  if (mode === "llm") return { text: "AI-written from cited evidence", tone: "blue" };
  if (mode === "offline_extractive") return { text: "Offline mode · evidence quoted", tone: "amber" };
  if (mode.startsWith("llm_fallback_extractive")) return { text: "AI unavailable · evidence quoted", tone: "amber" };
  if (mode === "abstained") return { text: "No answer given", tone: "slate" };
  return { text: mode, tone: "slate" };
}
