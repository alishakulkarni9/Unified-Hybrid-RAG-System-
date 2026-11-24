// Builds the 10-slide deck (editable .pptx for Canva), following the user's template style.
const pptxgen = require("pptxgenjs");
const path = require("path");

const OUT = process.argv[2] || "Unified_Hybrid_RAG_University.pptx";
const A = (f) => path.join(__dirname, "assets", f);
const H = "Garet", B = "Verdana";
const NAVY = "1A1B55", MAROON = "2E0B0B", INK = "1F2937", MUTED = "5B6472", GREY = "E3E3E3", LIGHT = "F2F2F4",
  CREAM = "FFF3EC", WHITE = "FFFFFF", BLUE = "3B5B92", GREEN = "2E7D4F";

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in, same aspect as the template
pres.title = "Unified Hybrid RAG System for University";
pres.author = "Unified Hybrid RAG System";

// ---------------------------------------------------------------- helpers
function logo(s) { s.addImage({ path: A("dell_logo.png"), x: 9.2, y: 0.1, w: 0.62, h: 0.62, objectName: "Dell logo" }); }
function pill(s, text, w = 6.2, y = 0.16) {
  s.addText(text, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.32, x: (10 - w) / 2, y, w, h: 0.64,
    fill: { color: NAVY }, color: WHITE, fontFace: H, fontSize: 26, bold: true, align: "center", valign: "middle",
    margin: 0, objectName: "Slide title" });
}
function ring(s, x, y, d, color = "D9D9D9", width = 4) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { type: "none" }, line: { color, width, dashType: "dash" },
    objectName: "Decorative ring" });
}
function card(s, x, y, w, h, fill = GREY, name = "Card") {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.18, fill: { color: fill }, line: { type: "none" }, objectName: name });
}
function num(s, n, x, y, d = 0.42, fill = NAVY, color = WHITE) {
  s.addText(String(n), { shape: pres.shapes.OVAL, x, y, w: d, h: d, fill: { color: fill }, color, fontFace: H,
    fontSize: 14, bold: true, align: "center", valign: "middle", margin: 0, objectName: `Step ${n}` });
}
function txt(s, text, o) { s.addText(text, { isTextBox: true, fontFace: B, color: INK, fontSize: 12, valign: "top", margin: 0, ...o }); }
function heading(s, text, o) { txt(s, text, { fontFace: H, bold: true, fontSize: 15, color: NAVY, ...o }); }
const bullets = (items, o = {}) => items.map((t, i) => ({ text: t, options: { bullet: { indent: 12 }, breakLine: i < items.length - 1, paraSpaceAfter: 5, ...o } }));

// ================================================================ 1. Title
{
  const s = pres.addSlide();
  s.background = { color: "FAF9FC" };
  s.addShape(pres.shapes.OVAL, { x: 1.35, y: -0.7, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.OVAL, { x: -1.9, y: 0.45, w: 2.85, h: 2.85, fill: { color: "E3E3E3" }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.OVAL, { x: 6.9, y: 3.4, w: 5.0, h: 5.0, fill: { color: "E3E3E3" }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.OVAL, { x: 8.95, y: 2.55, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.OVAL, { x: -0.55, y: 4.7, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { type: "none" }, objectName: "Circle" });
  ring(s, 8.6, 1.5, 0.45, "D9D9D9", 3);
  logo(s);
  s.addShape(pres.shapes.LINE, { x: 0.55, y: 0.98, w: 5.45, h: 0, line: { color: "333333", width: 0.75 }, objectName: "Top rule" });
  txt(s, "Unified Hybrid RAG System", { x: 0.55, y: 1.08, w: 7.6, h: 0.75, fontFace: H, bold: true, fontSize: 38, color: MAROON });
  txt(s, "for University Intelligence", { x: 0.55, y: 1.78, w: 7.6, h: 0.65, fontFace: H, bold: true, fontSize: 30, color: MAROON });
  txt(s, "One conversational assistant that answers questions across live student records and university documents, with verified numbers, cited sources and safe refusals.",
    { x: 0.55, y: 2.55, w: 5.2, h: 0.9, fontSize: 12, color: MUTED });
  txt(s, "CONTENTS", { x: 3.7, y: 3.38, w: 3, h: 0.3, fontFace: H, bold: true, fontSize: 13, color: INK });
  const items = ["Problem and Solution", "System Architecture", "Question Intake and Routing", "Structured Path: Text-to-SQL",
    "Document RAG and Synthesis", "Technology Stack", "Evaluation and Decisions", "Prototype"];
  items.forEach((t, i) => {
    const col = i < 4 ? 0 : 1, row = i % 4;
    txt(s, [{ text: String(i + 1).padStart(2, "0") + "  ", options: { bold: true, color: NAVY, fontFace: H } }, { text: t }],
      { x: 3.7 + col * 2.6, y: 3.72 + row * 0.33, w: 2.6, h: 0.3, fontSize: 10.5 });
  });
  s.addNotes("Introduce the project: a unified hybrid RAG system for a university. It answers questions that need live database records, policy documents, or both, and every number in the answer is checked against the evidence.");
}

// ================================================================ 2. Introduction
{
  const s = pres.addSlide();
  logo(s); pill(s, "Introduction", 4.2); ring(s, 9.45, 5.2, 0.7);
  card(s, 0.5, 1.05, 4.4, 2.75, GREY, "Problem card");
  heading(s, "The problem", { x: 0.75, y: 1.22, w: 4, h: 0.32 });
  txt(s, bullets([
    "University knowledge is split: live records (fees, grades, enrolments, timetables) sit in a relational database, while rules sit in handbooks, policies and research PDFs.",
    "Standard RAG only searches text. It cannot compute a balance, rank departments or check a rule against a student's record.",
    "Real questions need both sources at once, and an assistant that guesses numbers is worse than none.",
  ]), { x: 0.75, y: 1.6, w: 3.95, h: 2.1, fontSize: 11 });
  card(s, 5.1, 1.05, 4.4, 2.75, NAVY, "Solution card");
  txt(s, "Our solution", { x: 5.35, y: 1.22, w: 4, h: 0.32, fontFace: H, bold: true, fontSize: 15, color: WHITE });
  txt(s, bullets([
    "A hybrid conversational engine that reads each question and decides which sources it needs.",
    "Coordinated retrieval: LLM-written SQL over PostgreSQL and hybrid search over documents.",
    "Merges records with policy rules into one grounded answer that cites every source, or refuses when evidence is missing.",
  ]), { x: 5.35, y: 1.6, w: 3.95, h: 2.1, fontSize: 11, color: WHITE });
  const chips = [["Routes every question", "records · documents · both"], ["LLM-written SQL", "validated, read-only, self-correcting"],
    ["Numbers verified", "every figure traced to evidence"], ["Safe by design", "refuses instead of guessing"]];
  chips.forEach(([t, d], i) => {
    const x = 0.5 + i * 2.27;
    card(s, x, 4.05, 2.12, 1.05, LIGHT, "Value chip");
    num(s, i + 1, x + 0.15, 4.18, 0.36);
    txt(s, t, { x: x + 0.6, y: 4.18, w: 1.45, h: 0.38, fontFace: H, bold: true, fontSize: 11.5, color: NAVY, valign: "middle" });
    txt(s, d, { x: x + 0.15, y: 4.62, w: 1.9, h: 0.42, fontSize: 9.5, color: MUTED });
  });
  s.addNotes("The problem: data is split between a database and documents. Standard RAG fails on numbers and on rules applied to records. Our solution routes each question, retrieves from both sources in a coordinated way, and produces one grounded, cited answer, or a refusal.");
}

// ================================================================ 3. Architecture
{
  const s = pres.addSlide();
  logo(s); pill(s, "System Architecture", 6.0);
  const h = 4.62, w = h * (1600 / 960);
  s.addImage({ path: A("architecture.png"), x: (10 - w) / 2, y: 0.9, w, h, objectName: "Architecture diagram",
    altText: "System architecture: question intake and routing, structured Text-to-SQL path, document RAG path, hybrid, Neon PostgreSQL, grounded answer generation" });
  s.addNotes("Walk top to bottom: the question is analysed and routed without an LLM call; the structured path writes and validates SQL; the document path runs hybrid search and evidence grading; hybrid questions use both; one Neon PostgreSQL database holds records, documents and vectors; the final LLM step merges everything, cites every source and verifies every number.");
}

// ================================================================ 4. Intake & routing
{
  const s = pres.addSlide();
  logo(s); pill(s, "Question Intake and Routing", 7.0);
  txt(s, "Evaluation focus: Routing Intelligence. No LLM call is needed to decide where a question goes.",
    { x: 0.5, y: 0.95, w: 9, h: 0.3, fontSize: 11, color: MUTED, italic: true });
  const steps = [
    ["Safety guard", "Blocks data-modification and prompt-injection attempts before any retrieval."],
    ["Entity understanding", "Finds student IDs, names, courses, departments and scholarships; names resolve to records, duplicates are flagged."],
    ["Embedding match", "The question is embedded locally (bge-small, 384-d) and compared with labelled example questions for each route."],
    ["Signals and decision", "Record, policy, aggregation and self-described signals adjust the scores and pick the route."],
  ];
  steps.forEach(([t, d], i) => {
    const x = 0.5 + i * 2.27;
    card(s, x, 1.38, 2.12, 2.0, LIGHT, "Routing step");
    num(s, i + 1, x + 0.15, 1.52);
    txt(s, t, { x: x + 0.65, y: 1.52, w: 1.42, h: 0.42, fontFace: H, bold: true, fontSize: 11.5, color: NAVY, valign: "middle" });
    txt(s, d, { x: x + 0.15, y: 2.05, w: 1.85, h: 1.25, fontSize: 9.5 });
    if (i < 3) s.addText("›", { isTextBox: true, x: x + 2.1, y: 2.15, w: 0.2, h: 0.4, fontSize: 20, color: NAVY, bold: true, margin: 0, align: "center" });
  });
  const routes = [["Structured", "database records and numbers", NAVY, WHITE], ["Unstructured", "policies, handbook, research", BLUE, WHITE],
    ["Hybrid", "records checked against policy", "FFF8DC", INK], ["Out of scope", "safe refusal", GREY, INK]];
  routes.forEach(([t, d, f, c], i) => {
    const x = 0.5 + i * 1.6;
    card(s, x, 3.6, 1.5, 0.85, f, "Route");
    txt(s, t, { x: x + 0.1, y: 3.68, w: 1.3, h: 0.3, fontFace: H, bold: true, fontSize: 11, color: c, align: "center" });
    txt(s, d, { x: x + 0.1, y: 3.98, w: 1.3, h: 0.42, fontSize: 8.5, color: c, align: "center" });
  });
  txt(s, "Natural phrasing works: students named instead of an ID, students who describe themselves, and requests for “my records” without identity (the assistant asks for the student ID instead of guessing).",
    { x: 0.5, y: 4.6, w: 6.3, h: 0.75, fontSize: 9.5, color: MUTED });
  card(s, 7.05, 3.6, 2.45, 1.75, NAVY, "Routing stats");
  txt(s, "97.4%", { x: 7.2, y: 3.68, w: 2.2, h: 0.55, fontFace: H, bold: true, fontSize: 30, color: WHITE });
  txt(s, "routing accuracy on natural, ID-free student questions", { x: 7.2, y: 4.22, w: 2.2, h: 0.45, fontSize: 9, color: "DBE4F2" });
  txt(s, "94.6% on the original set · ~20 ms per question", { x: 7.2, y: 4.78, w: 2.2, h: 0.45, fontSize: 9, color: WHITE, bold: true });
  s.addNotes("Routing intelligence: a safety guard, entity understanding including name resolution, a local embedding match against labelled examples, and signals decide between database, documents, both, or a refusal. It runs in about 20 ms without an LLM. Accuracy: 94.6% on the original labelled set and 97.4% on natural questions without student IDs, up from 73.7% before natural intake.");
}

// ================================================================ 5. Text-to-SQL
{
  const s = pres.addSlide();
  logo(s); pill(s, "Structured Path: Dynamic Text-to-SQL", 7.6);
  const steps = [
    ["Schema context", "Tables, columns, keys, join paths and real column values read live from the database, plus a business glossary and governed metric views."],
    ["Value linking", "Names and titles in the question are mapped to exact database keys before any SQL is written."],
    ["LLM writes SQL", "Returns a JSON plan: intent, tables, stated assumptions and one SELECT query, with joins, subqueries, grouping and ranking."],
    ["Validate and guard", "AST check: single SELECT, approved tables only, every column exists, row limit enforced; query-plan cost cap."],
    ["Execute and self-correct", "Runs read-only; validator or database errors, empty results and missing record keys are fed back (up to 2 repairs)."],
  ];
  steps.forEach(([t, d], i) => {
    const y = 1.0 + i * 0.86;
    card(s, 0.5, y, 5.9, 0.76, i % 2 ? WHITE : LIGHT, "Text-to-SQL step");
    num(s, i + 1, 0.65, y + 0.17);
    txt(s, t, { x: 1.2, y: y + 0.08, w: 1.55, h: 0.6, fontFace: H, bold: true, fontSize: 11.5, color: NAVY, valign: "middle" });
    txt(s, d, { x: 2.8, y: y + 0.08, w: 3.5, h: 0.62, fontSize: 9, valign: "middle" });
  });
  card(s, 6.65, 1.0, 2.85, 2.55, NAVY, "Defence in depth");
  txt(s, "Defence in depth", { x: 6.85, y: 1.1, w: 2.5, h: 0.3, fontFace: H, bold: true, fontSize: 13, color: WHITE });
  ["AST validator (sqlglot)", "Read-only database role", "READ ONLY transaction", "Statement timeout + row cap"].forEach((t, i) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.85, y: 1.5 + i * 0.48, w: 2.45, h: 0.4, rectRadius: 0.1,
      fill: { color: "2C2E73" }, line: { type: "none" }, objectName: "Layer" });
    txt(s, `${i + 1}.  ${t}`, { x: 6.97, y: 1.5 + i * 0.48, w: 2.3, h: 0.4, fontSize: 9.5, color: WHITE, valign: "middle" });
  });
  card(s, 6.65, 3.7, 2.85, 1.6, GREY, "Text-to-SQL stat");
  txt(s, [{ text: "31/32", options: { fontSize: 30, bold: true, color: NAVY, fontFace: H } }, { text: "  vs 24/32", options: { fontSize: 13, color: MUTED, fontFace: H } }],
    { x: 6.85, y: 3.78, w: 2.5, h: 0.55 });
  txt(s, "unseen questions answered correctly: LLM-written SQL vs the earlier fixed-template pipeline (checked against ground-truth SQL)",
    { x: 6.85, y: 4.35, w: 2.5, h: 0.9, fontSize: 8.5, color: INK });
  s.addNotes("The structured path no longer depends on fixed templates. The LLM receives live schema context and linked values, returns a plan with its assumptions, and every query passes an AST validator and a cost check before running under four read-only safety layers. Errors and empty results are fed back for up to two repairs. On 32 unseen questions it scored 31 of 32 against ground truth, versus 24 for the template pipeline. Templates remain only as an offline fallback.");
}

// ================================================================ 6. Document RAG & hybrid synthesis
{
  const s = pres.addSlide();
  logo(s); pill(s, "Document RAG and Hybrid Synthesis", 7.4);
  card(s, 0.5, 1.0, 4.4, 3.45, LIGHT, "Document RAG");
  heading(s, "Unstructured path", { x: 0.72, y: 1.12, w: 4, h: 0.3 });
  const left = [
    ["Structure-aware parsing", "PDF headings, sections and tables; table rows become sentences (Tabular RAG)."],
    ["Schema mapping", "Database rows become entity cards tagged with source table and key; table descriptions are embedded for schema linking."],
    ["Hybrid search", "pgvector (meaning) + Postgres full-text (keywords), fused with Reciprocal Rank Fusion; metadata filters."],
    ["Self-RAG grading", "A relevance critic keeps only useful passages; weak evidence triggers a HyDE retry, then a broader search, then refusal."],
  ];
  left.forEach(([t, d], i) => {
    const y = 1.5 + i * 0.73;
    txt(s, t, { x: 0.72, y, w: 4, h: 0.25, fontFace: H, bold: true, fontSize: 10.5, color: INK });
    txt(s, d, { x: 0.72, y: y + 0.25, w: 4, h: 0.45, fontSize: 8.5, color: MUTED });
  });
  card(s, 5.1, 1.0, 4.4, 3.45, NAVY, "Hybrid synthesis");
  txt(s, "Hybrid synthesis and grounding", { x: 5.32, y: 1.12, w: 4, h: 0.3, fontFace: H, bold: true, fontSize: 15, color: WHITE });
  const right = [
    ["Evidence assembly", "The complete student record, the SQL results, policy passages and relevant relationship-graph facts, each labelled for citation."],
    ["Grounded generation", "The LLM merges records with rules into an answer and a criteria table: met, not met or not verifiable."],
    ["Verification", "Every number must appear in, or be derivable from, the evidence; every citation must exist; otherwise regenerate once or refuse."],
    ["Fail-soft", "Groq → Gemini fallback → offline mode that quotes the evidence directly."],
  ];
  right.forEach(([t, d], i) => {
    const y = 1.5 + i * 0.73;
    txt(s, t, { x: 5.32, y, w: 4, h: 0.25, fontFace: H, bold: true, fontSize: 10.5, color: WHITE });
    txt(s, d, { x: 5.32, y: y + 0.25, w: 4, h: 0.45, fontSize: 8.5, color: "DBE4F2" });
  });
  const stats = [["1.00", "Recall@5, hybrid retrieval"], ["100%", "answers with every number verified"], ["100%", "correct refusals on unsupported questions"]];
  stats.forEach(([v, l], i) => {
    const x = 0.5 + i * 3.03;
    card(s, x, 4.6, 2.88, 0.75, GREY, "Stat");
    txt(s, v, { x: x + 0.15, y: 4.66, w: 1.0, h: 0.6, fontFace: H, bold: true, fontSize: 20, color: NAVY, valign: "middle" });
    txt(s, l, { x: x + 1.1, y: 4.66, w: 1.7, h: 0.6, fontSize: 9, color: INK, valign: "middle" });
  });
  s.addNotes("Documents are parsed by structure and tables are turned into sentences. Database rows are mapped into searchable entity cards, which is our schema-mapping layer. Retrieval fuses vector and keyword search, and a Self-RAG critic decides whether the evidence is good enough. For hybrid questions the full record, SQL results and policy passages are merged into a cited answer with a criteria table, and every number is verified before the user sees it.");
}

// ================================================================ 7. Tech stack
{
  const s = pres.addSlide();
  logo(s); pill(s, "Technology Stack", 5.4);
  const stack = [
    ["PostgreSQL 16 (Neon) + pgvector", "One database for records, documents and vectors: joins, vector and keyword search together."],
    ["FastAPI", "Typed REST API for questions, health, documents and PDF upload."],
    ["LangGraph + LangChain", "State-machine orchestration with conditional retries; provider-independent LLM layer."],
    ["Groq gpt-oss + Gemini", "Fast open-weight reasoning model with automatic fallback and an offline mode."],
    ["sentence-transformers (bge-small)", "Local 384-d embeddings for routing and retrieval: no API cost, works offline."],
    ["sqlglot", "Parses every LLM query into an AST to enforce read-only, allowlisted, limited SQL."],
    ["PyMuPDF", "Structure-aware PDF parsing, including cell-level table reconstruction."],
    ["NetworkX", "Relationship graph linking faculty, courses, papers and departments."],
    ["Model Context Protocol (MCP)", "Exposes the system as three read-only enterprise data-connector tools."],
    ["React + TypeScript + Tailwind", "Chat UI with citations, evidence inspector, history and dark mode."],
  ];
  stack.forEach(([t, d], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.5 + col * 4.55, y = 1.0 + row * 0.88;
    const dark = (row + col) % 2 === 0;
    card(s, x, y, 4.45, 0.78, dark ? NAVY : CREAM, "Stack item");
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.12, y: y + 0.11, w: 0.56, h: 0.56, rectRadius: 0.1,
      fill: { color: WHITE }, line: { color: dark ? WHITE : "E0D6CE", width: 0.75 }, objectName: "Icon slot" });
    txt(s, t, { x: x + 0.82, y: y + 0.07, w: 3.5, h: 0.28, fontFace: H, bold: true, fontSize: 11, color: dark ? WHITE : MAROON });
    txt(s, d, { x: x + 0.82, y: y + 0.35, w: 3.5, h: 0.4, fontSize: 8.5, color: dark ? "DBE4F2" : "4A3A33" });
  });
  s.addNotes("Every component has a reason. PostgreSQL with pgvector keeps relational data and vectors in one place, so hybrid queries need no second store. LangGraph gives an explicit, testable state machine for retries. sqlglot is the safety backbone for LLM-written SQL. Local embeddings keep routing fast and free. MCP turns the system into a reusable enterprise connector.");
}

// ================================================================ 8. Evaluation & design decisions
{
  const s = pres.addSlide();
  logo(s); pill(s, "Evaluation and Design Decisions", 7.0);
  const stats = [["97.4%", "routing on natural questions", "94.6% original set"], ["31/32", "unseen Text-to-SQL questions", "vs 24/32 templates"],
    ["1.00", "Recall@5 hybrid retrieval", "dense + keyword + RRF"], ["100%", "grounded answers and refusals", "numbers verified"], ["145", "automated tests", "safety · SQL · routing · RAG"]];
  stats.forEach(([v, l, sub], i) => {
    const x = 0.5 + i * 1.82;
    card(s, x, 1.0, 1.7, 1.55, i % 2 ? LIGHT : NAVY, "Metric");
    const c = i % 2 ? NAVY : WHITE, c2 = i % 2 ? INK : "DBE4F2";
    txt(s, v, { x: x + 0.1, y: 1.08, w: 1.5, h: 0.55, fontFace: H, bold: true, fontSize: 24, color: c, align: "center" });
    txt(s, l, { x: x + 0.1, y: 1.65, w: 1.5, h: 0.45, fontSize: 9, color: c, align: "center", bold: true });
    txt(s, sub, { x: x + 0.1, y: 2.1, w: 1.5, h: 0.35, fontSize: 8, color: c2, align: "center" });
  });
  card(s, 0.5, 2.75, 9.0, 2.15, GREY, "Design decisions");
  heading(s, "Key design decisions", { x: 0.72, y: 2.86, w: 5, h: 0.3 });
  const decisions = [
    ["One PostgreSQL for everything", "records, documents and vectors in one engine; joint queries without a second store"],
    ["LLM SQL first, governed metrics", "flexible queries, but key metrics are defined once (views + glossary) for consistent numbers"],
    ["Routing without an LLM", "embeddings + signals: fast, deterministic and testable"],
    ["Defence in depth", "four read-only layers; raw LLM output never runs unvalidated"],
    ["Abstain rather than guess", "unknown students, missing data and weak evidence lead to a clear refusal"],
    ["Fail-soft providers", "Groq → Gemini → offline mode keeps the assistant answering"],
  ];
  decisions.forEach(([t, d], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.72 + col * 4.45, y = 3.22 + row * 0.53;
    txt(s, [{ text: t + ": ", options: { bold: true, color: NAVY } }, { text: d }], { x, y, w: 4.25, h: 0.5, fontSize: 9 });
  });
  txt(s, "Measured on a fictional, reproducibly generated university dataset with independently written ground truth.",
    { x: 0.5, y: 5.0, w: 9.0, h: 0.3, fontSize: 8.5, color: MUTED, italic: true });
  s.addNotes("All numbers come from evaluations we can rerun, scored against independently written ground truth. Routing 97.4% on natural questions, 31 of 32 unseen Text-to-SQL questions, perfect Recall@5 for hybrid retrieval, every answer's numbers verified, and 145 automated tests. The key decisions trade a little flexibility for trust: one database, governed metrics, routing without an LLM, layered read-only safety, and refusing rather than guessing.");
}

// ================================================================ 9. Prototype
{
  const s = pres.addSlide();
  logo(s); pill(s, "Prototype", 3.6, 0.16);
  txt(s, "Prototype\nLive Demo:", { x: 0.5, y: 1.05, w: 2.0, h: 0.75, fontFace: H, bold: true, fontSize: 16, color: MAROON, underline: true, valign: "middle" });
  card(s, 2.6, 1.05, 3.1, 0.75, GREY, "Demo link box");
  txt(s, "GitHub Link:", { x: 0.5, y: 2.05, w: 2.0, h: 0.75, fontFace: H, bold: true, fontSize: 16, color: MAROON, underline: true, valign: "middle" });
  card(s, 2.6, 2.05, 3.1, 0.75, GREY, "GitHub link box");
  card(s, 0.5, 3.05, 5.2, 2.3, LIGHT, "Run the prototype");
  heading(s, "Working end to end", { x: 0.72, y: 3.17, w: 4.8, h: 0.3 });
  txt(s, bullets([
    "FastAPI backend + React UI on a Neon PostgreSQL database",
    "Seeded, reproducible data: student records, fees, enrolments, policies and research papers",
    "One-command pre-demo smoke test (database, routing, SQL, documents, hybrid, refusals)",
    "Optional MCP server for Claude Desktop or the MCP Inspector",
    "Verified: 145 automated tests and 8/8 live smoke checks",
  ]), { x: 0.72, y: 3.55, w: 4.8, h: 1.75, fontSize: 9.5 });
  card(s, 5.95, 1.05, 3.55, 4.3, NAVY, "Features");
  txt(s, "What a user can do", { x: 6.15, y: 1.17, w: 3.2, h: 0.3, fontFace: H, bold: true, fontSize: 14, color: WHITE });
  const feats = [["Ask in plain English", "records, policies or both"], ["Get cited answers", "criteria tables and verified figures"],
    ["See how it was answered", "routing, SQL, documents and steps"], ["Add documents", "upload a PDF to the knowledge base"],
    ["Revisit past chats", "read-only history, dark mode"], ["Keep working offline", "evidence-quoting fallback mode"]];
  feats.forEach(([t, d], i) => {
    const y = 1.58 + i * 0.6;
    s.addShape(pres.shapes.OVAL, { x: 6.15, y: y + 0.06, w: 0.22, h: 0.22, fill: { color: "86B3E6" }, line: { type: "none" }, objectName: "Bullet dot" });
    txt(s, t, { x: 6.5, y, w: 2.9, h: 0.25, fontFace: H, bold: true, fontSize: 10.5, color: WHITE });
    txt(s, d, { x: 6.5, y: y + 0.25, w: 2.9, h: 0.28, fontSize: 8.5, color: "DBE4F2" });
  });
  s.addNotes("This is the working prototype: the demo video shows plain-English questions routed to the database, the documents, or both, with the 'how this answer was generated' view exposing routing, the generated SQL, the documents used and every step.");
}

// ================================================================ 10. Thank you
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.OVAL, { x: -1.9, y: 1.45, w: 3.6, h: 3.0, fill: { color: "E3E3E3" }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.OVAL, { x: 8.55, y: -1.0, w: 2.2, h: 2.0, fill: { color: "E3E3E3" }, line: { type: "none" }, objectName: "Circle" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 4.95, y: 5.15, w: 5.4, h: 1.0, rectRadius: 0.5, fill: { color: NAVY }, line: { type: "none" }, objectName: "Footer shape" });
  ring(s, 3.8, 0.55, 0.5, NAVY, 5); ring(s, 8.8, 3.7, 0.5, NAVY, 5); ring(s, 2.3, 4.6, 0.5, NAVY, 5);
  logo(s);
  txt(s, "Let’s build something that makes a difference.", { x: 1.6, y: 1.85, w: 7.5, h: 0.45, fontSize: 17, color: NAVY });
  txt(s, "Thank You!", { x: 1.55, y: 2.2, w: 8.2, h: 1.35, fontFace: H, bold: true, fontSize: 80, color: NAVY });
  txt(s, "Unified Hybrid RAG System for University Intelligence", { x: 1.6, y: 3.6, w: 7, h: 0.35, fontSize: 12, color: MUTED });
  s.addNotes("Close by restating the value: one assistant that safely combines live records and documents, measured, explainable and ready to extend.");
}

pres.writeFile({ fileName: OUT }).then((f) => console.log("written", f));
