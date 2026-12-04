import hashlib
import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # PyMuPDF

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

from config import MIN_RESUME_CHARS
from services.skill_extractor import find_skill_mentions_in_text
from utils.text_normalizer import normalize_whitespace
from utils.validators import validate_resume_text, validate_uploaded_file

SECTION_HEADERS = {
    "skills": ["skills", "technical skills", "core competencies", "technologies", "tech stack", "tools"],
    "experience": ["experience", "work experience", "professional experience", "employment", "career history"],
    "projects": ["projects", "key projects", "personal projects", "academic projects", "selected projects"],
    "education": ["education", "academic background", "qualifications"],
    "certifications": ["certifications", "licenses", "certificates", "awards"],
    "summary": ["summary", "profile", "objective", "about"],
}


@dataclass
class ParsedResume:
    raw_text: str
    normalized_text: str
    candidate_name: str = ""
    email: str = ""
    phone: str = ""
    sections: Dict[str, str] = field(default_factory=dict)
    projects: List[Dict[str, str]] = field(default_factory=list)
    skills: List[str] = field(default_factory=list)
    education_summary: str = ""
    explicit_years_experience: Optional[float] = None
    page_count: int = 1
    extraction_method: str = "txt"
    resume_hash: str = ""


class ResumeParseError(Exception):
    """Actionable error raised when a resume file cannot be parsed."""


def extract_text_from_pdf(raw_bytes: bytes) -> tuple[str, int, str]:
    """Extract text page-by-page using PyMuPDF, falling back to pdfplumber if needed."""
    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise ResumeParseError(
            "Malformed or corrupted PDF file. Please upload a valid PDF or TXT resume."
        ) from exc

    try:
        if doc.is_encrypted:
            raise ResumeParseError(
                "This PDF is password-protected/encrypted. Please upload an unencrypted PDF or TXT resume."
            )
        page_count = len(doc)
        if page_count == 0:
            raise ResumeParseError("This PDF has 0 pages.")

        pages_text: List[str] = []
        for page in doc:
            pages_text.append(page.get_text("text") or "")
        combined = "\n".join(pages_text).strip()
        method = "pymupdf"
    finally:
        doc.close()

    if len(combined) < MIN_RESUME_CHARS and pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
                plumber_pages = [(p.extract_text() or "") for p in pdf.pages]
                plumber_text = "\n".join(plumber_pages).strip()
                if len(plumber_text) > len(combined):
                    combined = plumber_text
                    method = "pdfplumber"
        except Exception:
            pass

    if len(combined.strip()) < MIN_RESUME_CHARS:
        raise ResumeParseError(
            "Little or no selectable text was found in this PDF (it appears to be a scanned/image-only PDF). "
            "OCR is not enabled in this MVP—please upload a text-based PDF or a .txt file."
        )

    return combined, page_count, method


def extract_text_from_txt(raw_bytes: bytes) -> str:
    """Decode text resume bytes safely across UTF-8 and common fallback encodings."""
    if b"\x00" in raw_bytes[:2048]:
        raise ResumeParseError("Binary or unreadable file content detected. Please upload a PDF or text-based resume.")
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            if text.strip():
                return text
        except UnicodeDecodeError:
            continue
    raise ResumeParseError("Could not decode text file. Please save the resume as UTF-8 text or PDF.")


def _split_sections(normalized_text: str) -> Dict[str, str]:
    """Segment resume lines into canonical sections while keeping full_text intact."""
    sections: Dict[str, List[str]] = {"header": []}
    current_section = "header"

    for line in normalized_text.split("\n"):
        stripped = line.strip()
        lower_clean = re.sub(r"[:\-–—_]+$", "", stripped).strip().lower()
        matched_section = None
        if len(stripped.split()) <= 5:
            for sec_key, aliases in SECTION_HEADERS.items():
                if lower_clean in aliases:
                    matched_section = sec_key
                    break
        if matched_section:
            current_section = matched_section
            sections.setdefault(current_section, [])
        else:
            sections.setdefault(current_section, []).append(stripped)

    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def _extract_contact_and_name(normalized_text: str) -> tuple[str, str, str]:
    """Extract candidate name, email, and phone from resume header lines."""
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", normalized_text)
    email = email_match.group(0) if email_match else ""

    phone_match = re.search(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}", normalized_text)
    phone = phone_match.group(0).strip() if phone_match else ""

    name = ""
    for line in normalized_text.split("\n")[:6]:
        candidate = line.strip()
        if not candidate:
            continue
        if "@" in candidate or "http" in candidate.lower() or any(ch.isdigit() for ch in candidate):
            continue
        if len(candidate.split()) in (2, 3, 4) and len(candidate) <= 45:
            name = candidate
            break
    return name, email, phone


def _extract_projects(sections: Dict[str, str]) -> List[Dict[str, str]]:
    """Extract project blocks from the projects section without fabricating entries."""
    proj_text = sections.get("projects", "")
    if not proj_text:
        return []
    blocks = [b.strip() for b in re.split(r"\n{2,}", proj_text) if b.strip()]
    if len(blocks) == 1 and "\n" in blocks[0]:
        lines = [ln.strip() for ln in blocks[0].split("\n") if ln.strip()]
        grouped: List[str] = []
        current: List[str] = []
        for ln in lines:
            is_bullet = ln.startswith(("•", "-", "*"))
            if not is_bullet and current and len(ln.split()) <= 10:
                grouped.append("\n".join(current))
                current = [ln]
            else:
                current.append(ln)
        if current:
            grouped.append("\n".join(current))
        blocks = grouped

    projects: List[Dict[str, str]] = []
    for block in blocks:
        lines = [ln.strip("•-* \t") for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        title = lines[0][:100]
        body = " ".join(lines[1:]) if len(lines) > 1 else lines[0]
        projects.append({"name": title, "description": body})
    return projects


def _extract_explicit_years(normalized_text: str) -> Optional[float]:
    """Extract explicitly stated years of experience (never infer from graduation dates)."""
    patterns = [
        r"(\d+(?:\.\d+)?)\+?\s+years?\s+of\s+(?:professional\s+|industry\s+|software\s+|relevant\s+)?experience",
        r"experience\s*[:\-]\s*(\d+(?:\.\d+)?)\+?\s+years?",
    ]
    found: List[float] = []
    lower = normalized_text.lower()
    for pat in patterns:
        for m in re.finditer(pat, lower):
            try:
                found.append(float(m.group(1)))
            except ValueError:
                continue
    return max(found) if found else None


def parse_resume_file(filename: str, raw_bytes: bytes) -> ParsedResume:
    """Validate and parse a PDF or TXT resume into a structured ParsedResume."""
    ok, err = validate_uploaded_file(filename, raw_bytes)
    if not ok:
        raise ResumeParseError(err)

    if filename.lower().endswith(".pdf"):
        raw_text, page_count, method = extract_text_from_pdf(raw_bytes)
    else:
        raw_text = extract_text_from_txt(raw_bytes)
        page_count = 1
        method = "txt"

    normalized = normalize_whitespace(raw_text)
    ok_text, err_text = validate_resume_text(normalized)
    if not ok_text:
        raise ResumeParseError(err_text)

    sections = _split_sections(normalized)
    name, email, phone = _extract_contact_and_name(normalized)
    projects = _extract_projects(sections)
    years = _extract_explicit_years(normalized)
    skills = find_skill_mentions_in_text(normalized)
    edu_text = sections.get("education", "")
    edu_summary = " | ".join(ln.strip("•-* \t") for ln in edu_text.split("\n") if ln.strip())[:300]
    resume_hash = hashlib.sha256(normalized.lower().encode("utf-8")).hexdigest()

    return ParsedResume(
        raw_text=raw_text,
        normalized_text=normalized,
        candidate_name=name,
        email=email,
        phone=phone,
        sections=sections,
        projects=projects,
        skills=skills,
        education_summary=edu_summary,
        explicit_years_experience=years,
        page_count=page_count,
        extraction_method=method,
        resume_hash=resume_hash,
    )
