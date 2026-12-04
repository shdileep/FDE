import re


def normalize_whitespace(text: str) -> str:
    """Normalize line endings, tabs, and excessive blank lines while preserving section structure."""
    if not text:
        return ""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    cleaned = re.sub(r"[\u200b-\u200d\ufeff]", "", cleaned)
    cleaned = re.sub(r"[ ]{2,}", " ", cleaned)
    lines = [line.strip() for line in cleaned.split("\n")]
    normalized_lines = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1:
                normalized_lines.append("")
        else:
            blank_run = 0
            normalized_lines.append(line)
    return "\n".join(normalized_lines).strip()


def normalize_skill_token(skill: str) -> str:
    """Normalize a skill string for comparison without collapsing distinct technologies."""
    if not skill:
        return ""
    s = skill.strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = s.strip(".,;:|/()[]{}")
    return s


def split_into_sentences(text: str) -> list[str]:
    """Split text into clean, readable evidence snippets."""
    if not text:
        return []
    lines = [ln.strip("•-* \t") for ln in text.split("\n") if ln.strip()]
    snippets: list[str] = []
    for line in lines:
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        for part in parts:
            p = part.strip()
            if p:
                snippets.append(p)
    return snippets
