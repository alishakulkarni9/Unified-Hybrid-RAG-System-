-- Unified Hybrid RAG — database schema (idempotent: drops & recreates app schemas)
CREATE EXTENSION IF NOT EXISTS vector;

DROP SCHEMA IF EXISTS uni CASCADE;
DROP SCHEMA IF EXISTS rag CASCADE;
CREATE SCHEMA uni;
CREATE SCHEMA rag;

-- ---------------- Structured source of truth ----------------
CREATE TABLE uni.departments (
  dept_id      TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  head_of_dept TEXT,
  building     TEXT
);
CREATE TABLE uni.programmes (
  programme_id   TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  dept_id        TEXT REFERENCES uni.departments,
  level          TEXT CHECK (level IN ('UG','PG')),
  duration_years INT,
  annual_tuition NUMERIC(10,2)
);
CREATE TABLE uni.faculty (
  faculty_id    TEXT PRIMARY KEY,
  full_name     TEXT NOT NULL,
  dept_id       TEXT REFERENCES uni.departments,
  title         TEXT,
  research_area TEXT,
  email         TEXT
);
CREATE TABLE uni.students (
  student_id      TEXT PRIMARY KEY,
  first_name      TEXT, last_name TEXT, email TEXT,
  programme_id    TEXT REFERENCES uni.programmes,
  dept_id         TEXT REFERENCES uni.departments,
  enrolment_year  INT,
  year_of_study   INT,
  status          TEXT CHECK (status IN ('active','on_leave','probation','graduated')),
  study_mode      TEXT CHECK (study_mode IN ('full_time','part_time')),
  cgpa            NUMERIC(3,2),
  household_income NUMERIC(12,2)
);
CREATE TABLE uni.courses (
  course_code   TEXT PRIMARY KEY,
  title         TEXT NOT NULL,
  dept_id       TEXT REFERENCES uni.departments,
  credits       INT,
  level         TEXT,
  faculty_id    TEXT REFERENCES uni.faculty,
  capacity      INT,
  description   TEXT
);
CREATE TABLE uni.enrolments (
  enrolment_id  SERIAL PRIMARY KEY,
  student_id    TEXT REFERENCES uni.students,
  course_code   TEXT REFERENCES uni.courses,
  term          TEXT,
  status        TEXT CHECK (status IN ('enrolled','completed','dropped')),
  grade_letter  TEXT,
  grade_points  NUMERIC(3,2),
  attendance_pct NUMERIC(5,2)
);
CREATE TABLE uni.fee_ledger (
  txn_id      SERIAL PRIMARY KEY,
  student_id  TEXT REFERENCES uni.students,
  term        TEXT,
  txn_date    DATE,
  due_date    DATE,
  txn_type    TEXT CHECK (txn_type IN ('tuition_charge','late_fee','payment','scholarship_credit')),
  description TEXT,
  amount      NUMERIC(10,2)   -- charges positive, credits (payments/scholarships) negative
);
CREATE TABLE uni.timetable (
  slot_id      SERIAL PRIMARY KEY,
  course_code  TEXT REFERENCES uni.courses,
  term         TEXT,
  day_of_week  TEXT,
  start_time   TIME,
  end_time     TIME,
  room         TEXT,
  session_type TEXT
);
CREATE TABLE uni.scholarships (
  scholarship_id TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  award_type     TEXT,
  annual_amount  NUMERIC(10,2),
  min_cgpa       NUMERIC(3,2),
  policy_section TEXT
);
CREATE TABLE uni.scholarship_awards (
  award_id       SERIAL PRIMARY KEY,
  student_id     TEXT REFERENCES uni.students,
  scholarship_id TEXT REFERENCES uni.scholarships,
  term           TEXT,
  amount         NUMERIC(10,2),
  status         TEXT CHECK (status IN ('active','suspended','completed'))
);
CREATE INDEX ON uni.enrolments(student_id);
CREATE INDEX ON uni.enrolments(course_code, term);
CREATE INDEX ON uni.fee_ledger(student_id);
CREATE INDEX ON uni.timetable(course_code, term);

-- ---------------- Retrieval store (pgvector + FTS) ----------------
CREATE TABLE rag.documents (
  doc_id     TEXT PRIMARY KEY,
  title      TEXT NOT NULL,
  doc_type   TEXT NOT NULL,          -- handbook | policy | research | entity_card | uploaded
  dept_id    TEXT,
  year       INT,
  source     TEXT,
  metadata   JSONB DEFAULT '{}'::jsonb
);
CREATE TABLE rag.chunks (
  chunk_id   TEXT PRIMARY KEY,
  doc_id     TEXT REFERENCES rag.documents ON DELETE CASCADE,
  page       INT,
  section    TEXT,
  chunk_type TEXT,                    -- prose | table_row | entity_card
  content    TEXT NOT NULL,
  metadata   JSONB DEFAULT '{}'::jsonb,
  embedding  vector(384),
  tsv        tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(section,'') || ' ' || content)) STORED
);
CREATE INDEX ON rag.chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON rag.chunks USING gin (tsv);
CREATE INDEX ON rag.chunks (doc_id);

-- Schema-linking catalog: one embedded description per table (used to pick tables for Text-to-SQL)
CREATE TABLE rag.schema_docs (
  table_name  TEXT PRIMARY KEY,
  description TEXT NOT NULL,
  ddl         TEXT NOT NULL,
  embedding   vector(384)
);

-- ---------------- Read-only role for Text-to-SQL ----------------
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_reader') THEN
    CREATE ROLE app_reader NOLOGIN;
  END IF;
END $$;
GRANT app_reader TO CURRENT_USER;          -- lets the app SET LOCAL ROLE app_reader
GRANT USAGE ON SCHEMA uni TO app_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA uni TO app_reader;
REVOKE ALL ON SCHEMA rag FROM app_reader;
