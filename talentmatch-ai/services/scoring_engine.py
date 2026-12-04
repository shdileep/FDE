from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from config import DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS
from services.jd_parser import ParsedJD
from services.resume_parser import ParsedResume
from services.skill_matcher import SkillMatchResult
from utils.helpers import classify_candidate_status, classify_match_score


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
    screening_status: str = "Review Required"
    classification_reason: str = ""
    rubric: List[Dict[str, Any]] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    recommendation: str = ""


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


def _build_rubric(
    req_items: list,
    pref_items: list,
    req_score: float,
    pref_score: Optional[float],
    exp_score: Optional[float],
    exp_alignment: Dict[str, Any],
    proj_score: Optional[float],
    proj_relevance: List[Dict[str, Any]],
    effective_weights: Dict[str, float],
    match_result: SkillMatchResult,
) -> List[Dict[str, Any]]:
    """Build a transparent criterion-by-criterion evaluation rubric."""
    req_matched = [i.skill for i in req_items if i.status == "matched"]
    req_partial = [i.skill for i in req_items if i.status == "partial"]
    req_missing = [i.skill for i in req_items if i.status == "missing"]
    rubric: List[Dict[str, Any]] = [
        {
            "criterion": "Required Skills",
            "weight": f"{effective_weights.get('required_skills', 0) * 100:.0f}%",
            "score": f"{req_score:.1f}%",
            "evidence": (
                f"Matched: {', '.join(req_matched[:6]) or 'None'}"
                + (f" | Partial: {', '.join(req_partial[:4])}" if req_partial else "")
            ),
            "explanation": (
                f"{len(req_matched)}/{len(req_items)} required skills fully evidenced, "
                f"{len(req_partial)} partial, {len(req_missing)} missing."
                if req_items
                else "No explicit required skills parsed from JD."
            ),
        }
    ]

    if pref_score is not None:
        pref_matched = [i.skill for i in pref_items if i.status == "matched"]
        pref_partial = [i.skill for i in pref_items if i.status == "partial"]
        rubric.append(
            {
                "criterion": "Preferred Skills",
                "weight": f"{effective_weights.get('preferred_skills', 0) * 100:.0f}%",
                "score": f"{pref_score:.1f}%",
                "evidence": (
                    f"Matched: {', '.join(pref_matched[:5]) or 'None'}"
                    + (f" | Partial: {', '.join(pref_partial[:3])}" if pref_partial else "")
                ),
                "explanation": f"{len(pref_matched)}/{len(pref_items)} preferred skills evidenced.",
            }
        )
    else:
        rubric.append(
            {
                "criterion": "Preferred Skills",
                "weight": "0% (Omitted)",
                "score": "N/A",
                "evidence": "Not specified in JD",
                "explanation": "Excluded and weight renormalized across remaining criteria.",
            }
        )

    if exp_score is not None:
        rubric.append(
            {
                "criterion": "Experience Alignment",
                "weight": f"{effective_weights.get('experience', 0) * 100:.0f}%",
                "score": f"{exp_score:.1f}%",
                "evidence": f"Required: {exp_alignment.get('required_years')} | Candidate: {exp_alignment.get('candidate_years')}",
                "explanation": exp_alignment.get("uncertainty") or "Meets or exceeds stated experience requirement.",
            }
        )
    else:
        rubric.append(
            {
                "criterion": "Experience Alignment",
                "weight": "0% (Omitted)",
                "score": "N/A",
                "evidence": exp_alignment.get("candidate_years", "Not specified in JD"),
                "explanation": exp_alignment.get("uncertainty", "Not specified in JD; weight renormalized."),
            }
        )

    if proj_score is not None:
        proj_names = [p["project_name"] for p in proj_relevance[:3]]
        rubric.append(
            {
                "criterion": "Project Relevance",
                "weight": f"{effective_weights.get('project_alignment', 0) * 100:.0f}%",
                "score": f"{proj_score:.1f}%",
                "evidence": f"Projects: {', '.join(proj_names)}" if proj_names else "Evaluated from work experience section",
                "explanation": (
                    f"Evaluated {len(proj_relevance)} project(s) against JD stack and responsibilities."
                    if proj_relevance
                    else "No dedicated Projects section found; scored from experience context."
                ),
            }
        )
    else:
        rubric.append(
            {
                "criterion": "Project Relevance",
                "weight": "0% (Omitted)",
                "score": "N/A",
                "evidence": "Not applicable",
                "explanation": "No project or responsibility signals in JD; weight renormalized.",
            }
        )

    return rubric


def calculate_match_score(
    resume: ParsedResume,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    weights: Optional[Dict[str, int]] = None,
    thresholds: Optional[Dict[str, int]] = None,
) -> ScoreBreakdown:
    """Compute transparent, reproducible weighted match score with automatic renormalization for omitted JD categories."""
    cfg_weights = dict(weights or DEFAULT_WEIGHTS)
    cfg_thresholds = dict(thresholds or DEFAULT_THRESHOLDS)
    shortlist_min = float(cfg_thresholds.get("shortlist_min", 75))
    review_min = float(cfg_thresholds.get("review_min", 50))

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
    screening_status = classify_candidate_status(overall, shortlist_min=shortlist_min, review_min=review_min)

    if screening_status == "Shortlisted":
        classification_reason = (
            f"Overall score {overall:.1f}% meets or exceeds the Shortlisted threshold ({shortlist_min:.0f}%)."
        )
        recommendation = "Proceed to technical screening call; validate project depth and any minor skill gaps."
    elif screening_status == "Review Required":
        classification_reason = (
            f"Overall score {overall:.1f}% falls in the Review Required band ({review_min:.0f}%–{shortlist_min - 1:.0f}%)."
        )
        recommendation = "Manual recruiter review recommended; use the 3 tailored screening questions to probe partial/missing skills."
    else:
        classification_reason = (
            f"Overall score {overall:.1f}% is below the Review Required threshold ({review_min:.0f}%)."
        )
        recommendation = "Does not meet minimum role requirements; hold or reject unless transferable experience warrants an override."

    strengths: List[str] = []
    if match_result.matched:
        strengths.append(
            f"Strong verified evidence for {len(match_result.matched)} skill(s): "
            + ", ".join(m.skill for m in match_result.matched[:6])
        )
    if exp_score is not None and exp_score >= 80:
        strengths.append(f"Experience alignment ({exp_score:.0f}%) meets JD expectations.")
    if proj_score is not None and proj_score >= 70 and proj_relevance:
        strengths.append(f"Relevant hands-on project work ({proj_relevance[0]['project_name']}).")
    if not strengths:
        strengths.append("Resume parsed cleanly; limited direct overlap with core JD requirements.")

    gaps: List[str] = []
    req_missing = [m.skill for m in match_result.missing if m.requirement_type == "Required"]
    if req_missing:
        gaps.append(f"Missing required skill(s): {', '.join(req_missing[:6])}")
    if match_result.partial:
        gaps.append(
            f"Skills listed without hands-on project/work evidence: {', '.join(p.skill for p in match_result.partial[:5])}"
        )
    if exp_alignment.get("uncertainty"):
        gaps.append(exp_alignment["uncertainty"])
    if not gaps:
        gaps.append("No major skill or experience gaps identified against the JD.")

    rubric = _build_rubric(
        req_items,
        pref_items,
        req_score,
        pref_score,
        exp_score,
        exp_alignment,
        proj_score,
        proj_relevance,
        effective_weights,
        match_result,
    )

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
        screening_status=screening_status,
        classification_reason=classification_reason,
        rubric=rubric,
        strengths=strengths,
        gaps=gaps,
        recommendation=recommendation,
    )


def _fit_level_for_score(val: float) -> str:
    if val >= 75.0:
        return "Strong Fit"
    if val >= 50.0:
        return "Moderate Fit"
    return "Weak Fit"


def build_ten_rubrics_fallback(
    resume: ParsedResume,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    score: ScoreBreakdown,
    credibility: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build a deterministic 10-rubric fit breakdown when OpenAI is unavailable."""
    req_score = float(score.required_score or 0.0)
    pref_score = float(score.preferred_score if score.preferred_score is not None else score.overall_score)
    exp_score = float(score.experience_score if score.experience_score is not None else score.overall_score)
    proj_score = float(score.project_score if score.project_score is not None else score.overall_score)

    matched_names = [m.skill for m in match_result.matched]
    partial_names = [p.skill for p in match_result.partial]
    missing_names = [m.skill for m in match_result.missing]

    ev_strength = credibility.get("evidence_strength", "Moderate Evidence")
    cred_score = 85.0 if ev_strength == "Strong Evidence" else (65.0 if ev_strength == "Moderate Evidence" else 40.0)

    has_arch_signals = any(
        kw in resume.normalized_text.lower()
        for kw in ("architecture", "system design", "microservices", "scalable", "distributed", "api", "database")
    )
    arch_score = min(100.0, round(req_score * 0.7 + (25.0 if has_arch_signals else 10.0), 1))

    has_problem_signals = any(
        kw in resume.normalized_text.lower()
        for kw in ("optimized", "reduced", "improved", "latency", "algorithm", "debug", "designed", "solved")
    )
    prob_score = min(100.0, round(score.overall_score * 0.7 + (25.0 if has_problem_signals else 10.0), 1))

    domain_score = round((req_score * 0.6 + proj_score * 0.4), 1)
    clarity_score = 85.0 if len(resume.sections) >= 3 and len(resume.normalized_text) > 400 else 65.0

    rows = [
        (
            "Core Technical Skills Match",
            req_score,
            f"Matched {len(matched_names)} skill(s): {', '.join(matched_names[:5]) or 'None'}.",
        ),
        (
            "Required Tools & Frameworks Fit",
            req_score,
            f"Missing: {', '.join(missing_names[:4]) or 'None'}.",
        ),
        (
            "Preferred & Bonus Skills Fit",
            pref_score,
            f"Preferred score {pref_score:.0f}% based on JD bonus skills.",
        ),
        (
            "Years & Depth of Experience",
            exp_score,
            score.experience_alignment.get("uncertainty") or f"Candidate: {score.experience_alignment.get('candidate_years', 'N/A')}",
        ),
        (
            "Project & Production Impact",
            proj_score,
            f"Evaluated {len(score.project_relevance)} project(s) against JD stack.",
        ),
        (
            "System Design & Architecture",
            arch_score,
            "Architecture/system design signals detected in resume." if has_arch_signals else "Limited explicit system design signals.",
        ),
        (
            "Problem Solving & Analytical Depth",
            prob_score,
            "Quantitative optimization/problem-solving outcomes found." if has_problem_signals else "Add measurable problem-solving outcomes.",
        ),
        (
            "Domain & Role Relevance",
            domain_score,
            f"Alignment with target role: {jd.job_title}.",
        ),
        (
            "Resume Evidence & Credibility",
            cred_score,
            f"Evidence strength: {ev_strength}. Partial/unverified: {', '.join(partial_names[:3]) or 'None'}.",
        ),
        (
            "Communication & Clarity",
            clarity_score,
            f"Resume structure covers {len(resume.sections)} standard section(s).",
        ),
    ]

    return [
        {
            "criterion": name,
            "weight": "10%",
            "score": f"{round(val, 1):.1f}%",
            "score_num": round(val, 1),
            "fit_level": _fit_level_for_score(val),
            "evidence": note,
            "explanation": note,
        }
        for name, val, note in rows
    ]


def build_hire_decision_fallback(score: ScoreBreakdown, match_result: SkillMatchResult) -> tuple[str, str]:
    """Return deterministic (hire_decision, hire_feedback) when OpenAI is unavailable."""
    missing_req = [m.skill for m in match_result.missing if m.requirement_type == "Required"]
    missing_all = [m.skill for m in match_result.missing]
    if score.overall_score >= 75.0 and len(missing_req) <= 1:
        decision = "Hire"
        feedback = (
            f"Hire Recommended ({score.overall_score:.1f}% fit): Strong alignment with core requirements. "
            + (f"Minor gaps to probe: {', '.join(missing_all[:4])}." if missing_all else "No critical missing skills.")
        )
    else:
        decision = "No Hire"
        feedback = (
            f"No Hire ({score.overall_score:.1f}% fit): Below target fit threshold or missing key requirements. "
            + (f"Missing skills: {', '.join(missing_all[:6])}." if missing_all else "Insufficient depth across rubrics.")
        )
    return decision, feedback
