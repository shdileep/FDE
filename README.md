# Shubh AI — TalentMatch AI

**Intelligent Candidate Screening & Dual-Portal Talent Platform**

Shubh AI combines a web-based Candidate & Enterprise portal experience with **TalentMatch AI**, a deterministic, explainable resume-to-job-description screening workspace built to eliminate manual cross-checking while remaining resilient with or without an LLM key.

---

## Final Link

- **GitHub Repository:** [https://github.com/shdileep/FDE](https://github.com/shdileep/FDE)
- **Live Streaming Link:** [https://fde-git-main-dileepgalla200056-2496s-projects.vercel.app/index.html](https://fde-git-main-dileepgalla200056-2496s-projects.vercel.app/index.html)
- **Demo Video Link:** [https://drive.google.com/file/d/16dohi5FiBQ82Q-fMw4HfOUDq-U0XgBKW/view?usp=sharing](https://drive.google.com/file/d/16dohi5FiBQ82Q-fMw4HfOUDq-U0XgBKW/view?usp=sharing)

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Web Portals (Frontend)** | HTML5, Tailwind CSS, GSAP (`3.12.5`), Material Symbols, Vanilla JavaScript |
| **Authentication** | Clerk (`clerk-config.js`) + local-first persistence shim (`zavran-persistence.js`) |
| **Screening UI & Charts** | Python `3.12+`, Streamlit (`>=1.40.0`), Custom CSS, Plotly (`>=5.24.0`) |
| **Document Parsing** | PyMuPDF (`>=1.24.0`), `pdfplumber` (`>=0.11.0`) |
| **NLP & Matching** | Python `re` (Regex), RapidFuzz (`>=3.9.0`) |
| **AI & Schema Validation** | OpenAI Python SDK (`>=1.55.0`, Responses API), Pydantic (`>=2.9.0`) |
| **Database** | Neon Serverless PostgreSQL (`psycopg2-binary`, `@neon/config`, `@neon/env`), SQLite (local fallback) |
| **Testing & Config** | Pytest (`>=8.3.0`), `python-dotenv` (`>=1.0.1`) |

---

## Models & Methods Used

### 1. AI Reasoning Model
- **OpenAI `gpt-5.4-mini`** (configurable via `OPENAI_MODEL`) invoked through the **OpenAI Responses API** (`services/openai_service.py`) with bounded retries (`max_retries=2`) and a `25.0s` timeout.
- Used strictly as an explanation, alignment-narrative, and interview-question generation layer—never as an opaque black-box score override.
- **No-Key / Error Fallback:** Automatically falls back to deterministic rule-based generation if `OPENAI_API_KEY` is missing, invalid, or rate-limited.

### 2. Document Ingestion & Parsing
- **PyMuPDF (`fitz`) + `pdfplumber` fallback** (`services/resume_parser.py`) for page-by-page PDF and TXT/MD extraction.
- Automatically detects and flags empty, encrypted, malformed, and scanned/image-only PDFs without producing fake scores.

### 3. Skill Extraction & Matching
- **Deterministic Regex + Canonical Synonym Mapping** (`SKILL_SYNONYMS`) combined with controlled **RapidFuzz** fuzzy matching (`services/skill_extractor.py`, `services/skill_matcher.py`).
- Prevents duplicate-skill score inflation and keeps similar but non-equivalent technologies distinct (e.g., `Java` vs. `JavaScript`, `FastAPI` vs. `Flask`, `SQL` vs. `PostgreSQL`, `RAG` vs. `Fine-Tuning`).

### 4. Transparent Weighted Scoring & Classification
- **Default Rubric Weights (`config.py`):**
  - Required Skills: **60%**
  - Preferred Skills: **15%**
  - Experience Alignment: **15%** (explicit years vs. JD minimum)
  - Project & Responsibility Alignment: **10%**
  - *Dynamic Renormalization:* Categories omitted from the JD are excluded and remaining weights are renormalized to `100%`.
- **Evidence Points:** Exact or verified synonym match = `1.0`, partial (skills-only mention without project/work proof) = `0.5`, missing = `0.0`.
- **Match Categories:** `80–100%` **Strong Match** · `60–79%` **Moderate Match** · `< 60%` **Low Match**.
- **3-Way Screening Status:** `Shortlisted` (`>= 75%`), `Review Required` (`>= 50%`), `Rejected` (`< 50%`), with manual recruiter override support.

### 5. Credibility & Repetition Analysis
- `services/credibility_analyzer.py` flags keyword stuffing, repeated bullet lines/4-word phrases, and high-impact claims (e.g., *"scalable"*, *"architected"*, *"production-grade"*) that lack supporting quantitative metrics.

---

## Database & Validation

### Database Architecture
The platform supports a dual-backend persistence layer (`talentmatch-ai/database/db.py`):
- **Primary (Cloud):** **Neon Serverless PostgreSQL** via `DATABASE_URL` / `DATABASE_URL_UNPOOLED` using `psycopg2.pool.ThreadedConnectionPool` (`RealDictCursor`), defined in `talentmatch-ai/database/schema_pg.sql` and configured for branch management in `neon.ts` (`.neon` project `dark-snow-06701613`).
- **Fallback (Local):** **SQLite** (`talentmatch-ai/database/talentmatch.db`) initialized from `talentmatch-ai/database/schema.sql` when no `DATABASE_URL` is set.
- **Core Tables:**
  - `job_descriptions` — Saved JDs, extracted required/preferred skills, minimum experience, and education requirements.
  - `candidate_analyses` — Candidate contact info, scores, 3-way status, skill evidence JSON, credibility analysis JSON, screening questions, summaries, and AI mode.
  - `activity_log` — Audit trail of screening and management events.
  - `app_settings` — Persisted scoring weights and classification thresholds.

### Validation & Testing
- **Pydantic Output Validation (`services/openai_service.py`):**
  - `AIReasoningSchema` enforces `alignment_explanation` (`min_length=10`), exactly `3` `ScreeningQuestionSchema` items, and exactly `5` `summary_lines`. Any `ValidationError` triggers the deterministic fallback.
- **Input & Business Rule Validators (`talentmatch-ai/utils/validators.py`):**
  - `validate_uploaded_file`: Enforces allowed extensions (`.pdf`, `.txt`, `.md`, `.text`), blocks binary formats, rejects `0`-byte files, and enforces the `MAX_UPLOAD_MB` (`10 MB` default) limit.
  - `validate_resume_text` / `validate_jd_text`: Enforces minimum meaningful content (`MIN_RESUME_CHARS = 80`, `MIN_JD_CHARS = 40` and `>= 6` words).
  - `validate_scoring_weights`: Ensures all 4 weight categories are present, non-negative, and sum to exactly `100%`.
- **Automated Test Suite:** `talentmatch-ai/tests/test_talentmatch.py` includes **15 Pytest cases** covering strong/partial/weak candidates, empty/scanned/malformed PDFs, OpenAI fallback, similar-skill disambiguation, duplicate-skill deduplication, weight renormalization, 3-way classification overrides, credibility/repetition detection, and DB/PDF export.

---

## Project Features

### Web Portals (Root)
- **Landing & Role Selection:** Branded Shubh AI landing page (`index.html`) with inline SVG partner badges and role router (`role-selection.html`).
- **Candidate & Screening Portal (`candidate-portal.html`):**
  - **Automatic Resume & JD Matcher:** Drag-and-drop PDF/TXT/MD/DOCX upload with automatic candidate name, target role, experience, and project extraction (no manual name/role/text entry required).
  - **Color-Coded Score Bars & 3-Line Feedback:** Labeled Red (`<50%`), Orange (`50–74%`), and Green (`>=75%`) progress bars, plus structured **Strong / But / With** 3-line recruiter feedback and 3 targeted screening questions.
  - **Analytics & Overall Pie Charts:** Candidate match & status bars, Strong vs. Missing skills charts, and an **Overall Candidates Analytics** section with pie/donut charts for Shortlist Breakdown, Matching vs. Missing Skills, and Candidate Fit Tiers.
  - **Detailed View Report Modal:** Displays experience count, detected project bullets, score breakdown charts, skills ratio bar, and role/experience/project feedback.
- **Enterprise Flow:** Recruiter/enterprise portal (`enterprise-portal.html`) integrated with Clerk authentication (`clerk-config.js`).

### TalentMatch AI Workspace (`talentmatch-ai/`)
1. **Dashboard:** Real-time screening KPIs, Plotly match score distribution, recent analyses, and activity feed.
2. **Bulk Screening (Resume Matcher):** Drag-and-drop PDF/TXT upload, editable JD skill extraction, transparent score gauge, green/amber/red skill evidence cards, 3 tailored screening questions, and 5-line recruiter summary.
3. **Candidates:** Search, role/category filtering, sorting, full candidate report view (`candidate_report.py`), status override, and record deletion.
4. **Job Library:** Create, edit, delete, and reuse saved job descriptions.
5. **Interview Kit:** Browse, copy, and download role-specific screening questions.
6. **Analytics:** Interactive Plotly visualizations for score distributions, top matched/missing skills, and screening volume over time.
7. **Settings:** OpenAI connection status, active model info, customizable scoring weights (validated to `100%`), and threshold configuration.
8. **Multi-Format Export:** Export candidate reports and interview kits as TXT, Markdown, JSON, and PDF.

---

## Quick Start

```bash
# 1. Install Python dependencies
pip install -r talentmatch-ai/requirements.txt

# 2. Configure environment (optional for AI mode & Neon Postgres)
cp talentmatch-ai/.env.example talentmatch-ai/.env

# 3. Run the automated test suite (15 tests)
npm test

# 4. Launch TalentMatch AI
npm start
```
