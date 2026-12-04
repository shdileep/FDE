from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config import DEFAULT_WEIGHTS
from services.jd_parser import ParsedJD
from services.resume_parser import ParsedResume
from services.skill_matcher import SkillMatchResult
from utils.helpers import classify_match_score


@dataclass
class ScoreBreakdown:
    overall_score: float
    match_category: str
    required_score: float
    preferred_score: Optional[float]
    experience_score: Optional[float]
    project_score: Optional[float]
    effective_weights: Dict[str, float]
    matched_count: int
    partial_count: int
    missing_count: int
    total_requirements: int
    experience_alignment: Dict[str, Any]
    project_relevance: List[Dict[str, Any]]
    explanation: str


def _score_skill_items(items: list) -> Optional[float]:
    if not items:
        return None
    earned = 0.0
    for item in items:
        if item.status == "matched":
            earned += 1.0
        elif item.status == "partial":
            earned += 0.5
    return round((earned / len(items)) * 100.0, 1)


def _evaluate_experience(resume: ParsedResume, jd: ParsedJD) -> tuple[Optional[float], Dict[str, Any]]:
    req_years = jd.min_experience_years
    cand_years = resume.explicit_years_experience
    has_work_section = bool(resume.sections.get("experience"))

    if req_years is None:
        return None, {
            "required_years": "Not specified in JD",
            "candidate_years": f"{cand_years:g} years (explicitly stated)" if cand_years is not None else "Not explicitly stated",
            "has_work_experience": has_work_section,
            "uncertainty": "JD does not specify a minimum years requirement; experience weight excluded and renormalized.",
        }

    if cand_years is not None:
        ratio = min(cand_years / max(req_years, 0.5), 1.0)
        score = round(ratio * 100.0, 1)
        uncertainty = "" if cand_years >= req_years else f"Resume states {cand_years:g} years vs. {req_years:g}+ years requested."
    elif has_work_section:
        score = 60.0
        uncertainty = "Work experience section is present, but total years of experience is not explicitly stated (never inferred from graduation dates)."
    else:
        score = 20.0
        uncertainty = "No explicit years of experience or work experience section found."

    return score, {
        "required_years": f"{req_years:g}+ years",
        "candidate_years": f"{cand_years:g} years" if cand_years is not None else "Not explicitly stated",
        "has_work_experience": has_work_section,
        "uncertainty": uncertainty,
    }


def _evaluate_projects(resume: ParsedResume, jd: ParsedJD, match_result: SkillMatchResult) -> tuple[Optional[float], List[Dict[str, Any]]]:
    if not jd.expects_projects and not jd.responsibilities:
        return None, []

    projects = resume.projects
    if not projects:
        exp_text = resume.sections.get("experience", "")
        if not exp_text:
            return 20.0, []
        return 55.0, []

    matched_terms = {m.canonical_skill.lower() for m in match_result.matched}
    jd_keywords = set(w.lower().strip(".,;:()") for w in " ".join(jd.responsibilities).split() if len(w) > 4)

    relevant_projects: List[Dict[str, Any]] = []
    best_proj_score = 0.0

    for proj in projects[:5]:
        combined = f"{proj['name']} {proj['description']}".lower()
        tech_hits = sorted({t for t in matched_terms if t in combined})
        resp_hits = sorted({w for w in jd_keywords if w in combined})
        score = min(100.0, 40.0 + len(tech_hits) * 15.0 + len(resp_hits) * 10.0)
        best_proj_score = max(best_proj_score, score)
        relevant_projects.append(
            {
                "project_name": proj["name"],
                "relevant_technologies": [t.title() for t in tech_hits],
                "matching_responsibilities": resp_hits[:5],
                "evidence": proj["description"][:240],
                "alignment_explanation": (
                    f"Aligns via {', '.join(tech_hits[:4])}."
                    if tech_hits
                    else "Project listed in resume; verify direct relevance to JD stack during screening."
                ),
            }
        )

    return round(best_proj_score, 1), relevant_projects


def calculate_match_score(
    resume: ParsedResume,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    weights: Optional[Dict[str, int]] = None,
) -> ScoreBreakdown:
    """Compute transparent, reproducible weighted match score with automatic renormalization for omitted JD categories."""
    cfg_weights = dict(weights or DEFAULT_WEIGHTS)

    all_items = match_result.matched + match_result.partial + match_result.missing
    req_items = [i for i in all_items if i.requirement_type == "Required"]
    pref_items = [i for i in all_items if i.requirement_type == "Preferred"]

    req_score = _score_skill_items(req_items)
    if req_score is None:
        req_score = 0.0

    pref_score = _score_skill_items(pref_items)
    exp_score, exp_alignment = _evaluate_experience(resume, jd)
    proj_score, proj_relevance = _evaluate_projects(resume, jd, match_result)

    available_scores: Dict[str, float] = {"required_skills": req_score}
    if pref_score is not None:
        available_scores["preferred_skills"] = pref_score
    if exp_score is not None:
        available_scores["experience"] = exp_score
    if proj_score is not None:
        available_scores["project_alignment"] = proj_score

    active_weight_sum = sum(cfg_weights[k] for k in available_scores)
    if active_weight_sum <= 0:
        effective_weights = {k: 1.0 / len(available_scores) for k in available_scores}
    else:
        effective_weights = {k: cfg_weights[k] / active_weight_sum for k in available_scores}

    overall = round(sum(available_scores[k] * effective_weights[k] for k in available_scores), 1)
    category = classify_match_score(overall)

    weight_parts = [f"{k.replace('_', ' ').title()}: {effective_weights[k] * 100:.0f}%" for k in available_scores]
    explanation = (
        f"Weighted score calculated from available JD categories ({', '.join(weight_parts)}). "
        "Exact/synonym skill matches earn 1.0 pt, partial evidence earns 0.5 pt, missing earns 0 pt."
    )

    return ScoreBreakdown(
        overall_score=overall,
        match_category=category,
        required_score=req_score,
        preferred_score=pref_score,
        experience_score=exp_score,
        project_score=proj_score,
        effective_weights={k: round(v * 100, 1) for k, v in effective_weights.items()},
        matched_count=len(match_result.matched),
        partial_count=len(match_result.partial),
        missing_count=len(match_result.missing),
        total_requirements=len(all_items),
        experience_alignment=exp_alignment,
        project_relevance=proj_relevance,
        explanation=explanation,
    )
