# TalentMatch AI — AI-Powered Resume vs. Job Description Matching Platform

## 1. Project Overview
TalentMatch AI is a recruiter-ready candidate screening workspace built to eliminate hours of manual resume-to-JD cross-checking. It combines deterministic PDF/TXT parsing, evidence-backed skill matching, transparent weighted scoring, SQLite persistence, and optional OpenAI Responses API reasoning with automatic rule-based fallback.

## 2. Business Problem & FDE Decomposition
Recruiters routinely toggle between multi-page PDF resumes and dense job descriptions to judge fit, often relying on quick keyword skims. TalentMatch AI decomposes this problem into five reliable stages:
1. **Safe Ingestion:** Handle messy, scanned, encrypted, and malformed PDFs or TXT files without crashing.
2. **Deterministic Matching:** Separate mandatory vs. preferred skills, prevent duplicate-skill inflation, and distinguish exact/synonym evidence from bare keyword mentions.
3. **Explainable Scoring:** Compute a reproducible weighted score that never penalizes candidates for unstated JD requirements.
4. **Grounded AI Reasoning:** Use OpenAI strictly as an explanation, project-alignment, and question-generation layer validated with Pydantic—never as a black-box score override.
5. **No-Key Resilience:** Keep the entire workflow (matching, scoring, 5-line summary, 3 screening questions, exports, and SQLite history) functional even when OpenAI is unavailable.

## 3. Features
- **Dashboard:** Real-time metrics computed from SQLite, recent analyses, Plotly match distribution, and activity feed.
- **Resume Matcher:** Drag-and-drop PDF/TXT upload, editable JD requirement extraction, transparent scoring gauge, green/amber/red skill evidence cards, 3 targeted screening questions, and 5-line recruiter summary.
- **Candidates History:** Search, role/category filtering, sorting, view details, summary download, and delete with confirmation.
- **Job Library:** Save, edit, delete, and reuse job descriptions in SQLite.
- **Interview Kit:** Browse, copy, and download generated screening questions.
- **Analytics:** Plotly visualizations for score distribution, matched/missing skills, and volume over time.
- **Settings:** OpenAI connection status, model info, configurable scoring weights (validated to 100%), and privacy/retention details.

## 4. Architecture
```
talentmatch-ai/
├── app.py                   # Streamlit app shell, sidebar, header, routing
├── config.py                # Environment & scoring defaults
├── database/                # SQLite schema & CRUD helpers
├── services/                # Parsing, matching, scoring, OpenAI, summary, export
├── pages/                   # 7 modular Streamlit pages
├── utils/                   # Text normalization, validation, filename helpers
├── assets/                  # Custom SaaS styling
├── test_data/               # Sample resumes, JDs, and edge-case notes
└── tests/                   # Pytest suite covering 12+ evaluation scenarios
```

## 5. Tech Stack

| Layer | Technology | Role in TalentMatch AI |
| :--- | :--- | :--- |
| **Frontend & UI** | Streamlit, Custom CSS, Plotly | Interactive 7-page recruiter workspace, match gauge, and analytics charts |
| **Document Ingestion** | PyMuPDF (`fitz`), `pdfplumber` | Page-by-page PDF text extraction, fallback parsing, and scanned/malformed PDF detection |
| **Matching & NLP** | Python Regex, RapidFuzz | Text normalization, synonym mapping, controlled fuzzy matching, and duplicate-skill prevention |
| **AI & Validation** | OpenAI Python SDK (Responses API), Pydantic | Structured JSON reasoning (`gpt-5.4-mini` default), strict schema validation, and rule-based fallback |
| **Persistence & Tests** | SQLite, `python-dotenv`, Pytest | Local history for analyses, JDs, and activity logs; 13 automated evaluation tests |

## 6. Instant Rubrics & Highlights

### Instant Scoring Rubric (100% Transparent)
- **Required Skills (60%):** Core mandatory requirements from the JD.
- **Preferred Skills (15%):** Nice-to-have skills (excluded & renormalized if omitted in JD).
- **Experience Alignment (15%):** Explicit years of experience vs. JD minimum (never inferred from graduation dates).
- **Project & Responsibility Alignment (10%):** Overlap between candidate projects/bullets and JD responsibilities.
- **Evidence Points:** Exact or verified synonym match = **1.0 pt**, partial (skills-only mention without project/work proof) = **0.5 pt**, missing = **0.0 pt**.
- **Match Categories:** `80–100%` **Strong Match** · `60–79%` **Moderate Match** · `< 60%` **Low Match**.

### Instant Recruiter Highlights
- **Color-Coded Evidence Cards:** Green (matched with exact resume snippet & section), Amber (partial evidence), Red (missing gaps).
- **3 Tailored Screening Questions:** Grounded in missing required skills, partial matches, or unverified project claims.
- **5-Line Recruiter Summary:** Ready to copy or export as TXT, Markdown, JSON, and Interview Kit.
- **Zero-Key Resilience:** Runs end-to-end with deterministic Python logic even without an OpenAI API key.

## 6. Installation & Execution
```bash
cd talentmatch-ai
pip install -r requirements.txt
cp .env.example .env
# Optional: add OPENAI_API_KEY=sk-... to .env
streamlit run app.py
```

## 7. Scoring Methodology
- **Default Weights:** Required Skills (60%), Preferred Skills (15%), Experience Alignment (15%), Project Alignment (10%).
- **Skill Points:** Exact / verified synonym match = `1.0`, partial (skills-only mention without project/work evidence) = `0.5`, missing = `0.0`.
- **Renormalization:** Categories omitted from the JD are excluded and remaining weights are renormalized to 100%.

## 8. Edge Cases Handled
- Empty resumes and empty JDs
- Unsupported file extensions and oversized uploads
- Scanned/image-only PDFs (OCR-not-enabled warning, no fake score)
- Malformed or encrypted PDFs
- Similar/non-equivalent skills (`Java` vs `JavaScript`, `FastAPI` vs `Flask`, `SQL` vs `PostgreSQL`, `RAG` vs `Fine-Tuning`)
- Duplicate skills in resumes/JDs
- Missing or invalid OpenAI API keys (bounded retries + deterministic fallback)

## 9. Testing
```bash
pytest tests/test_talentmatch.py -v
```

## 10. Known Limitations & Future Improvements
- **Known Limitations:** Scanned/image-only PDFs require OCR (not enabled in MVP); single-user local SQLite storage.
- **Future Improvements:** Optional OCR pipeline for scanned PDFs, bulk multi-resume batch ranking, and ATS webhook export.
