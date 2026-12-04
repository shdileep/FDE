from typing import Dict, Tuple

from config import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, MIN_JD_CHARS, MIN_RESUME_CHARS

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".text"}
BINARY_EXTENSIONS = {".exe", ".dll", ".zip", ".tar", ".gz", ".png", ".jpg", ".jpeg", ".gif", ".mp3", ".mp4", ".bin"}


def validate_uploaded_file(filename: str, raw_bytes: bytes) -> Tuple[bool, str]:
    """Validate uploaded resume file extension, emptiness, and size limit."""
    if not filename:
        return False, "No file selected. Please upload a PDF or TXT resume."
    lower = filename.lower()
    if any(lower.endswith(ext) for ext in BINARY_EXTENSIONS):
        return False, f"Unsupported binary format for '{filename}'. Please upload a PDF or text-based resume."
    if not raw_bytes or len(raw_bytes) == 0:
        return False, f"The uploaded file '{filename}' is empty (0 bytes)."
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        return False, f"File '{filename}' exceeds the {MAX_UPLOAD_MB} MB upload limit."
    return True, ""


def validate_resume_text(text: str) -> Tuple[bool, str]:
    """Ensure extracted resume text is non-empty and meaningful."""
    if not text or not text.strip():
        return False, "No readable text was found in the resume."
    if len(text.strip()) < MIN_RESUME_CHARS:
        return (
            False,
            f"Extracted resume text is too short ({len(text.strip())} characters). "
            "Please provide a complete resume in text-based PDF or TXT format.",
        )
    return True, ""


def validate_jd_text(jd_text: str) -> Tuple[bool, str]:
    """Ensure job description contains meaningful content."""
    if not jd_text or not jd_text.strip():
        return False, "Job description cannot be empty. Paste a role description to continue."
    cleaned = jd_text.strip()
    if len(cleaned) < MIN_JD_CHARS or len(cleaned.split()) < 6:
        return False, "Job description is too short. Please paste the full role requirements."
    return True, ""


def validate_scoring_weights(weights: Dict[str, int]) -> Tuple[bool, str]:
    """Validate that scoring weights are non-negative and sum to 100."""
    required_keys = {"required_skills", "preferred_skills", "experience", "project_alignment"}
    if set(weights.keys()) != required_keys:
        return False, "Missing one or more scoring weight categories."
    if any(v < 0 for v in weights.values()):
        return False, "Scoring weights cannot be negative."
    total = sum(weights.values())
    if total != 100:
        return False, f"Scoring weights must add up to 100% (currently {total}%)."
    return True, ""
