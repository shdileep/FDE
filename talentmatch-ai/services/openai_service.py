import json
import time
from typing import Any, Dict, List, Optional

from openai import APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, OpenAI, RateLimitError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from config import get_openai_key, get_openai_model, is_openai_configured
from services.jd_parser import ParsedJD
from services.resume_parser import ParsedResume
from services.scoring_engine import ScoreBreakdown
from services.skill_matcher import SkillMatchResult

TEN_RUBRIC_NAMES = [
    "Core Technical Skills Match",
    "Required Tools & Frameworks Fit",
    "Preferred & Bonus Skills Fit",
    "Years & Depth of Experience",
    "Project & Production Impact",
    "System Design & Architecture",
    "Problem Solving & Analytical Depth",
    "Domain & Role Relevance",
    "Resume Evidence & Credibility",
    "Communication & Clarity",
]


class ScreeningQuestionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(..., min_length=10)
    skill_or_claim: str = Field(..., min_length=1)
    why_it_matters: str = Field(..., min_length=5)
    strong_answer_demonstrates: List[str] = Field(..., min_length=1)
    follow_up_question: str = Field(..., min_length=5)


class RubricCriterionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric_name: str = Field(..., min_length=2)
    score_percentage: int = Field(..., ge=0, le=100)
    fit_level: str = Field(..., min_length=3)
    feedback: str = Field(..., min_length=5)


class AIReasoningSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alignment_explanation: str = Field(..., min_length=10)
    hire_decision: str = Field(..., min_length=4)
    hire_feedback: str = Field(..., min_length=10)
    ten_rubrics: List[RubricCriterionSchema] = Field(..., min_length=10, max_length=10)
    questions: List[ScreeningQuestionSchema] = Field(..., min_length=3, max_length=3)
    summary_lines: List[str] = Field(..., min_length=5, max_length=5)


def generate_ai_insights(
    resume: ParsedResume,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    score: ScoreBreakdown,
    candidate_name: str,
    max_retries: int = 2,
) -> tuple[Optional[AIReasoningSchema], str, str]:
    """
    Call the official OpenAI Responses API with structured JSON output + Pydantic validation.
    Returns (validated_schema_or_None, mode_label, status_message).
    """
    if not is_openai_configured():
        return None, "rule-based", "OpenAI API key not configured. Using deterministic fallback."

    api_key = get_openai_key()
    model = get_openai_model()
    client = OpenAI(api_key=api_key, timeout=25.0)

    evidence_payload = {
        "candidate_name": candidate_name,
        "target_role": jd.job_title,
        "deterministic_scores": {
            "overall_score": score.overall_score,
            "match_category": score.match_category,
            "required_score": score.required_score,
            "preferred_score": score.preferred_score,
            "experience_score": score.experience_score,
            "project_score": score.project_score,
        },
        "matched_skills": [
            {"skill": m.skill, "evidence": m.evidence_snippet, "section": m.source_section}
            for m in match_result.matched
        ],
        "partial_skills": [
            {"skill": p.skill, "evidence": p.evidence_snippet, "missing_detail": p.missing_detail}
            for p in match_result.partial
        ],
        "missing_skills": [
            {"skill": ms.skill, "type": ms.requirement_type}
            for ms in match_result.missing
        ],
        "projects": resume.projects[:4],
        "resume_excerpt": resume.normalized_text[:3000],
        "jd_excerpt": jd.raw_text[:2000],
    }

    system_prompt = (
        "You are an honest, evidence-first AI recruiting assistant. "
        "Use ONLY the supplied resume evidence, JD requirements, and deterministic scores. "
        "NEVER invent qualifications, project details, technologies, or years of experience. "
        "Do NOT override or alter the deterministic match scores. "
        "Evaluate the candidate across the exact 10 rubrics of fit in `ten_rubrics`: "
        + ", ".join(f"{i+1}) {name}" for i, name in enumerate(TEN_RUBRIC_NAMES))
        + ". For each rubric, provide `rubric_name`, `score_percentage` (0-100), "
        "`fit_level` ('Strong Fit', 'Moderate Fit', or 'Weak Fit'), and concise evidence-grounded `feedback`. "
        "Set `hire_decision` to either 'Hire' or 'No Hire' based on the candidate's overall fit and missing required skills, "
        "and write `hire_feedback` summarizing why Hire or No Hire, explicitly citing missing skills if any. "
        "Generate exactly 3 candidate-specific technical screening L1 questions grounded in missing required skills, "
        "partially matched skills, or project claims needing verification. "
        "Generate a concise 5-line recruiter summary (exact list of 5 strings: "
        "1) Candidate & target role, 2) Match score & category, 3) Strongest matching skills, "
        "4) Key missing/partial requirements, 5) Suggested next screening action). "
        "Return valid JSON matching the exact schema."
    )

    last_error = ""
    for attempt in range(max_retries + 1):
        try:
            response = client.responses.create(
                model=model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(evidence_payload)},
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "talentmatch_reasoning",
                        "strict": True,
                        "schema": AIReasoningSchema.model_json_schema(),
                    }
                },
            )
            raw_output = getattr(response, "output_text", "") or ""
            if not raw_output.strip():
                raise ValueError("Empty response from OpenAI Responses API.")
            parsed = AIReasoningSchema.model_validate_json(raw_output)
            return parsed, "openai", f"AI reasoning generated with {model}."
        except AuthenticationError:
            return None, "rule-based", "Invalid OpenAI API key. Switched to deterministic fallback."
        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            last_error = f"OpenAI transient error: {type(exc).__name__}"
            if attempt < max_retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            return None, "rule-based", f"{last_error}. Switched to deterministic fallback."
        except APIStatusError as exc:
            return None, "rule-based", f"OpenAI API error (status {exc.status_code}). Using deterministic fallback."
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = f"Invalid structured output from model: {exc}"
            if attempt < max_retries:
                continue
            return None, "rule-based", "Malformed AI output. Switched to deterministic fallback."
        except Exception as exc:
            return None, "rule-based", f"AI service unavailable ({type(exc).__name__}). Using deterministic fallback."

    return None, "rule-based", last_error or "Using deterministic fallback."
