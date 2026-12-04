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
- **Frontend:** Streamlit, Custom CSS, Plotly
- **Backend:** Python 3.12+, PyMuPDF, pdfplumber, RapidFuzz, Pydantic
- **AI Integration:** OpenAI Python SDK (Responses API, default `gpt-5.4-mini`)
- **Storage:** SQLite (`database/talentmatch.db`)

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
