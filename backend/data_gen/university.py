"""Single source of truth for the fictional Halvorsen University.
Both the relational seed data and the generated policy PDFs read from here,
so numbers in documents and database can never drift apart."""

UNIVERSITY = "Halvorsen University"
CURRENT_TERM = "Fall-2026"
TERMS = ["Fall-2023", "Spring-2024", "Fall-2024", "Spring-2025", "Fall-2025", "Spring-2026", "Fall-2026"]
TERM_START = {  # first teaching day; fee due date = start + 22 days
    "Fall-2023": "2023-08-28", "Spring-2024": "2024-01-15", "Fall-2024": "2024-08-26",
    "Spring-2025": "2025-01-13", "Fall-2025": "2025-08-25", "Spring-2026": "2026-01-12",
    "Fall-2026": "2026-08-24",
}
LATE_FEE = 75.00
MAX_CREDITS_PER_TERM = 24
MIN_ATTENDANCE = 75

DEPARTMENTS = [
    ("CSE", "Computer Science & Engineering", "Prof. Priya Raman", "Turing Hall"),
    ("EEE", "Electrical & Electronic Engineering", "Prof. Daniel Okafor", "Faraday Building"),
    ("BUS", "School of Business", "Prof. Hannah Whitlock", "Marlow House"),
    ("MTH", "Mathematics & Statistics", "Prof. Arjun Mehta", "Noether Building"),
    ("EDU", "School of Education", "Prof. Elena Varga", "Montessori Wing"),
]

# programme_id, name, dept, level, years, annual tuition (USD)
PROGRAMMES = [
    ("BSC-CS", "BSc Computer Science", "CSE", "UG", 4, 14500.00),
    ("MSC-DS", "MSc Data Science", "CSE", "PG", 2, 18200.00),
    ("BENG-EE", "BEng Electrical Engineering", "EEE", "UG", 4, 14800.00),
    ("MENG-PS", "MEng Power Systems", "EEE", "PG", 2, 17500.00),
    ("BBA", "Bachelor of Business Administration", "BUS", "UG", 3, 12600.00),
    ("MBA", "Master of Business Administration", "BUS", "PG", 2, 21000.00),
    ("BSC-MATH", "BSc Mathematics", "MTH", "UG", 3, 11200.00),
    ("MSC-STAT", "MSc Statistics", "MTH", "PG", 2, 15800.00),
    ("BED", "Bachelor of Education", "EDU", "UG", 4, 9800.00),
    ("MED-EL", "MEd Educational Leadership", "EDU", "PG", 2, 12400.00),
]

# faculty_id, name, dept, title, research area
FACULTY = [
    ("F-CSE-01", "Prof. Priya Raman", "CSE", "Professor", "Federated learning and privacy-preserving analytics"),
    ("F-CSE-02", "Dr. Marcus Lindqvist", "CSE", "Associate Professor", "Distributed systems"),
    ("F-CSE-03", "Dr. Aisha Bello", "CSE", "Assistant Professor", "Natural language processing"),
    ("F-CSE-04", "Dr. Tomas Novak", "CSE", "Senior Lecturer", "Databases and information retrieval"),
    ("F-EEE-01", "Prof. Daniel Okafor", "EEE", "Professor", "Microgrids and reinforcement learning control"),
    ("F-EEE-02", "Dr. Mei Lin Zhou", "EEE", "Associate Professor", "Power electronics"),
    ("F-EEE-03", "Dr. Rafael Ortega", "EEE", "Assistant Professor", "Embedded signal processing"),
    ("F-BUS-01", "Prof. Hannah Whitlock", "BUS", "Professor", "Corporate finance"),
    ("F-BUS-02", "Dr. Kwame Asante", "BUS", "Associate Professor", "Operations and supply chains"),
    ("F-BUS-03", "Dr. Sofia Marchetti", "BUS", "Lecturer", "Marketing analytics"),
    ("F-MTH-01", "Prof. Arjun Mehta", "MTH", "Professor", "Bayesian statistics"),
    ("F-MTH-02", "Dr. Ingrid Solberg", "MTH", "Associate Professor", "Numerical optimisation"),
    ("F-MTH-03", "Dr. Yusuf Karim", "MTH", "Lecturer", "Probability theory"),
    ("F-EDU-01", "Prof. Elena Varga", "EDU", "Professor", "Active learning pedagogy and student retention"),
    ("F-EDU-02", "Dr. Grace Mwangi", "EDU", "Senior Lecturer", "Inclusive education"),
]

# course_code, title, dept, credits, level, faculty, capacity, description
COURSES = [
    ("CS101", "Introduction to Programming", "CSE", 6, "UG", "F-CSE-04", 120, "Python programming, control flow, functions and basic data structures."),
    ("CS201", "Data Structures and Algorithms", "CSE", 6, "UG", "F-CSE-02", 100, "Lists, trees, graphs, sorting, complexity analysis."),
    ("CS301", "Database Systems", "CSE", 6, "UG", "F-CSE-04", 80, "Relational modelling, SQL, indexing, transactions and query optimisation."),
    ("CS340", "Machine Learning", "CSE", 6, "UG", "F-CSE-01", 80, "Supervised and unsupervised learning, model evaluation, neural networks."),
    ("CS410", "Natural Language Processing", "CSE", 6, "UG", "F-CSE-03", 60, "Text representation, transformers, retrieval-augmented generation."),
    ("DS510", "Privacy-Preserving Machine Learning", "CSE", 6, "PG", "F-CSE-01", 40, "Federated learning, differential privacy and secure aggregation."),
    ("DS520", "Large-Scale Data Systems", "CSE", 6, "PG", "F-CSE-02", 40, "Distributed storage, stream processing and vector databases."),
    ("EE101", "Circuit Analysis", "EEE", 6, "UG", "F-EEE-03", 100, "DC/AC circuits, network theorems and transient analysis."),
    ("EE220", "Signals and Systems", "EEE", 6, "UG", "F-EEE-03", 90, "Fourier and Laplace transforms, LTI systems."),
    ("EE330", "Power Electronics", "EEE", 6, "UG", "F-EEE-02", 70, "Converters, inverters and motor drives."),
    ("EE450", "Smart Grids", "EEE", 6, "UG", "F-EEE-01", 60, "Grid automation, distributed generation and demand response."),
    ("PS510", "Microgrid Control", "EEE", 6, "PG", "F-EEE-01", 35, "Optimal and learning-based control of islanded microgrids."),
    ("BU101", "Principles of Management", "BUS", 6, "UG", "F-BUS-02", 150, "Planning, organising, leading and controlling organisations."),
    ("BU210", "Financial Accounting", "BUS", 6, "UG", "F-BUS-01", 140, "Financial statements, double-entry bookkeeping, ratio analysis."),
    ("BU320", "Marketing Analytics", "BUS", 6, "UG", "F-BUS-03", 90, "Customer segmentation, attribution and A/B testing."),
    ("BU350", "Operations Management", "BUS", 6, "UG", "F-BUS-02", 90, "Process design, inventory and supply-chain planning."),
    ("MB610", "Corporate Finance", "BUS", 6, "PG", "F-BUS-01", 50, "Valuation, capital structure and risk management."),
    ("MA101", "Calculus I", "MTH", 6, "UG", "F-MTH-03", 160, "Limits, derivatives, integrals and applications."),
    ("MA201", "Linear Algebra", "MTH", 6, "UG", "F-MTH-02", 140, "Vector spaces, matrices, eigenvalues and decompositions."),
    ("MA310", "Probability and Statistics", "MTH", 6, "UG", "F-MTH-03", 120, "Random variables, distributions, estimation and testing."),
    ("MA420", "Numerical Optimisation", "MTH", 6, "UG", "F-MTH-02", 60, "Gradient methods, convex optimisation, constrained problems."),
    ("ST510", "Bayesian Data Analysis", "MTH", 6, "PG", "F-MTH-01", 35, "Priors, posterior inference, MCMC and hierarchical models."),
    ("ED101", "Foundations of Education", "EDU", 6, "UG", "F-EDU-02", 90, "History, philosophy and sociology of education."),
    ("ED230", "Learning and Assessment", "EDU", 6, "UG", "F-EDU-01", 80, "Learning theories, formative and summative assessment."),
    ("ED340", "Inclusive Classrooms", "EDU", 6, "UG", "F-EDU-02", 70, "Universal design for learning and differentiated instruction."),
    ("EL510", "Educational Leadership", "EDU", 6, "PG", "F-EDU-01", 30, "School improvement, policy and change management."),
]

# Final-year PG research projects. Kept OUT of the elective pools (and generated with a separate RNG) so adding
# them does not shift the seeded random stream: they fill the current term of second-year PG students whose
# 6-course PG pool is exhausted (bug found in the data audit: 36 PG students had no current enrolments).
PROJECT_COURSES = [
    ("DS690", "Data Science Research Project", "CSE", 12, "PG", "F-CSE-01", 60, "Supervised research project and dissertation in data science."),
    ("PS690", "Power Systems Research Project", "EEE", 12, "PG", "F-EEE-01", 40, "Supervised research project in power and energy systems."),
    ("MB690", "MBA Capstone Consulting Project", "BUS", 12, "PG", "F-BUS-01", 60, "Team consulting engagement with an industry partner."),
    ("ST690", "Statistics Dissertation", "MTH", 12, "PG", "F-MTH-01", 40, "Independent statistical research dissertation."),
    ("EL690", "Educational Leadership Dissertation", "EDU", 12, "PG", "F-EDU-01", 30, "Practice-based research dissertation in school leadership."),
]

# scholarship_id, name, type, annual amount, min CGPA, handbook section
SCHOLARSHIPS = [
    ("SCH-MERIT", "Merit Excellence Scholarship", "merit", 4000.00, 3.60, "Scholarship Policy s.2"),
    ("SCH-ACCESS", "Halvorsen Access Grant", "need", 3000.00, 2.50, "Scholarship Policy s.3"),
    ("SCH-RA", "Graduate Research Assistantship", "research", 6000.00, 3.30, "Scholarship Policy s.4"),
    ("SCH-FIRST", "First-Year Entrance Award", "entrance", 1500.00, None, "Scholarship Policy s.5"),
]
ACCESS_INCOME_CAP = 45000.00

GRADE_SCALE = [  # letter, points, min mark
    ("A", 4.00, 85), ("A-", 3.70, 80), ("B+", 3.30, 75), ("B", 3.00, 70), ("B-", 2.70, 65),
    ("C+", 2.30, 60), ("C", 2.00, 55), ("D", 1.00, 50), ("F", 0.00, 0),
]

REFUND_SCHEDULE = [  # withdrawal window, % tuition refunded
    ("Before the first teaching day", 100), ("Week 1", 90), ("Week 2", 75),
    ("Weeks 3-4", 50), ("After week 4", 0),
]

# Fixed demo students (the rest are seeded-random). They anchor the demo scenarios.
DEMO_STUDENTS = {
    "HU2023-0142": dict(first="Aarav", last="Sharma", programme="BSC-CS", ability=3.85, income=88000,
                        mode="full_time", overdue=True),   # strong CGPA but overdue fees -> merit nuance
    "HU2024-0057": dict(first="Chloe", last="Martin", programme="BSC-CS", ability=3.80, income=52000,
                        mode="full_time", overdue=False),  # clean merit candidate
    "HU2025-0310": dict(first="Kofi", last="Mensah", programme="BED", ability=3.05, income=31000,
                        mode="full_time", overdue=False),  # need-based (Access Grant) candidate
    "HU2025-0088": dict(first="Lena", last="Fischer", programme="MSC-DS", ability=3.55, income=60000,
                        mode="full_time", overdue=False),  # PG research assistantship candidate
}
