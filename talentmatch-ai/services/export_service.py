import json
from typing import Any, Dict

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
