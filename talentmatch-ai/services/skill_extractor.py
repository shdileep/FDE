import re
from typing import Dict, List

from utils.text_normalizer import normalize_skill_token

# Canonical skill -> accepted synonyms (strictly equivalent terms only)
SKILL_SYNONYMS: Dict[str, List[str]] = {
    "Python": ["python", "python3"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "FastAPI": ["fastapi"],
    "Flask": ["flask"],
    "Django": ["django"],
    "Node.js": ["node.js", "nodejs", "node"],
    "React": ["react", "reactjs", "react.js"],
    "Next.js": ["next.js", "nextjs"],
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "SQLite": ["sqlite"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Docker": ["docker", "containers", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Azure": ["azure", "microsoft azure"],
    "REST API": ["rest api", "restful api", "rest apis", "restful apis"],
    "GraphQL": ["graphql"],
    "Git": ["git", "github", "gitlab"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "jenkins"],
    "PyTorch": ["pytorch"],
    "TensorFlow": ["tensorflow"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning", "dl"],
    "Large Language Models": ["large language model", "large language models", "llm", "llms"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
    "Fine-Tuning": ["fine-tuning", "fine tuning", "finetuning"],
    "Prompt Engineering": ["prompt engineering"],
    "OpenAI API": ["openai api", "openai", "openai sdk"],
    "LangChain": ["langchain"],
    "Pydantic": ["pydantic"],
    "Pytest": ["pytest"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Excel": ["excel", "microsoft excel"],
    "Data Visualization": ["data visualization", "plotly", "matplotlib", "seaborn"],
    "ETL": ["etl", "elt", "data pipelines"],
    "Spark": ["apache spark", "pyspark", "spark"],
    "Linux": ["linux", "unix"],
    "Microservices": ["microservices", "microservice architecture"],
    "Terraform": ["terraform"],
    "Streamlit": ["streamlit"],
    "HTML/CSS": ["html", "css", "html5", "css3"],
}

# Build reverse lookup: normalized alias -> canonical skill name
ALIAS_TO_CANONICAL: Dict[str, str] = {}
for canonical, aliases in SKILL_SYNONYMS.items():
    ALIAS_TO_CANONICAL[normalize_skill_token(canonical)] = canonical
    for alias in aliases:
        ALIAS_TO_CANONICAL[normalize_skill_token(alias)] = canonical

# Strictly non-equivalent pairs that must NEVER be fuzzy/synonym matched to each other
NON_EQUIVALENT_GROUPS = [
    {"java", "javascript"},
    {"fastapi", "flask", "django"},
    {"sql", "postgresql", "mysql", "sqlite"},
    {"rag", "fine-tuning"},
    {"machine learning", "large language models"},
    {"aws", "gcp", "azure"},
    {"react", "next.js"},
    {"python", "pytorch", "pandas"},
]


def canonicalize_skill(skill: str) -> str:
    """Map known aliases to a canonical skill name while preserving unknown requirements as-is."""
    norm = normalize_skill_token(skill)
    if norm in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[norm]
    return skill.strip()


def are_non_equivalent(skill_a: str, skill_b: str) -> bool:
    """Return True if two skills belong to a strictly distinct pair/group."""
    a = normalize_skill_token(canonicalize_skill(skill_a))
    b = normalize_skill_token(canonicalize_skill(skill_b))
    if a == b:
        return False
    for group in NON_EQUIVALENT_GROUPS:
        if a in group and b in group:
            return True
    return False


def find_skill_mentions_in_text(text: str) -> List[str]:
    """Extract canonical skills explicitly present in text using word-boundary regex."""
    if not text:
        return []
    lower = text.lower()
    found: List[str] = []
    seen = set()

    for canonical, aliases in SKILL_SYNONYMS.items():
        for alias in aliases:
            escaped = re.escape(alias)
            # Use strict boundaries so 'java' never matches 'javascript' and 'sql' never matches 'postgresql'
            pattern = rf"(?<![a-z0-9_+#]){escaped}(?![a-z0-9_+#])"
            if re.search(pattern, lower):
                if canonical not in seen:
                    seen.add(canonical)
                    found.append(canonical)
                break
    return found


def deduplicate_skills(skills: List[str]) -> List[str]:
    """Deduplicate skills by canonicalized lowercase key while preserving order."""
    result: List[str] = []
    seen = set()
    for s in skills:
        cleaned = s.strip()
        if not cleaned:
            continue
        key = normalize_skill_token(canonicalize_skill(cleaned))
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result
