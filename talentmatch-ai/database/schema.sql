CREATE TABLE IF NOT EXISTS job_descriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_title TEXT NOT NULL,
    company_name TEXT DEFAULT '',
    full_jd TEXT NOT NULL,
    required_skills_json TEXT NOT NULL DEFAULT '[]',
    preferred_skills_json TEXT NOT NULL DEFAULT '[]',
    min_experience_years REAL,
    education_req TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS candidate_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_name TEXT NOT NULL,
    candidate_email TEXT DEFAULT '',
    candidate_phone TEXT DEFAULT '',
    target_role TEXT NOT NULL,
    recruiter_notes TEXT DEFAULT '',
    resume_filename TEXT DEFAULT '',
    resume_text_excerpt TEXT DEFAULT '',
    experience_years REAL,
    education_summary TEXT DEFAULT '',
    jd_id INTEGER,
    jd_text_excerpt TEXT DEFAULT '',
    overall_score REAL NOT NULL,
    match_category TEXT NOT NULL,
    screening_status TEXT NOT NULL DEFAULT 'Review Required',
    status_overridden INTEGER NOT NULL DEFAULT 0,
    classification_reason TEXT DEFAULT '',
    required_score REAL NOT NULL,
    preferred_score REAL,
    experience_score REAL,
    project_score REAL,
    matched_count INTEGER NOT NULL DEFAULT 0,
    partial_count INTEGER NOT NULL DEFAULT 0,
    missing_count INTEGER NOT NULL DEFAULT 0,
    matched_skills_json TEXT NOT NULL DEFAULT '[]',
    partial_skills_json TEXT NOT NULL DEFAULT '[]',
    missing_skills_json TEXT NOT NULL DEFAULT '[]',
    experience_alignment_json TEXT NOT NULL DEFAULT '{}',
    project_relevance_json TEXT NOT NULL DEFAULT '[]',
    rubric_json TEXT NOT NULL DEFAULT '[]',
    credibility_json TEXT NOT NULL DEFAULT '{}',
    strengths_json TEXT NOT NULL DEFAULT '[]',
    gaps_json TEXT NOT NULL DEFAULT '[]',
    recommendation TEXT DEFAULT '',
    questions_json TEXT NOT NULL DEFAULT '[]',
    summary_lines_json TEXT NOT NULL DEFAULT '[]',
    weights_json TEXT NOT NULL DEFAULT '{}',
    ai_mode TEXT NOT NULL DEFAULT 'rule-based',
    ai_explanation TEXT DEFAULT '',
    resume_hash TEXT DEFAULT '',
    batch_id TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (jd_id) REFERENCES job_descriptions(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    related_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
