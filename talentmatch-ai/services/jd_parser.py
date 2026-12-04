import re
from dataclasses import dataclass, field
from typing import List, Optional

from services.skill_extractor import deduplicate_skills, find_skill_mentions_in_text


@dataclass
class ParsedJD:
    raw_text: str
    job_title: str = "Target Role"
    required_skills: List[str] = field(default_factory=list)
    preferred_skills: List[str] = field(default_factory=list)
    responsibilities: List[str] = field(default_factory=list)
    min_experience_years: Optional[float] = None
    education_req: str = ""
    expects_projects: bool = False


def parse_job_description(jd_text: str, explicit_title: str = "") -> ParsedJD:
    """Parse a job description into mandatory vs preferred skills, experience, and responsibilities."""
    text = (jd_text or "").strip()
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]

    # Determine job title
    job_title = explicit_title.strip()
    if not job_title:
        for ln in lines[:4]:
            m = re.match(r"^(?:job\s+title|role|position)\s*[:\-]\s*(.+)$", ln, re.IGNORECASE)
            if m:
                job_title = m.group(1).strip()
                break
        if not job_title and lines:
            first = lines[0]
            if len(first.split()) <= 8 and not first.endswith("."):
                job_title = first
    if not job_title:
        job_title = "Target Role"

    # Segment JD into required vs preferred vs responsibilities
    required_lines: List[str] = []
    preferred_lines: List[str] = []
    resp_lines: List[str] = []
    current_bucket = "required"

    for ln in lines:
        low = ln.lower()
        if any(k in low for k in ["preferred", "nice to have", "bonus", "plus", "desired"]):
            current_bucket = "preferred"
            preferred_lines.append(ln)
            continue
        if any(k in low for k in ["responsibilities", "what you'll do", "what you will do", "day to day"]):
            current_bucket = "responsibilities"
            continue
        if any(k in low for k in ["required", "requirements", "must have", "qualifications", "minimum qualifications"]):
            current_bucket = "required"
            required_lines.append(ln)
            continue

        if current_bucket == "preferred":
            preferred_lines.append(ln)
        elif current_bucket == "responsibilities":
            resp_lines.append(ln.lstrip("•-* "))
        else:
            required_lines.append(ln)

    req_skills = find_skill_mentions_in_text("\n".join(required_lines))
    pref_skills = find_skill_mentions_in_text("\n".join(preferred_lines))

    # If no explicit required section existed, fall back to full JD skill extraction for required
    if not req_skills and not pref_skills:
        req_skills = find_skill_mentions_in_text(text)

    # Ensure a skill is never both required and preferred
    req_set = {s.lower() for s in req_skills}
    pref_skills = [s for s in pref_skills if s.lower() not in req_set]

    # Minimum experience (only if explicitly stated)
    min_exp: Optional[float] = None
    exp_matches = re.findall(r"(\d+(?:\.\d+)?)\+?\s+years?\s+(?:of\s+)?(?:experience|exp)", text.lower())
    if exp_matches:
        min_exp = min(float(x) for x in exp_matches)

    # Education requirement (only if explicitly stated)
    edu_req = ""
    for ln in lines:
        if any(k in ln.lower() for k in ["bachelor", "master", "b.s.", "m.s.", "b.tech", "degree in", "phd"]):
            edu_req = ln.lstrip("•-* ")
            break

    expects_projects = bool(resp_lines) or any(
        k in text.lower() for k in ["build", "design", "deploy", "architect", "pipeline", "production"]
    )

    return ParsedJD(
        raw_text=text,
        job_title=job_title,
        required_skills=deduplicate_skills(req_skills),
        preferred_skills=deduplicate_skills(pref_skills),
        responsibilities=resp_lines[:8],
        min_experience_years=min_exp,
        education_req=edu_req,
        expects_projects=expects_projects,
    )
