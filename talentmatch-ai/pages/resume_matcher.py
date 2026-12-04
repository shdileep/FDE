import uuid
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from config import BASE_DIR
from database.db import (
    check_duplicate_in_batch,
    get_candidate_analysis,
    get_classification_thresholds,
    get_scoring_weights,
    list_job_descriptions,
    save_candidate_analysis,
    save_job_description,
)
from pages.candidate_report import render_candidate_report
from services.jd_parser import parse_job_description
from services.resume_parser import ResumeParseError
from services.screening_pipeline import evaluate_resume_against_jd
from utils.helpers import format_file_size
from utils.validators import validate_jd_text


def _load_sample_jd(filename: str) -> str:
    p = BASE_DIR / "test_data" / filename
    return p.read_text(encoding="utf-8") if p.exists() else ""


def render_resume_matcher() -> None:
    # If navigated from another page with a selected analysis ID, render it at the top with a back button
    selected_id = st.session_state.get("selected_analysis_id")
    if selected_id:
        record = get_candidate_analysis(int(selected_id))
        if record:
            if st.button("← Back to Bulk Screening"):
                st.session_state.pop("selected_analysis_id", None)
                st.rerun()
            render_candidate_report(record)
            return

    st.markdown(
        "Paste **one Job Description** and upload **multiple candidate resumes** (PDF, TXT, or text files) "
        "to run automated bulk screening, classification, rubrics, and credibility checks."
    )

    saved_jds = list_job_descriptions()
    jd_source_col, sample_col = st.columns([1.4, 1])

    with jd_source_col:
        jd_options = ["Paste New Job Description"] + [
            f"#{j['id']} — {j['job_title']}" for j in saved_jds
        ]
        chosen_jd_opt = st.selectbox("Job Description Source", jd_options, key="bulk_jd_source")

    with sample_col:
        sample_choice = st.selectbox(
            "Load Sample JD (Optional)",
            ["None", "Senior Backend Engineer", "AI Engineer", "Data Analyst"],
            key="bulk_sample_jd",
        )
        if sample_choice != "None":
            sample_map = {
                "Senior Backend Engineer": "sample_jd_backend.txt",
                "AI Engineer": "sample_jd_ai_engineer.txt",
                "Data Analyst": "sample_jd_data_analyst.txt",
            }
            st.session_state["bulk_jd_text"] = _load_sample_jd(sample_map[sample_choice])

    selected_jd_id = None
    default_jd_text = st.session_state.get("bulk_jd_text", "")
    if chosen_jd_opt != "Paste New Job Description":
        jd_id_num = int(chosen_jd_opt.split("—")[0].strip().lstrip("#"))
        matched_jd = next((j for j in saved_jds if j["id"] == jd_id_num), None)
        if matched_jd:
            selected_jd_id = matched_jd["id"]
            default_jd_text = matched_jd["full_jd"]

    left_col, right_col = st.columns([1.15, 1])

    with left_col:
        st.subheader("1. Job Description")
        jd_text = st.text_area(
            "Paste Job Description",
            value=default_jd_text,
            height=250,
            placeholder="Paste the full job description including role title, required skills, preferred skills, experience, and responsibilities...",
            key="bulk_jd_input",
        )
        explicit_role = st.text_input(
            "Override Job Role / Title (Optional)",
            placeholder="Auto-extracted from JD if left blank",
            key="bulk_role_override",
        )
        save_jd_chk = st.checkbox("Save this Job Description to Job Library", value=False, key="bulk_save_jd")

        if jd_text.strip():
            preview_jd = parse_job_description(jd_text, explicit_role)
            with st.expander("Extracted JD Requirements Preview", expanded=False):
                st.markdown(f"**Extracted Role:** {preview_jd.job_title}")
                st.markdown(
                    f"**Min Experience:** {f'{preview_jd.min_experience_years:g}+ years' if preview_jd.min_experience_years is not None else 'Not specified'}"
                )
                st.markdown(f"**Required Skills ({len(preview_jd.required_skills)}):** {', '.join(preview_jd.required_skills) or 'None detected'}")
                st.markdown(f"**Preferred Skills ({len(preview_jd.preferred_skills)}):** {', '.join(preview_jd.preferred_skills) or 'None detected'}")
                if preview_jd.responsibilities:
                    st.markdown("**Responsibilities:**")
                    for r in preview_jd.responsibilities[:4]:
                        st.caption(f"• {r}")

    with right_col:
        st.subheader("2. Upload Candidate Resumes (Bulk)")
        uploaded_files = st.file_uploader(
            "Upload one or more resumes (PDF, TXT, or text files)",
            accept_multiple_files=True,
            key="bulk_resume_uploader",
        )
        if uploaded_files:
            st.caption(f"{len(uploaded_files)} file(s) queued:")
            for uf in uploaded_files[:8]:
                st.caption(f"• {uf.name} ({format_file_size(uf.size)})")
            if len(uploaded_files) > 8:
                st.caption(f"...and {len(uploaded_files) - 8} more.")

        pasted_resume = st.text_area(
            "Or Paste a Single Resume Text (Optional)",
            height=120,
            placeholder="Paste resume text here if not uploading files...",
            key="bulk_pasted_resume",
        )
        recruiter_notes = st.text_input(
            "Batch / Recruiter Notes (Optional)",
            placeholder="e.g., Q2 Backend Hiring Cohort",
            key="bulk_notes",
        )

    run_btn = st.button("Run Bulk Screening", type="primary", use_container_width=True, key="run_bulk_btn")

    if run_btn:
        ok_jd, err_jd = validate_jd_text(jd_text)
        if not ok_jd:
            st.error(err_jd)
            return

        inputs: List[tuple[str, bytes]] = []
        if uploaded_files:
            for uf in uploaded_files:
                inputs.append((uf.name, uf.getvalue()))
        if pasted_resume.strip():
            inputs.append(("pasted_resume.txt", pasted_resume.strip().encode("utf-8")))

        if not inputs:
            st.error("Please upload at least one resume file or paste resume text to screen.")
            return

        parsed_jd = parse_job_description(jd_text, explicit_role)
        if save_jd_chk and selected_jd_id is None:
            selected_jd_id = save_job_description(
                job_title=parsed_jd.job_title,
                full_jd=parsed_jd.raw_text,
                required_skills=parsed_jd.required_skills,
                preferred_skills=parsed_jd.preferred_skills,
                min_experience_years=parsed_jd.min_experience_years,
                education_req=parsed_jd.education_req,
            )

        weights = get_scoring_weights()
        thresholds = get_classification_thresholds()
        batch_id = str(uuid.uuid4())[:12]

        saved_ids: List[int] = []
        skipped_items: List[Dict[str, str]] = []
        progress = st.progress(0.0, text="Starting bulk screening...")

        for idx, (fname, fbytes) in enumerate(inputs):
            progress.progress((idx + 1) / len(inputs), text=f"Evaluating {fname} ({idx + 1}/{len(inputs)})...")
            try:
                resume, record = evaluate_resume_against_jd(
                    filename=fname,
                    raw_bytes=fbytes,
                    jd=parsed_jd,
                    jd_id=selected_jd_id,
                    weights=weights,
                    thresholds=thresholds,
                    recruiter_notes=recruiter_notes,
                    batch_id=batch_id,
                    use_ai=True,
                )
                dup = check_duplicate_in_batch(
                    batch_id=batch_id,
                    candidate_email=record.get("candidate_email", ""),
                    candidate_name=record.get("candidate_name", ""),
                    resume_hash=record.get("resume_hash", ""),
                )
                if dup:
                    skipped_items.append(
                        {
                            "file": fname,
                            "reason": f"Duplicate of '{dup['candidate_name']}' already processed in this batch.",
                        }
                    )
                    continue

                aid = save_candidate_analysis(record)
                saved_ids.append(aid)
            except ResumeParseError as exc:
                skipped_items.append({"file": fname, "reason": str(exc)})
            except Exception as exc:
                skipped_items.append({"file": fname, "reason": f"Unexpected error: {exc}"})

        progress.empty()
        st.session_state["last_batch_ids"] = saved_ids
        st.session_state["last_batch_skipped"] = skipped_items
        if saved_ids:
            st.session_state["bulk_selected_id"] = saved_ids[0]

    # Display latest batch results
    batch_ids = st.session_state.get("last_batch_ids", [])
    skipped = st.session_state.get("last_batch_skipped", [])

    if skipped:
        with st.expander(f"Skipped / Invalid Files ({len(skipped)})", expanded=True):
            for sk in skipped:
                st.warning(f"**{sk['file']}**: {sk['reason']}")

    if batch_ids:
        batch_records = [r for bid in batch_ids if (r := get_candidate_analysis(bid)) is not None]
        if batch_records:
            st.markdown("---")
            st.subheader(f"Batch Screening Results ({len(batch_records)} Unique Candidates)")
            short_c = sum(1 for r in batch_records if r.get("screening_status") == "Shortlisted")
            rev_c = sum(1 for r in batch_records if r.get("screening_status") == "Review Required")
            rej_c = sum(1 for r in batch_records if r.get("screening_status") == "Rejected")

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Analyzed", len(batch_records))
            m2.metric("Shortlisted", short_c)
            m3.metric("Review Required", rev_c)
            m4.metric("Rejected", rej_c)

            df = pd.DataFrame(
                [
                    {
                        "ID": r["id"],
                        "Candidate": r["candidate_name"],
                        "Email": r.get("candidate_email") or "—",
                        "Phone": r.get("candidate_phone") or "—",
                        "Job Role": r["target_role"],
                        "Match Score": float(r["overall_score"]),
                        "Status": r.get("screening_status", "Review Required"),
                    }
                    for r in batch_records
                ]
            )
            event = st.dataframe(
                df.drop(columns=["ID"]),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "Match Score": st.column_config.ProgressColumn(
                        "Match Score",
                        format="%.1f%%",
                        min_value=0,
                        max_value=100,
                    ),
                },
            )
            sel_rows = event.selection.rows if event and hasattr(event, "selection") else []
            if sel_rows:
                st.session_state["bulk_selected_id"] = int(df.iloc[sel_rows[0]]["ID"])

            picker_map = {
                f"{r['candidate_name']} ({r['overall_score']:.1f}% · {r.get('screening_status', 'Review Required')})": r["id"]
                for r in batch_records
            }
            cur_id = st.session_state.get("bulk_selected_id", batch_records[0]["id"])
            cur_idx = next(
                (i for i, r in enumerate(batch_records) if r["id"] == cur_id),
                0,
            )
            chosen_lbl = st.selectbox(
                "Inspect Candidate Evaluation Report",
                list(picker_map.keys()),
                index=cur_idx,
                key="batch_report_picker",
            )
            active_record = get_candidate_analysis(picker_map[chosen_lbl])
            if active_record:
                render_candidate_report(active_record)
