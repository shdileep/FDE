import json
from typing import Any, Dict, List

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from utils.helpers import sanitize_filename


def build_export_filename(candidate_name: str, target_role: str, suffix: str, ext: str) -> str:
    """Generate sanitized export filename e.g. Dileep_Sai_AI_Engineer_Analysis.txt."""
    cand = sanitize_filename(candidate_name)
    role = sanitize_filename(target_role)
    return f"{cand}_{role}_{suffix}.{ext}"


def format_summary_txt(record: Dict[str, Any]) -> str:
    lines = record.get("summary_lines", [])
    header = f"TalentMatch AI — Recruiter Screening Summary\n{'=' * 48}\n"
    body = "\n".join(lines)
    note = "\n\nNote: Decision-support screening aid generated from supplied resume and JD evidence."
    return header + body + note


def format_summary_markdown(record: Dict[str, Any]) -> str:
    lines = record.get("summary_lines", [])
    matched = ", ".join(m["skill"] for m in record.get("matched_skills", [])) or "None"
    partial = ", ".join(p["skill"] for p in record.get("partial_skills", [])) or "None"
    missing = ", ".join(ms["skill"] for ms in record.get("missing_skills", [])) or "None"

    md = [
        f"# TalentMatch AI Analysis: {record.get('candidate_name', 'Candidate')}",
        f"**Target Role:** {record.get('target_role', '')}",
        f"**Match Score:** {record.get('overall_score', 0):.1f}% ({record.get('match_category', '')})",
        f"**Mode:** {record.get('ai_mode', 'rule-based')}",
        "",
        "## Five-Line Recruiter Summary",
        *[f"- {ln}" for ln in lines],
        "",
        "## Skill Breakdown",
        f"- **Matched:** {matched}",
        f"- **Partial:** {partial}",
        f"- **Missing:** {missing}",
        "",
        "## Screening Questions",
    ]
    for idx, q in enumerate(record.get("questions", []), 1):
        md.append(f"### Q{idx}: {q.get('skill_or_claim', '')}")
        md.append(f"{q.get('question', '')}")
        md.append(f"- **Why it matters:** {q.get('why_it_matters', '')}")
        md.append(f"- **Follow-up:** {q.get('follow_up_question', '')}")
        md.append("")
    return "\n".join(md)


def format_interview_kit_txt(record: Dict[str, Any]) -> str:
    out = [
        f"TalentMatch AI — Interview Kit",
        f"Candidate: {record.get('candidate_name', 'Candidate')}",
        f"Target Role: {record.get('target_role', '')}",
        "=" * 50,
        "",
    ]
    for idx, q in enumerate(record.get("questions", []), 1):
        out.append(f"Question {idx} ({q.get('source', 'Rule-based')}) — {q.get('skill_or_claim', '')}")
        out.append(q.get("question", ""))
        out.append(f"Why it matters: {q.get('why_it_matters', '')}")
        demo = "; ".join(q.get("strong_answer_demonstrates", []))
        out.append(f"Strong answer demonstrates: {demo}")
        out.append(f"Follow-up: {q.get('follow_up_question', '')}")
        out.append("")
    return "\n".join(out)


def format_analysis_json(record: Dict[str, Any]) -> str:
    return json.dumps(record, indent=2, default=str)


def format_candidate_report_pdf(record: Dict[str, Any]) -> bytes:
    """Generate a clean, structured PDF evaluation report using PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    margin_x = 42
    max_w = 595 - 2 * margin_x
    y = 48

    def _ensure_space(needed: float = 40) -> None:
        nonlocal page, y
        if y + needed > 800:
            page = doc.new_page(width=595, height=842)
            y = 48

    def _write_heading(text: str, size: float = 12.5) -> None:
        nonlocal y
        _ensure_space(28)
        page.insert_text((margin_x, y), text, fontsize=size, fontname="helv", color=(0.06, 0.09, 0.16))
        y += size + 6

    def _write_wrapped(text: str, size: float = 9.5, indent: float = 0) -> None:
        nonlocal y
        if not text:
            return
        words = str(text).split()
        lines: List[str] = []
        cur = ""
        approx_chars = max(30, int((max_w - indent) / (size * 0.52)))
        for w in words:
            if len(cur) + len(w) + 1 <= approx_chars:
                cur = f"{cur} {w}".strip()
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        for ln in lines:
            _ensure_space(16)
            page.insert_text((margin_x + indent, y), ln, fontsize=size, fontname="helv", color=(0.2, 0.25, 0.33))
            y += size + 3.5

    _write_heading(f"TalentMatch AI — Candidate Screening Report", size=15)
    _write_wrapped(
        f"Candidate: {record.get('candidate_name', 'Unknown')} | Email: {record.get('candidate_email') or 'N/A'} | Phone: {record.get('candidate_phone') or 'N/A'}",
        size=10,
    )
    _write_wrapped(
        f"Target Role: {record.get('target_role', '')} | Match Score: {record.get('overall_score', 0):.1f}% | Status: {record.get('screening_status', 'Review Required')}",
        size=10,
    )
    if record.get("classification_reason"):
        _write_wrapped(f"Classification Note: {record['classification_reason']}", size=9)
    y += 6

    _write_heading("5-Line Recruiter Summary")
    for ln in record.get("summary_lines", []):
        _write_wrapped(ln, indent=8)
    y += 6

    _write_heading("Evaluation Rubric")
    for row in record.get("rubric", []):
        _write_wrapped(
            f"• {row.get('criterion', '')} (Weight {row.get('weight', '')}): {row.get('score', '')} — {row.get('explanation', '')}",
            indent=8,
        )
    y += 6

    _write_heading("Skills Breakdown")
    matched = ", ".join(m["skill"] for m in record.get("matched_skills", [])) or "None"
    partial = ", ".join(p["skill"] for p in record.get("partial_skills", [])) or "None"
    missing = ", ".join(ms["skill"] for ms in record.get("missing_skills", [])) or "None"
    _write_wrapped(f"Matched: {matched}", indent=8)
    _write_wrapped(f"Partial (Skills-only): {partial}", indent=8)
    _write_wrapped(f"Missing: {missing}", indent=8)
    y += 6

    cred = record.get("credibility", {})
    if cred:
        _write_heading(f"Evidence Strength: {cred.get('evidence_strength', 'Moderate Evidence')}")
        for note in cred.get("notes", []):
            _write_wrapped(f"• {note}", indent=8)
        for claim in cred.get("claims_to_verify", []):
            _write_wrapped(f"• Verify '{claim.get('project', '')}': {claim.get('verification_note', '')}", indent=8)
        for mo in cred.get("missing_outcomes", []):
            _write_wrapped(f"• {mo}", indent=8)
        y += 6

    _write_heading("Tailored Screening Questions")
    for idx, q in enumerate(record.get("questions", []), 1):
        _write_wrapped(f"Q{idx} ({q.get('skill_or_claim', '')}): {q.get('question', '')}", indent=8)
        _write_wrapped(f"Why it matters: {q.get('why_it_matters', '')}", size=8.8, indent=16)
        _write_wrapped(
            f"Strong answer: {'; '.join(q.get('strong_answer_demonstrates', []))}",
            size=8.8,
            indent=16,
        )
        y += 3

    if record.get("recommendation"):
        _write_heading("Recruiter Recommendation")
        _write_wrapped(record["recommendation"], indent=8)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
