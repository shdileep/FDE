CREATE TABLE IF NOT EXISTS job_descriptions (
    id SERIAL PRIMARY KEY,
    job_title TEXT NOT NULL,
    company_name TEXT NOT NULL DEFAULT '',
    full_jd TEXT NOT NULL,
    required_skills_json TEXT NOT NULL DEFAULT '[]',
    preferred_skills_json TEXT NOT NULL DEFAULT '[]',
    min_experience_years DOUBLE PRECISION,
    education_req TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS candidate_analyses (
    id SERIAL PRIMARY KEY,
    candidate_name TEXT NOT NULL,
    candidate_email TEXT NOT NULL DEFAULT '',
    candidate_phone TEXT NOT NULL DEFAULT '',
    target_role TEXT NOT NULL,
    recruiter_notes TEXT NOT NULL DEFAULT '',
    resume_filename TEXT NOT NULL DEFAULT '',
    resume_text_excerpt TEXT NOT NULL DEFAULT '',
    experience_years DOUBLE PRECISION,
    education_summary TEXT NOT NULL DEFAULT '',
    jd_id INTEGER REFERENCES job_descriptions(id) ON DELETE SET NULL,
    jd_text_excerpt TEXT NOT NULL DEFAULT '',
    overall_score DOUBLE PRECISION NOT NULL,
    match_category TEXT NOT NULL,
    screening_status TEXT NOT NULL DEFAULT 'Review Required',
    status_overridden INTEGER NOT NULL DEFAULT 0,
    classification_reason TEXT NOT NULL DEFAULT '',
    required_score DOUBLE PRECISION NOT NULL,
    preferred_score DOUBLE PRECISION,
    experience_score DOUBLE PRECISION,
    project_score DOUBLE PRECISION,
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
    recommendation TEXT NOT NULL DEFAULT '',
    questions_json TEXT NOT NULL DEFAULT '[]',
    summary_lines_json TEXT NOT NULL DEFAULT '[]',
    weights_json TEXT NOT NULL DEFAULT '{}',
    ai_mode TEXT NOT NULL DEFAULT 'rule-based',
    ai_explanation TEXT NOT NULL DEFAULT '',
    resume_hash TEXT NOT NULL DEFAULT '',
    batch_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS activity_log (
    id SERIAL PRIMARY KEY,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    related_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
