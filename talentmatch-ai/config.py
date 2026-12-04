import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")

APP_NAME = "TalentMatch AI"
APP_SUBTITLE = "Intelligent Candidate Screening"
APP_VERSION = "1.0.0"

DB_PATH = BASE_DIR / "database" / "talentmatch.db"
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
PG_SCHEMA_PATH = BASE_DIR / "database" / "schema_pg.sql"

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_URL_UNPOOLED = os.getenv("DATABASE_URL_UNPOOLED", "").strip() or DATABASE_URL

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MIN_RESUME_CHARS = 80
MIN_JD_CHARS = 40

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini").strip() or "gpt-5.4-mini"

DEFAULT_WEIGHTS = {
    "required_skills": 60,
    "preferred_skills": 15,
    "experience": 15,
    "project_alignment": 10,
}

STRONG_MATCH_MIN = 80
MODERATE_MATCH_MIN = 60

DEFAULT_THRESHOLDS = {
    "shortlist_min": 75,
    "review_min": 50,
}


def get_openai_key() -> str:
    """Return configured OpenAI API key from environment without exposing it in UI."""
    return os.getenv("OPENAI_API_KEY", "").strip()


def get_openai_model() -> str:
    """Return configured OpenAI model name."""
    return os.getenv("OPENAI_MODEL", "gpt-5.4-mini").strip() or "gpt-5.4-mini"


def is_openai_configured() -> bool:
    """Check whether a non-placeholder OpenAI API key is present."""
    key = get_openai_key()
    return bool(key) and key != "your_api_key" and key.startswith("sk-")
