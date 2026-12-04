import re
from collections import Counter
from typing import Any, Dict, List

from services.resume_parser import ParsedResume
from services.skill_extractor import SKILL_SYNONYMS, canonicalize_skill
from services.skill_matcher import SkillMatchResult

_HIGH_IMPACT_CLAIM_WORDS = (
    "scalable",
    "enterprise",
    "architected",
    "led",
    "spearheaded",
    "millions",
    "billions",
    "high-traffic",
    "production-grade",
    "end-to-end",
    "zero-downtime",
    "optimized",
)

_METRIC_PATTERN = re.compile(
    r"(?:\d+(?:\.\d+)?\s*%|\$\s*\d+|\d+(?:\.\d+)?\s*[xX]\b|\b\d+(?:,\d{3})+\b|\b\d+\s*(?:ms|s|sec|seconds|minutes|hours|days|users|requests|rps|qps|k|m|gb|tb)\b)",
    re.IGNORECASE,
)


def _count_skill_occurrences(text: str, skill: str) -> int:
    """Count exact/alias occurrences of a skill across the full resume text."""
    canonical = canonicalize_skill(skill)
    aliases = SKILL_SYNONYMS.get(canonical, [skill.lower()])
    low = text.lower()
    total = 0
    for alias in aliases:
        escaped = re.escape(alias.lower())
        pattern = rf"(?<![a-z0-9_+#]){escaped}(?![a-z0-9_+#])"
        total += len(re.findall(pattern, low))
    return total


def _find_duplicate_phrases(text: str) -> List[Dict[str, Any]]:
    """Detect repeated bullet lines or 4-word phrases that appear multiple times."""
    lines = [
        re.sub(r"\s+", " ", ln.strip("•-* \t")).lower()
        for ln in text.split("\n")
        if len(ln.strip("•-* \t").split()) >= 4
    ]
    line_counts = Counter(lines)
    duplicates: List[Dict[str, Any]] = []
    for phrase, count in line_counts.items():
        if count >= 2:
            duplicates.append({"phrase": phrase[:120], "count": count})
    return duplicates[:5]


def analyze_resume_evidence(
    resume: ParsedResume,
    match_result: SkillMatchResult,
) -> Dict[str, Any]:
    """
    Evaluate evidence strength across the resume without making character judgments
    or fabricating credibility percentages.
    """
    supported_skills: List[str] = []
    for item in match_result.matched:
        if item.source_section in ("Experience", "Projects"):
            supported_skills.append(item.skill)

    skills_only_mentions: List[str] = [
        item.skill
        for item in match_result.partial
        if item.source_section == "Skills"
    ]

    # Check for repeated keywords without supporting Experience/Projects evidence
    repeated_keywords: List[Dict[str, Any]] = []
    seen_skills = set()
    for item in match_result.matched + match_result.partial:
        if item.skill in seen_skills:
            continue
        seen_skills.add(item.skill)
        occ = _count_skill_occurrences(resume.normalized_text, item.skill)
        has_work_evidence = item.source_section in ("Experience", "Projects")
        if (occ >= 3 and not has_work_evidence) or occ >= 6:
            repeated_keywords.append(
                {
                    "skill": item.skill,
                    "occurrences": occ,
                    "has_work_evidence": has_work_evidence,
                    "note": (
                        f"Mentioned {occ} times without Experience/Projects implementation evidence."
                        if not has_work_evidence
                        else f"Mentioned {occ} times across resume; verify depth beyond keyword frequency."
                    ),
                }
            )

    duplicate_phrases = _find_duplicate_phrases(resume.normalized_text)

    # Project claims requiring verification
    claims_to_verify: List[Dict[str, str]] = []
    matched_terms = {m.canonical_skill.lower() for m in match_result.matched}
    for proj in resume.projects[:6]:
        combined = f"{proj.get('name', '')} {proj.get('description', '')}".strip()
        low = combined.lower()
        has_broad_claim = any(w in low for w in _HIGH_IMPACT_CLAIM_WORDS)
        has_metric = bool(_METRIC_PATTERN.search(combined))
        has_matched_tech = any(t in low for t in matched_terms)
        if has_broad_claim and (not has_metric or not has_matched_tech):
            reasons = []
            if not has_metric:
                reasons.append("no measurable outcome/metric cited")
            if not has_matched_tech:
                reasons.append("no matched JD technology detailed in description")
            claims_to_verify.append(
                {
                    "project": proj.get("name", "Project"),
                    "claim_excerpt": combined[:180],
                    "verification_note": f"High-impact claim with {', '.join(reasons)}; probe architecture and ownership.",
                }
            )

    # Missing measurable outcomes in Experience and Projects
    exp_text = resume.sections.get("experience", "")
    proj_text = resume.sections.get("projects", "")
    missing_outcomes: List[str] = []
    if exp_text and not _METRIC_PATTERN.search(exp_text):
        missing_outcomes.append("Work Experience section contains no quantifiable metrics (%, latency, scale, or impact numbers).")
    if proj_text and not _METRIC_PATTERN.search(proj_text):
        missing_outcomes.append("Projects section contains no measurable outcomes or performance benchmarks.")
    if not exp_text and not proj_text:
        missing_outcomes.append("No dedicated Work Experience or Projects section found to verify hands-on outcomes.")

    # Evidence strength label (qualitative only — never a fabricated percentage)
    if len(supported_skills) >= 3 and not claims_to_verify and not missing_outcomes and not repeated_keywords:
        evidence_strength = "Strong Evidence"
    elif supported_skills or (not skills_only_mentions and not claims_to_verify):
        evidence_strength = "Moderate Evidence"
    else:
        evidence_strength = "Needs Verification"

    notes: List[str] = []
    if supported_skills:
        notes.append(f"{len(supported_skills)} skill(s) directly evidenced in Experience/Projects.")
    if skills_only_mentions:
        notes.append(f"{len(skills_only_mentions)} skill(s) listed only in the Skills section without work/project context.")
    if repeated_keywords:
        notes.append(f"{len(repeated_keywords)} keyword(s) repeated frequently without proportional project evidence.")
    if duplicate_phrases:
        notes.append(f"{len(duplicate_phrases)} repeated phrase(s) detected in resume text.")
    if claims_to_verify:
        notes.append(f"{len(claims_to_verify)} project claim(s) would benefit from technical verification.")

    return {
        "evidence_strength": evidence_strength,
        "supported_skills": supported_skills,
        "skills_only_mentions": skills_only_mentions,
        "repeated_keywords": repeated_keywords,
        "duplicate_phrases": duplicate_phrases,
        "claims_to_verify": claims_to_verify,
        "missing_outcomes": missing_outcomes,
        "notes": notes,
    }
