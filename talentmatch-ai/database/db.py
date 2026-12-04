import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from config import (
    DATABASE_URL,
    DATABASE_URL_UNPOOLED,
    DB_PATH,
    DEFAULT_WEIGHTS,
    PG_SCHEMA_PATH,
    SCHEMA_PATH,
)

_pg_pool: Optional[ThreadedConnectionPool] = None
_pg_pool_dsn: str = ""


def is_postgres_enabled(db_path: Optional[Path] = None) -> bool:
    """Return True when Neon Postgres should be used instead of a local SQLite file."""
    return db_path is None and bool(DATABASE_URL)


def _get_pg_pool() -> ThreadedConnectionPool:
    """Return a lazily initialized thread-safe Postgres connection pool for pooled traffic."""
    global _pg_pool, _pg_pool_dsn
    if _pg_pool is None or _pg_pool.closed or _pg_pool_dsn != DATABASE_URL:
        _pg_pool = ThreadedConnectionPool(minconn=1, maxconn=5, dsn=DATABASE_URL)
        _pg_pool_dsn = DATABASE_URL
    return _pg_pool


def get_connection(db_path: Optional[Path] = None) -> Any:
    """Return a database connection (Neon Postgres when configured, otherwise SQLite)."""
    if is_postgres_enabled(db_path):
        return _get_pg_pool().getconn()
    target = Path(db_path) if db_path else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def _db_session(db_path: Optional[Path] = None) -> Iterator[Tuple[Any, bool]]:
    """Context manager yielding (connection, is_postgres) with commit/rollback and pool return."""
    is_pg = is_postgres_enabled(db_path)
    if is_pg:
        pool = _get_pg_pool()
        conn = pool.getconn()
        try:
            yield conn, True
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            pool.putconn(conn)
    else:
        conn = get_connection(db_path)
        try:
            yield conn, False
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _prepare_sql(sql: str, is_pg: bool) -> str:
    """Convert SQLite '?' placeholders to psycopg2 '%s' placeholders when using Postgres."""
    return sql.replace("?", "%s") if is_pg else sql


def _execute(conn: Any, is_pg: bool, sql: str, params: Tuple[Any, ...] = ()) -> Any:
    """Execute a parameterized SQL statement against Postgres or SQLite."""
    query = _prepare_sql(sql, is_pg)
    if is_pg:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(query, params)
        return cur
    return conn.execute(query, params)


def _normalize_row(row: Any) -> Dict[str, Any]:
    """Convert a SQLite Row or Postgres RealDictRow to a plain dict with string timestamps."""
    item = dict(row)
    for ts_key in ("created_at", "updated_at"):
        val = item.get(ts_key)
        if isinstance(val, datetime):
            item[ts_key] = val.strftime("%Y-%m-%d %H:%M:%S")
    return item


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize database schema if tables do not exist (uses direct connection for Postgres DDL)."""
    if is_postgres_enabled(db_path):
        schema_sql = PG_SCHEMA_PATH.read_text(encoding="utf-8")
        conn = psycopg2.connect(DATABASE_URL_UNPOOLED)
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
        finally:
            conn.close()
        return

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with _db_session(db_path) as (conn, _):
        conn.executescript(schema_sql)


def log_activity(
    event_type: str,
    description: str,
    related_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> None:
    """Record a recruiter workflow event in activity_log."""
    with _db_session(db_path) as (conn, is_pg):
        _execute(
            conn,
            is_pg,
            "INSERT INTO activity_log (event_type, description, related_id) VALUES (?, ?, ?)",
            (event_type, description, related_id),
        )


def get_recent_activities(limit: int = 10, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Fetch recent activity events ordered newest-first."""
    with _db_session(db_path) as (conn, is_pg):
        cur = _execute(
            conn,
            is_pg,
            "SELECT id, event_type, description, related_id, created_at FROM activity_log ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        rows = cur.fetchall()
    return [_normalize_row(r) for r in rows]


def save_job_description(
    job_title: str,
    full_jd: str,
    required_skills: List[str],
    preferred_skills: List[str],
    company_name: str = "",
    min_experience_years: Optional[float] = None,
    education_req: str = "",
    jd_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> int:
    """Insert or update a job description and return its ID."""
    req_json = json.dumps(required_skills)
    pref_json = json.dumps(preferred_skills)
    with _db_session(db_path) as (conn, is_pg):
        now_expr = "NOW()" if is_pg else "datetime('now')"
        if jd_id is not None:
            _execute(
                conn,
                is_pg,
                f"""
                UPDATE job_descriptions
                SET job_title = ?, company_name = ?, full_jd = ?,
                    required_skills_json = ?, preferred_skills_json = ?,
                    min_experience_years = ?, education_req = ?,
                    updated_at = {now_expr}
                WHERE id = ?
                """,
                (
                    job_title.strip(),
                    company_name.strip(),
                    full_jd.strip(),
                    req_json,
                    pref_json,
                    min_experience_years,
                    education_req.strip(),
                    jd_id,
                ),
            )
            saved_id = jd_id
        else:
            returning = " RETURNING id" if is_pg else ""
            cur = _execute(
                conn,
                is_pg,
                f"""
                INSERT INTO job_descriptions (
                    job_title, company_name, full_jd,
                    required_skills_json, preferred_skills_json,
                    min_experience_years, education_req
                ) VALUES (?, ?, ?, ?, ?, ?, ?){returning}
                """,
                (
                    job_title.strip(),
                    company_name.strip(),
                    full_jd.strip(),
                    req_json,
                    pref_json,
                    min_experience_years,
                    education_req.strip(),
                ),
            )
            saved_id = int(cur.fetchone()["id"]) if is_pg else int(cur.lastrowid)
    log_activity("jd_saved", f"Saved job description: {job_title.strip()}", saved_id, db_path)
    return saved_id


def _hydrate_jd(row: Any) -> Dict[str, Any]:
    item = _normalize_row(row)
    item["required_skills"] = json.loads(item.pop("required_skills_json", "[]") or "[]")
    item["preferred_skills"] = json.loads(item.pop("preferred_skills_json", "[]") or "[]")
    return item


def list_job_descriptions(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Return all saved job descriptions ordered newest-first."""
    with _db_session(db_path) as (conn, is_pg):
        rows = _execute(conn, is_pg, "SELECT * FROM job_descriptions ORDER BY id DESC").fetchall()
    return [_hydrate_jd(r) for r in rows]


def get_job_description(jd_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Fetch a single job description by ID."""
    with _db_session(db_path) as (conn, is_pg):
        row = _execute(conn, is_pg, "SELECT * FROM job_descriptions WHERE id = ?", (jd_id,)).fetchone()
    return _hydrate_jd(row) if row else None


def delete_job_description(jd_id: int, db_path: Optional[Path] = None) -> None:
    """Delete a saved job description."""
    with _db_session(db_path) as (conn, is_pg):
        _execute(conn, is_pg, "DELETE FROM job_descriptions WHERE id = ?", (jd_id,))
    log_activity("jd_deleted", f"Deleted job description #{jd_id}", jd_id, db_path)


def save_candidate_analysis(record: Dict[str, Any], db_path: Optional[Path] = None) -> int:
    """Persist a completed candidate analysis record."""
    with _db_session(db_path) as (conn, is_pg):
        returning = " RETURNING id" if is_pg else ""
        cur = _execute(
            conn,
            is_pg,
            f"""
            INSERT INTO candidate_analyses (
                candidate_name, candidate_email, target_role, recruiter_notes,
                resume_filename, resume_text_excerpt, jd_id, jd_text_excerpt,
                overall_score, match_category, required_score, preferred_score,
                experience_score, project_score, matched_count, partial_count,
                missing_count, matched_skills_json, partial_skills_json,
                missing_skills_json, experience_alignment_json, project_relevance_json,
                questions_json, summary_lines_json, weights_json, ai_mode, ai_explanation
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?){returning}
            """,
            (
                record["candidate_name"],
                record.get("candidate_email", ""),
                record["target_role"],
                record.get("recruiter_notes", ""),
                record.get("resume_filename", ""),
                record.get("resume_text_excerpt", "")[:1500],
                record.get("jd_id"),
                record.get("jd_text_excerpt", "")[:1500],
                float(record["overall_score"]),
                record["match_category"],
                float(record["required_score"]),
                record.get("preferred_score"),
                record.get("experience_score"),
                record.get("project_score"),
                int(record["matched_count"]),
                int(record["partial_count"]),
                int(record["missing_count"]),
                json.dumps(record.get("matched_skills", [])),
                json.dumps(record.get("partial_skills", [])),
                json.dumps(record.get("missing_skills", [])),
                json.dumps(record.get("experience_alignment", {})),
                json.dumps(record.get("project_relevance", [])),
                json.dumps(record.get("questions", [])),
                json.dumps(record.get("summary_lines", [])),
                json.dumps(record.get("weights", DEFAULT_WEIGHTS)),
                record.get("ai_mode", "rule-based"),
                record.get("ai_explanation", ""),
            ),
        )
        analysis_id = int(cur.fetchone()["id"]) if is_pg else int(cur.lastrowid)
    log_activity(
        "analysis_completed",
        f"Analyzed {record['candidate_name']} for {record['target_role']} ({record['overall_score']:.0f}%)",
        analysis_id,
        db_path,
    )
    return analysis_id


def _hydrate_analysis(row: Any) -> Dict[str, Any]:
    item = _normalize_row(row)
    item["matched_skills"] = json.loads(item.pop("matched_skills_json", "[]") or "[]")
    item["partial_skills"] = json.loads(item.pop("partial_skills_json", "[]") or "[]")
    item["missing_skills"] = json.loads(item.pop("missing_skills_json", "[]") or "[]")
    item["experience_alignment"] = json.loads(item.pop("experience_alignment_json", "{}") or "{}")
    item["project_relevance"] = json.loads(item.pop("project_relevance_json", "[]") or "[]")
    item["questions"] = json.loads(item.pop("questions_json", "[]") or "[]")
    item["summary_lines"] = json.loads(item.pop("summary_lines_json", "[]") or "[]")
    item["weights"] = json.loads(item.pop("weights_json", "{}") or "{}")
    return item


def list_candidate_analyses(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Return all candidate analyses ordered newest-first."""
    with _db_session(db_path) as (conn, is_pg):
        rows = _execute(conn, is_pg, "SELECT * FROM candidate_analyses ORDER BY id DESC").fetchall()
    return [_hydrate_analysis(r) for r in rows]


def get_candidate_analysis(analysis_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Fetch a single candidate analysis by ID."""
    with _db_session(db_path) as (conn, is_pg):
        row = _execute(conn, is_pg, "SELECT * FROM candidate_analyses WHERE id = ?", (analysis_id,)).fetchone()
    return _hydrate_analysis(row) if row else None


def delete_candidate_analysis(analysis_id: int, db_path: Optional[Path] = None) -> None:
    """Delete a candidate analysis record by ID."""
    with _db_session(db_path) as (conn, is_pg):
        _execute(conn, is_pg, "DELETE FROM candidate_analyses WHERE id = ?", (analysis_id,))
    log_activity("analysis_deleted", f"Deleted candidate analysis #{analysis_id}", analysis_id, db_path)


def get_scoring_weights(db_path: Optional[Path] = None) -> Dict[str, int]:
    """Return persisted scoring weights or defaults."""
    with _db_session(db_path) as (conn, is_pg):
        row = _execute(conn, is_pg, "SELECT value FROM app_settings WHERE key = 'scoring_weights'").fetchone()
    if row:
        try:
            parsed = json.loads(row["value"])
            if sum(parsed.values()) == 100:
                return {k: int(v) for k, v in parsed.items()}
        except (ValueError, TypeError):
            pass
    return dict(DEFAULT_WEIGHTS)


def save_scoring_weights(weights: Dict[str, int], db_path: Optional[Path] = None) -> None:
    """Persist scoring weights in app_settings after validating sum == 100."""
    if sum(weights.values()) != 100:
        raise ValueError("Scoring weights must sum to 100%.")
    with _db_session(db_path) as (conn, is_pg):
        if is_pg:
            _execute(
                conn,
                True,
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES ('scoring_weights', ?, NOW())
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()
                """,
                (json.dumps(weights),),
            )
        else:
            _execute(
                conn,
                False,
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES ('scoring_weights', ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')
                """,
                (json.dumps(weights),),
            )
    log_activity("settings_updated", "Updated scoring weights", None, db_path)


def get_dashboard_metrics(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Compute real-time dashboard metrics from persisted records."""
    analyses = list_candidate_analyses(db_path)
    jds = list_job_descriptions(db_path)
    total_candidates = len(analyses)
    total_jds = len(jds)
    strong_matches = sum(1 for a in analyses if a["match_category"] == "Strong Match")
    moderate_matches = sum(1 for a in analyses if a["match_category"] == "Moderate Match")
    low_matches = sum(1 for a in analyses if a["match_category"] == "Low Match")
    avg_score = round(sum(a["overall_score"] for a in analyses) / total_candidates, 1) if total_candidates else 0.0
    total_questions = sum(len(a.get("questions", [])) for a in analyses)
    return {
        "total_candidates": total_candidates,
        "total_jds": total_jds,
        "strong_matches": strong_matches,
        "moderate_matches": moderate_matches,
        "low_matches": low_matches,
        "avg_score": avg_score,
        "total_questions": total_questions,
    }
