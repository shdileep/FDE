# Edge Cases Covered by TalentMatch AI

1. **Empty Resume / Empty JD:** Rejected with clear validation messages before any scoring or OpenAI call.
2. **Unsupported File Format:** Non-PDF/TXT uploads rejected immediately.
3. **Scanned / Image-Only PDF:** Detected via low extracted character count (< 80 chars) after PyMuPDF + pdfplumber fallback; displays OCR-not-enabled warning instead of scoring an empty document.
4. **Malformed or Encrypted PDF:** Caught cleanly via `ResumeParseError` without crashing Streamlit.
5. **Similar / Confusable Skills:** Strict boundary & non-equivalence checks ensure `Java != JavaScript`, `FastAPI != Flask`, `SQL != PostgreSQL`, `RAG != Fine-Tuning`.
6. **Duplicate Skills:** Deduplicated prior to matching and scoring so repeated keywords never inflate scores.
7. **Missing Optional JD Categories:** Preferred skills, experience, or project expectations omitted from a JD are excluded and remaining weights are renormalized to 100%.
8. **Invalid / Missing OpenAI API Key:** Deterministic Python matching, scoring, 5-line summary, and clearly labeled rule-based fallback questions keep the app 100% functional.
