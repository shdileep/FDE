from typing import Any, Dict, List, Optional

from services.jd_parser import ParsedJD
from services.openai_service import AIReasoningSchema
from services.resume_parser import ParsedResume
from services.skill_matcher import SkillMatchResult


def build_screening_questions(
    resume: ParsedResume,
    jd: ParsedJD,
    match_result: SkillMatchResult,
    ai_result: Optional[AIReasoningSchema] = None,
) -> List[Dict[str, Any]]:
    """Return exactly 3 candidate-specific screening questions (OpenAI or clearly labeled rule-based fallback)."""
    if ai_result and len(ai_result.questions) == 3:
        return [
            {
                "question": q.question,
                "skill_or_claim": q.skill_or_claim,
                "why_it_matters": q.why_it_matters,
                "strong_answer_demonstrates": q.strong_answer_demonstrates,
                "follow_up_question": q.follow_up_question,
                "source": "AI-generated",
            }
            for q in ai_result.questions
        ]

    questions: List[Dict[str, Any]] = []

    # 1. Missing required skills first
    for item in match_result.missing:
        if len(questions) >= 3:
            break
        if item.requirement_type == "Required":
            questions.append(
                {
                    "question": (
                        f"The {jd.job_title} role requires {item.skill}, which wasn't explicitly detailed in your resume. "
                        f"Could you share any hands-on experience you have with {item.skill}, or walk through how you would approach a production task using it?"
                    ),
                    "skill_or_claim": f"{item.skill} (Missing Required Skill)",
                    "why_it_matters": f"{item.skill} is listed as a core requirement for {jd.job_title}.",
                    "strong_answer_demonstrates": [
                        f"Practical understanding of {item.skill} fundamentals",
                        "Concrete implementation trade-offs or transferable architecture experience",
                        "Honest clarity on hands-on depth",
                    ],
                    "follow_up_question": f"What edge cases or failure modes would you watch for when using {item.skill} in production?",
                    "source": "Rule-based fallback",
                }
            )

    # 2. Partially matched skills
    for item in match_result.partial:
        if len(questions) >= 3:
            break
        questions.append(
            {
                "question": (
                    f"Your resume lists {item.skill}, though it doesn't show a concrete project outcome with it. "
                    f"Can you walk me through a specific system or deliverable where you applied {item.skill} end-to-end?"
                ),
                "skill_or_claim": f"{item.skill} (Partial Match — Needs Depth Verification)",
                "why_it_matters": "Verifies whether keyword-listed familiarity translates into production readiness.",
                "strong_answer_demonstrates": [
                    "Specific architecture or workflow owned by the candidate",
                    "Measurable outcome or debugging example",
                    "Clear ownership vs. team contribution",
                ],
                "follow_up_question": f"What was the hardest bug or bottleneck you solved using {item.skill}?",
                "source": "Rule-based fallback",
            }
        )

    # 3. Project claims needing verification
    for proj in resume.projects:
        if len(questions) >= 3:
            break
        questions.append(
            {
                "question": (
                    f"Regarding your project '{proj['name']}', can you walk through the core architecture, "
                    "your direct technical contributions, and how you validated reliability?"
                ),
                "skill_or_claim": f"Project Claim: {proj['name']}",
                "why_it_matters": "Validates depth of execution and individual ownership on claimed project work.",
                "strong_answer_demonstrates": [
                    "Clear system design rationale",
                    "Testing, validation, and error-handling strategy",
                    "Honest explanation of limitations and next steps",
                ],
                "follow_up_question": "If you rebuilt this project for 10x traffic or stricter SLAs, what would you change first?",
                "source": "Rule-based fallback",
            }
        )

    # 4. Fallback padding if resume/JD had fewer than 3 gap/project items
    matched_skills = [m.skill for m in match_result.matched]
    while len(questions) < 3:
        idx = len(questions)
        focus_skill = matched_skills[idx % len(matched_skills)] if matched_skills else jd.job_title
        questions.append(
            {
                "question": (
                    f"For {focus_skill} in the context of {jd.job_title}, tell me about a complex problem you solved "
                    "and how you verified your solution worked under real-world constraints."
                ),
                "skill_or_claim": f"{focus_skill} (Verification)",
                "why_it_matters": f"Assesses practical problem-solving depth relevant to {jd.job_title}.",
                "strong_answer_demonstrates": [
                    "Structured problem decomposition",
                    "Concrete technical decisions and validation",
                ],
                "follow_up_question": "What metrics or tests did you use to confirm success?",
                "source": "Rule-based fallback",
            }
        )

    return questions[:3]
