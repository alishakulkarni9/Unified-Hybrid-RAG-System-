-- Governed semantic views (a small "metrics layer" for Text-to-SQL).
-- They define each business concept ONCE so that every generated query computes it the same way.
-- They are definitions, not answers: the LLM still writes the SQL that filters, joins, compares and ranks them.
-- Idempotent; applied by data_gen.generate_all and by `python -m data_gen.apply_views`.

CREATE OR REPLACE VIEW uni.v_student_fee_status AS
SELECT s.student_id,
  COALESCE(SUM(l.amount), 0)                                                         AS outstanding_balance,
  COALESCE(SUM(l.amount) FILTER (WHERE l.term = 'Fall-2026'), 0)                     AS current_term_balance,
  COALESCE(SUM(l.amount) FILTER (WHERE l.term = 'Fall-2026' AND l.txn_type = 'tuition_charge'), 0)
                                                                                     AS current_term_tuition,
  MAX(l.due_date) FILTER (WHERE l.term = 'Fall-2026')                                AS current_term_due_date,
  CASE WHEN COALESCE(SUM(l.amount), 0) > 0 AND CURRENT_DATE > MAX(l.due_date) FILTER (WHERE l.term = 'Fall-2026')
       THEN SUM(l.amount) ELSE 0 END                                                 AS overdue_balance,
  CASE WHEN COALESCE(SUM(l.amount), 0) > 0 AND CURRENT_DATE > MAX(l.due_date) FILTER (WHERE l.term = 'Fall-2026')
       THEN CURRENT_DATE - MAX(l.due_date) FILTER (WHERE l.term = 'Fall-2026') ELSE 0 END AS days_overdue,
  COALESCE(-SUM(l.amount) FILTER (WHERE l.txn_type = 'payment'), 0)                  AS total_paid,
  COALESCE(-SUM(l.amount) FILTER (WHERE l.txn_type = 'scholarship_credit'), 0)       AS scholarship_credits,
  COALESCE(SUM(l.amount) FILTER (WHERE l.txn_type = 'late_fee'), 0)                  AS late_fees,
  CURRENT_DATE                                                                       AS as_of_date
FROM uni.students s
LEFT JOIN uni.fee_ledger l ON l.student_id = s.student_id
GROUP BY s.student_id;

CREATE OR REPLACE VIEW uni.v_student_current_load AS
SELECT s.student_id,
  COUNT(e.enrolment_id)            AS current_courses,
  COALESCE(SUM(c.credits), 0)      AS current_credits,
  ROUND(AVG(e.attendance_pct), 2)  AS avg_attendance_pct
FROM uni.students s
LEFT JOIN uni.enrolments e ON e.student_id = s.student_id AND e.term = 'Fall-2026' AND e.status = 'enrolled'
LEFT JOIN uni.courses c    ON c.course_code = e.course_code
GROUP BY s.student_id;

GRANT SELECT ON uni.v_student_fee_status, uni.v_student_current_load TO app_reader;
