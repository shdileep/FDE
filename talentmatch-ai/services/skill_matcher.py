import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from rapidfuzz import fuzz

from services.resume_parser import ParsedResume
from services.skill_extractor import (
    SKILL_SYNONYMS,
    are_non_equivalent,
    canonicalize_skill,
    deduplicate_skills,
    find_skill_mentions_in_text,
)
from utils.text_normalizer import normalize_skill_token, split_into_sentences


@dataclass
class SkillMatchItem:
    skill: str
    canonical_skill: str
    requirement_type: str  # "Required" or "Preferred"
    status: str            # "matched", "partial", "missing"
    match_type: str        # "Exact", "Synonym", "Partial", "None"
    evidence_snippet: str
    source_section: str
    missing_detail: str = ""
    reason: str = ""


@dataclass
class SkillMatchResult:
    matched: List[SkillMatchItem] = field(default_factory=list)
    partial: List[SkillMatchItem] = field(default_factory=list)
    missing: List[SkillMatchItem] = field(default_factory=list)


def _find_evidence_in_sections(
    skill: str,
    resume: ParsedResume,
) -> tuple[str, str, str]:
    """
    Search resume sections for concrete evidence of a skill.
    Returns (match_type, snippet, source_section).
    match_type is one of: 'Exact', 'Synonym', 'Partial', 'None'.
    """
    canonical = canonicalize_skill(skill)
    norm_req = normalize_skill_token(skill)
    aliases = SKILL_SYNONYMS.get(canonical, [norm_req])
    if norm_req not in [normalize_skill_token(a) for a in aliases]:
        aliases = [norm_req] + list(aliases)

    # Search priority: experience/projects first (strong evidence), then summary/certifications/education/header, then skills-only
    section_order = [
        ("Experience", resume.sections.get("experience", "")),
        ("Projects", resume.sections.get("projects", "")),
        ("Summary", resume.sections.get("summary", "")),
        ("Certifications", resume.sections.get("certifications", "")),
        ("Education", resume.sections.get("education", "")),
        ("Header", resume.sections.get("header", "")),
        ("Skills", resume.sections.get("skills", "")),
    ]

    found_in_skills_only = None
    for sec_name, sec_text in section_order:
        if not sec_text:
            continue
        for snippet in split_into_sentences(sec_text):
            low = snippet.lower()
            for idx, alias in enumerate(aliases):
                escaped = re.escape(alias.lower())
                pattern = rf"(?<![a-z0-9_+#]){escaped}(?![a-z0-9_+#])"
                if re.search(pattern, low):
                    m_type = "Exact" if normalize_skill_token(alias) == norm_req else "Synonym"
                    if sec_name == "Skills":
                        found_in_skills_only = (m_type, snippet, sec_name)
                        break
                    return m_type, snippet, sec_name

    # If mentioned ONLY in Skills section with no supporting project/work bullet, mark as Partial
    if found_in_skills_only is not None:
        _, snippet, sec_name = found_in_skills_only
        return "Partial", snippet, sec_name

    # Controlled fuzzy check against extracted resume skills (never cross non-equivalent groups)
    resume_skills = find_skill_mentions_in_text(resume.normalized_text)
    for r_skill in resume_skills:
        if are_non_equivalent(skill, r_skill):
            continue
        ratio = fuzz.token_sort_ratio(norm_req, normalize_skill_token(r_skill))
        if ratio >= 88:
            return "Partial", f"Related skill '{r_skill}' found in resume.", "Skills"

    return "None", "", ""


def match_skills(
    resume: ParsedResume,
    required_skills: List[str],
    preferred_skills: List[str],
) -> SkillMatchResult:
    """Deterministically match JD required and preferred skills against resume evidence without double-counting."""
    req_clean = deduplicate_skills(required_skills)
    req_keys = {normalize_skill_token(canonicalize_skill(s)) for s in req_clean}
    pref_clean = [
        s for s in deduplicate_skills(preferred_skills)
        if normalize_skill_token(canonicalize_skill(s)) not in req_keys
    ]

    result = SkillMatchResult()

    for req_type, skill_list in [("Required", req_clean), ("Preferred", pref_clean)]:
        for skill in skill_list:
            canonical = canonicalize_skill(skill)
            m_type, snippet, section = _find_evidence_in_sections(skill, resume)

            if m_type in ("Exact", "Synonym"):
                result.matched.append(
                    SkillMatchItem(
                        skill=skill,
                        canonical_skill=canonical,
                        requirement_type=req_type,
                        status="matched",
                        match_type=m_type,
                        evidence_snippet=snippet[:240],
                        source_section=section,
                        reason=f"Verified {m_type.lower()} match found in {section}.",
                    )
                )
            elif m_type == "Partial":
                result.partial.append(
                    SkillMatchItem(
                        skill=skill,
                        canonical_skill=canonical,
                        requirement_type=req_type,
                        status="partial",
                        match_type="Partial",
                        evidence_snippet=snippet[:240],
                        source_section=section,
                        missing_detail=f"Listed in {section}, but no concrete project or production work example found.",
                        reason="Keyword present without hands-on implementation evidence.",
                    )
                )
            else:
                result.missing.append(
                    SkillMatchItem(
                        skill=skill,
                        canonical_skill=canonical,
                        requirement_type=req_type,
                        status="missing",
                        match_type="None",
                        evidence_snippet="",
                        source_section="",
                        missing_detail=f"No supporting evidence for {skill} found in the resume.",
                        reason=f"{req_type} requirement in JD with no resume evidence.",
                    )
                )

    return result
