import re


def sanitize_filename(name: str) -> str:
    """Convert candidate/role strings into safe export filenames."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (name or "Candidate").strip())
    return cleaned.strip("_") or "Candidate"


def format_file_size(num_bytes: int) -> str:
    """Human-readable file size."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def classify_match_score(score: float) -> str:
    """Map numeric match score to recruiter match tier."""
    if score >= 80:
        return "Strong Match"
    if score >= 60:
        return "Moderate Match"
    return "Low Match"


def classify_candidate_status(
    score: float,
    shortlist_min: float = 75.0,
    review_min: float = 50.0,
) -> str:
    """Map numeric match score to screening workflow status."""
    if score >= shortlist_min:
        return "Shortlisted"
    if score >= review_min:
        return "Review Required"
    return "Rejected"
