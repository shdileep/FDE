from typing import Any, Dict, Optional

from services.credibility_analyzer import analyze_resume_evidence
from services.jd_parser import ParsedJD
from services.openai_service import generate_ai_insights
from services.question_generator import build_screening_questions
from services.resume_parser import ParsedResume, parse_resume_file
from services.scoring_engine import (
    build_hire_decision_fallback,
    build_ten_rubrics_fallback,
    calculate_match_score,
)
from services.skill_matcher import match_skills
from services.summary_generator import build_five_line_summary


def evaluate_resume_against_jd(
    filename: str,
    raw_bytes: bytes,
    jd: ParsedJD,
    jd_id: Optional[int] = None,
    weights: Optional[Dict[str, int]] = None,
    thresholds: Optional[Dict[str, int]] = None,
    recruiter_notes: str = "",
    batch_id: str = "",
    use_ai: bool = True,
) -> tuple[ParsedResume, Dict[str, Any]]:
    """
    Run the full deterministic + optional OpenAI evaluation pipeline for a single resume
    against a parsed JD. Raises ResumeParseError on invalid/empty/scanned/malformed files.
    """
    resume = parse_resume_file(filename, raw_bytes)
    candidate_name = resume.candidate_name or filename.rsplit(".", 1)[0].replace("_", " ").title()

    match_result = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(
        resume,
        jd,
        match_result,
        weights=weights,
        thresholds=thresholds,
    )
    credibility = analyze_resume_evidence(resume, match_result)

    if use_ai:
        ai_result, ai_mode, ai_status_msg = generate_ai_insights(
            resume, jd, match_result, score, candidate_name
        )
    else:
        ai_result, ai_mode, ai_status_msg = (
            None,
            "rule-based",
            "Deterministic rule-based evaluation.",
        )

    questions = build_screening_questions(resume, jd, match_result, ai_result)
    summary_lines = build_five_line_summary(candidate_name, jd, match_result, score, ai_result)
    ai_explanation = ai_result.alignment_explanation if ai_result else score.explanation

    if ai_result and getattr(ai_result, "ten_rubrics", None):
        ten_rubric_rows = [
            {
                "criterion": r.rubric_name,
                "weight": "10%",
                "score": f"{max(0, min(100, r.score_percentage))}%",
                "score_num": float(max(0, min(100, r.score_percentage))),
                "fit_level": r.fit_level,
                "evidence": r.feedback,
                "explanation": r.feedback,
            }
            for r in ai_result.ten_rubrics
        ]
        hire_decision = "Hire" if ai_result.hire_decision.strip().lower().startswith("hire") else "No Hire"
        hire_feedback = ai_result.hire_feedback.strip()
    else:
        ten_rubric_rows = build_ten_rubrics_fallback(resume, jd, match_result, score, credibility)
        hire_decision, hire_feedback = build_hire_decision_fallback(score, match_result)

    credibility["hire_decision"] = hire_decision
    credibility["hire_feedback"] = hire_feedback
    recommendation_text = f"{hire_decision} — {hire_feedback}"

    record: Dict[str, Any] = {
        "candidate_name": candidate_name,
        "candidate_email": resume.email,
        "candidate_phone": resume.phone,
        "target_role": jd.job_title,
        "recruiter_notes": recruiter_notes.strip(),
        "resume_filename": filename,
        "resume_text_excerpt": resume.normalized_text[:1500],
        "experience_years": resume.explicit_years_experience,
        "education_summary": resume.education_summary,
        "jd_id": jd_id,
        "jd_text_excerpt": jd.raw_text[:1500],
        "overall_score": score.overall_score,
        "match_category": score.match_category,
        "screening_status": score.screening_status,
        "status_overridden": 0,
        "classification_reason": score.classification_reason,
        "required_score": score.required_score,
        "preferred_score": score.preferred_score,
        "experience_score": score.experience_score,
        "project_score": score.project_score,
        "matched_count": score.matched_count,
        "partial_count": score.partial_count,
        "missing_count": score.missing_count,
        "matched_skills": [
            {
                "skill": m.skill,
                "canonical_skill": m.canonical_skill,
                "requirement_type": m.requirement_type,
                "match_type": m.match_type,
                "evidence_snippet": m.evidence_snippet,
                "source_section": m.source_section,
                "reason": m.reason,
            }
            for m in match_result.matched
        ],
        "partial_skills": [
            {
                "skill": p.skill,
                "canonical_skill": p.canonical_skill,
                "requirement_type": p.requirement_type,
                "evidence_snippet": p.evidence_snippet,
                "source_section": p.source_section,
                "missing_detail": p.missing_detail,
                "reason": p.reason,
            }
            for p in match_result.partial
        ],
        "missing_skills": [
            {
                "skill": ms.skill,
                "canonical_skill": ms.canonical_skill,
                "requirement_type": ms.requirement_type,
                "missing_detail": ms.missing_detail,
                "reason": ms.reason,
            }
            for ms in match_result.missing
        ],
        "experience_alignment": score.experience_alignment,
        "project_relevance": score.project_relevance,
        "rubric": ten_rubric_rows,
        "credibility": credibility,
        "strengths": score.strengths,
        "gaps": score.gaps,
        "recommendation": recommendation_text,
        "questions": questions,
        "summary_lines": summary_lines,
        "weights": score.effective_weights,
        "ai_mode": ai_mode,
        "ai_explanation": ai_explanation,
        "ai_status_msg": ai_status_msg,
        "resume_hash": resume.resume_hash,
        "batch_id": batch_id,
    }
    return resume, record
