from typing import List, Optional

from services.jd_parser import ParsedJD
from services.openai_service import AIReasoningSchema
from services.scoring_engine import ScoreBreakdown
from services.skill_matcher import SkillMatchResult


def build_five_line_summary(
    candidate_name: str,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    score: ScoreBreakdown,
    ai_result: Optional[AIReasoningSchema] = None,
) -> List[str]:
    """Produce an exact 5-line recruiter-ready summary grounded in analysis evidence."""
    if ai_result and len(ai_result.summary_lines) == 5:
        lines = [ln.replace("\n", " ").strip() for ln in ai_result.summary_lines]
        if all(lines):
            return lines

    strongest = ", ".join(m.skill for m in match_result.matched[:5]) or "No direct required skill matches evidenced"
    gaps_list = [f"{m.skill} ({m.requirement_type})" for m in match_result.missing[:4]]
    partial_list = [f"{p.skill} (partial)" for p in match_result.partial[:2]]
    combined_gaps = ", ".join(gaps_list + partial_list) or "No major skill gaps identified"

    if score.overall_score >= 80:
        next_action = "Suggested next action: Proceed to technical phone screen focusing on project depth and any minor gaps."
    elif score.overall_score >= 60:
        next_action = "Suggested next action: Conduct a targeted screening call using the 3 gap-verification questions before advancing."
    else:
        next_action = "Suggested next action: Hold or probe core missing requirements closely before scheduling a full interview loop."

    return [
        f"1. Candidate: {candidate_name} | Target Role: {jd.job_title}",
        f"2. Match Score: {score.overall_score:.1f}% ({score.match_category}) — {score.matched_count} matched, {score.partial_count} partial, {score.missing_count} missing",
        f"3. Strongest Matching Skills: {strongest}",
        f"4. Key Gaps / Partial Matches: {combined_gaps}",
        f"5. {next_action}",
    ]
