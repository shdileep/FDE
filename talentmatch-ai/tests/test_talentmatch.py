import sys
from pathlib import Path

import fitz
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.db import (
    get_candidate_analysis,
    get_dashboard_metrics,
    init_db,
    save_candidate_analysis,
    save_job_description,
)
from services.export_service import build_export_filename, format_summary_txt
from services.jd_parser import parse_job_description
from services.openai_service import generate_ai_insights
from services.question_generator import build_screening_questions
from services.resume_parser import ResumeParseError, parse_resume_file
from services.scoring_engine import calculate_match_score
from services.skill_matcher import match_skills
from services.summary_generator import build_five_line_summary
from utils.validators import validate_jd_text, validate_scoring_weights


def _load_sample(name: str) -> bytes:
    return (ROOT / "test_data" / name).read_bytes()


def test_1_strong_candidate():
    resume = parse_resume_file("sample_resume_backend.txt", _load_sample("sample_resume_backend.txt"))
    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(resume, jd, matched)
    assert score.overall_score >= 80.0
    assert score.match_category == "Strong Match"
    assert score.matched_count >= 5
    questions = build_screening_questions(resume, jd, matched)
    assert len(questions) == 3


def test_2_partial_candidate():
    resume_txt = (
        "Samira Khan\nsamira@example.com\n\nSkills\nPython, AWS, Docker\n\n"
        "Work Experience\nSoftware Developer (2023 - Present)\n- Built Python automation scripts.\n"
    ).encode("utf-8")
    resume = parse_resume_file("partial.txt", resume_txt)
    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(resume, jd, matched)
    assert 30.0 <= score.overall_score < 80.0
    assert any(p.skill == "AWS" for p in matched.partial)
    assert any(m.skill == "FastAPI" for m in matched.missing)


def test_3_weak_candidate():
    resume = parse_resume_file("sample_resume_data_analyst.txt", _load_sample("sample_resume_data_analyst.txt"))
    jd = parse_job_description(_load_sample("sample_jd_ai_engineer.txt").decode("utf-8"))
    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(resume, jd, matched)
    assert score.overall_score < 60.0
    assert score.match_category == "Low Match"
    assert any(m.skill == "RAG" for m in matched.missing)


def test_4_empty_resume():
    with pytest.raises(ResumeParseError):
        parse_resume_file("empty.txt", b"")


def test_5_empty_jd():
    ok, err = validate_jd_text("   ")
    assert not ok
    assert "empty" in err.lower()


def test_6_scanned_pdf():
    # Create a valid PDF page with zero selectable text (simulates scanned/image-only PDF)
    doc = fitz.open()
    doc.new_page()
    pdf_bytes = doc.tobytes()
    doc.close()

    with pytest.raises(ResumeParseError) as exc_info:
        parse_resume_file("scanned.pdf", pdf_bytes)
    assert "ocr" in str(exc_info.value).lower()


def test_7_malformed_pdf():
    with pytest.raises(ResumeParseError) as exc_info:
        parse_resume_file("broken.pdf", b"not-a-valid-pdf-stream")
    assert "malformed" in str(exc_info.value).lower()


def test_8_invalid_openai_key_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-invalid-test-key-000")
    resume = parse_resume_file("sample_resume_backend.txt", _load_sample("sample_resume_backend.txt"))
    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(resume, jd, matched)

    ai_res, mode, msg = generate_ai_insights(resume, jd, matched, score, "Aarav Mehta", max_retries=0)
    assert ai_res is None
    assert mode == "rule-based"
    assert "fallback" in msg.lower()

    summary = build_five_line_summary("Aarav Mehta", jd, matched, score, ai_res)
    assert len(summary) == 5


def test_9_similar_skill_names_not_confused():
    resume_txt = (
        "Dev Candidate\ndev@example.com\n\nWork Experience\n"
        "- Built backend services with Java and Flask.\n"
        "- Wrote SQL queries and fine-tuned classification models.\n"
    ).encode("utf-8")
    resume = parse_resume_file("similar.txt", resume_txt)
    matched = match_skills(resume, ["JavaScript", "FastAPI", "PostgreSQL", "RAG"], [])
    missing_names = {m.skill for m in matched.missing}
    assert missing_names == {"JavaScript", "FastAPI", "PostgreSQL", "RAG"}


def test_10_unsupported_project_claim_verification():
    resume_txt = (
        "Alex Ray\nalex@example.com\n\nWork Experience\n- Software Engineer at Acme.\n\n"
        "Projects\nEnterprise Cloud Platform\n- Worked on backend architecture.\n"
    ).encode("utf-8")
    resume = parse_resume_file("proj.txt", resume_txt)
    jd = parse_job_description("Backend Engineer\nRequired:\n- FastAPI\n- Docker\n")
    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    questions = build_screening_questions(resume, jd, matched)
    assert len(questions) == 3
    assert all(q["source"] == "Rule-based fallback" for q in questions)


def test_11_duplicate_skills_counted_once():
    resume = parse_resume_file("sample_resume_backend.txt", _load_sample("sample_resume_backend.txt"))
    matched = match_skills(resume, ["Python", "python", "PYTHON", "FastAPI"], [])
    assert len(matched.matched) == 2


def test_12_no_optional_requirements_renormalized():
    resume = parse_resume_file("sample_resume_backend.txt", _load_sample("sample_resume_backend.txt"))
    jd = parse_job_description("Backend Role\nRequired:\n- Python\n- FastAPI\n")
    jd.expects_projects = False
    jd.responsibilities = []
    matched = match_skills(resume, jd.required_skills, [])
    score = calculate_match_score(resume, jd, matched)
    assert score.preferred_score is None
    assert score.experience_score is None
    assert score.project_score is None
    assert score.overall_score == 100.0
    assert sum(score.effective_weights.values()) == pytest.approx(100.0, abs=0.2)


def test_valid_pdf_parsing_and_sqlite_persistence(tmp_path):
    db_file = tmp_path / "test_tm.db"
    init_db(db_file)

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), _load_sample("sample_resume_ai_engineer.txt").decode("utf-8"))
    pdf_bytes = doc.tobytes()
    doc.close()

    resume = parse_resume_file("riya_resume.pdf", pdf_bytes)
    assert resume.extraction_method == "pymupdf"
    assert "Riya Nair" in resume.normalized_text

    jd = parse_job_description(_load_sample("sample_jd_ai_engineer.txt").decode("utf-8"))
    jd_id = save_job_description(jd.job_title, jd.raw_text, jd.required_skills, jd.preferred_skills, db_path=db_file)

    matched = match_skills(resume, jd.required_skills, jd.preferred_skills)
    score = calculate_match_score(resume, jd, matched)
    summary = build_five_line_summary("Riya Nair", jd, matched, score)
    questions = build_screening_questions(resume, jd, matched)

    rec_id = save_candidate_analysis(
        {
            "candidate_name": "Riya Nair",
            "target_role": jd.job_title,
            "jd_id": jd_id,
            "overall_score": score.overall_score,
            "match_category": score.match_category,
            "required_score": score.required_score,
            "preferred_score": score.preferred_score,
            "experience_score": score.experience_score,
            "project_score": score.project_score,
            "matched_count": score.matched_count,
            "partial_count": score.partial_count,
            "missing_count": score.missing_count,
            "matched_skills": [vars(m) for m in matched.matched],
            "partial_skills": [vars(p) for p in matched.partial],
            "missing_skills": [vars(ms) for ms in matched.missing],
            "experience_alignment": score.experience_alignment,
            "project_relevance": score.project_relevance,
            "questions": questions,
            "summary_lines": summary,
            "ai_mode": "rule-based",
        },
        db_path=db_file,
    )
    loaded = get_candidate_analysis(rec_id, db_path=db_file)
    assert loaded is not None
    assert len(loaded["summary_lines"]) == 5
    metrics = get_dashboard_metrics(db_path=db_file)
    assert metrics["total_candidates"] == 1
    assert metrics["total_jds"] == 1
    assert build_export_filename("Dileep Sai", "AI Engineer", "Analysis", "txt") == "Dileep_Sai_AI_Engineer_Analysis.txt"
    assert "TalentMatch AI" in format_summary_txt(loaded)

    ok_w, _ = validate_scoring_weights({"required_skills": 50, "preferred_skills": 20, "experience": 20, "project_alignment": 10})
    assert ok_w


def test_13_three_way_classification_override_and_thresholds(tmp_path):
    from database.db import (
        check_duplicate_in_batch,
        get_classification_thresholds,
        save_classification_thresholds,
        update_candidate_status,
    )
    from services.screening_pipeline import evaluate_resume_against_jd

    db_file = tmp_path / "bulk.db"
    init_db(db_file)

    save_classification_thresholds({"shortlist_min": 75, "review_min": 50}, db_path=db_file)
    thresh = get_classification_thresholds(db_path=db_file)
    assert thresh == {"shortlist_min": 75, "review_min": 50}

    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    jd_id = save_job_description(jd.job_title, jd.raw_text, jd.required_skills, jd.preferred_skills, db_path=db_file)

    _, strong_rec = evaluate_resume_against_jd(
        "sample_resume_backend.txt",
        _load_sample("sample_resume_backend.txt"),
        jd,
        jd_id=jd_id,
        thresholds=thresh,
        batch_id="batch-1",
        use_ai=False,
    )
    assert strong_rec["screening_status"] == "Shortlisted"
    assert len(strong_rec["rubric"]) >= 4
    assert len(strong_rec["questions"]) == 3

    aid = save_candidate_analysis(strong_rec, db_path=db_file)
    dup = check_duplicate_in_batch("batch-1", strong_rec["candidate_email"], strong_rec["candidate_name"], strong_rec["resume_hash"], db_path=db_file)
    assert dup is not None

    update_candidate_status(aid, "Review Required", "Manual check requested", db_path=db_file)
    updated = get_candidate_analysis(aid, db_path=db_file)
    assert updated["screening_status"] == "Review Required"
    assert updated["status_overridden"] == 1

    metrics = get_dashboard_metrics(db_path=db_file)
    assert metrics["total_candidates"] == 1
    assert metrics["review_required_count"] == 1


def test_14_credibility_repetition_and_pdf_export():
    from services.export_service import format_candidate_report_pdf
    from services.screening_pipeline import evaluate_resume_against_jd

    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    _, stuffed_rec = evaluate_resume_against_jd(
        "sample_resume_keyword_stuffed.txt",
        _load_sample("sample_resume_keyword_stuffed.txt"),
        jd,
        use_ai=False,
    )
    cred = stuffed_rec["credibility"]
    assert cred["duplicate_phrases"]
    assert cred["claims_to_verify"]
    assert cred["missing_outcomes"]
    assert cred["skills_only_mentions"]

    pdf_bytes = format_candidate_report_pdf(stuffed_rec)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 500


def test_15_ten_rubrics_hire_feedback_and_shortlist_reject(tmp_path):
    from database.db import update_candidate_status
    from services.screening_pipeline import evaluate_resume_against_jd

    db_file = tmp_path / "ten_rubrics.db"
    init_db(db_file)

    jd = parse_job_description(_load_sample("sample_jd_backend.txt").decode("utf-8"))
    _, rec = evaluate_resume_against_jd(
        "sample_resume_backend.txt",
        _load_sample("sample_resume_backend.txt"),
        jd,
        use_ai=False,
    )
    assert len(rec["rubric"]) == 10
    assert all("criterion" in r and "score_num" in r and "fit_level" in r for r in rec["rubric"])
    assert rec["credibility"]["hire_decision"] in {"Hire", "No Hire"}
    assert rec["credibility"]["hire_feedback"]

    aid = save_candidate_analysis(rec, db_path=db_file)
    update_candidate_status(aid, "Rejected", "Rejected in test", db_path=db_file)
    loaded = get_candidate_analysis(aid, db_path=db_file)
    assert loaded["screening_status"] == "Rejected"

    update_candidate_status(aid, "Shortlisted", "Shortlisted in test", db_path=db_file)
    loaded_short = get_candidate_analysis(aid, db_path=db_file)
    assert loaded_short["screening_status"] == "Shortlisted"
    assert len(loaded_short["questions"]) == 3
