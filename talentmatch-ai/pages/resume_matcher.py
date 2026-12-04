import hashlib
import uuid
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
    update_candidate_status,
)
from pages.candidate_report import render_candidate_report, status_badge_html
from services.jd_parser import parse_job_description
from services.resume_parser import ResumeParseError
from services.screening_pipeline import evaluate_resume_against_jd
from utils.helpers import format_file_size
from utils.validators import validate_jd_text


def _load_sample_jd(filename: str) -> str:
    p = BASE_DIR / "test_data" / filename
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _compute_input_signature(
    inputs: List[tuple[str, bytes]],
    jd_text: str,
    explicit_role: str,
) -> str:
    hasher = hashlib.sha256()
    hasher.update(jd_text.strip().encode("utf-8"))
    hasher.update(explicit_role.strip().encode("utf-8"))
    for fname, fbytes in inputs:
        hasher.update(fname.encode("utf-8"))
        hasher.update(hashlib.sha256(fbytes).digest())
    return hasher.hexdigest()


def _run_screening_batch(
    inputs: List[tuple[str, bytes]],
    jd_text: str,
    explicit_role: str,
    selected_jd_id: int | None,
    save_jd_chk: bool,
    recruiter_notes: str,
) -> tuple[List[int], List[Dict[str, str]]]:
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
    progress = st.progress(0.0, text="Comparing 10 rubrics of fit with OpenAI...")

    for idx, (fname, fbytes) in enumerate(inputs):
        progress.progress(
            (idx + 1) / len(inputs),
            text=f"Evaluating {fname} across 10 rubrics ({idx + 1}/{len(inputs)})...",
        )
        try:
            _, record = evaluate_resume_against_jd(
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
    return saved_ids, skipped_items


def _render_instant_evaluation_card(record: Dict[str, Any]) -> None:
    """Render neatly labeled 10-rubric fit, Hire/No-Hire feedback, missing skills, and Shortlist/Reject buttons."""
    cname = record.get("candidate_name", "Candidate")
    email = record.get("candidate_email") or "Not provided"
    role = record.get("target_role", "Target Role")
    overall_pct = float(record.get("overall_score", 0.0))
    status = record.get("screening_status", "Review Required")
    cred = record.get("credibility", {})
    hire_decision = cred.get("hire_decision") or ("Hire" if overall_pct >= 75 else "No Hire")
    hire_feedback = cred.get("hire_feedback") or record.get("recommendation", "")
    ai_mode_lbl = "OpenAI 10-Rubric Evaluation" if record.get("ai_mode") == "openai" else "Rule-Based Fallback"

    st.markdown("---")
    st.subheader(f"Instant Fit Evaluation — {cname}")

    # Neatly Labeled Candidate Profile & Fit Summary
    p1, p2, p3, p4, p5 = st.columns([1.3, 1.4, 1.3, 0.9, 1.1])
    p1.metric("Candidate Profile", cname)
    p2.metric("Email", email)
    p3.metric("Role (from JD)", role)
    p4.metric("Overall Fit %", f"{overall_pct:.1f}%")
    with p5:
        st.markdown("**Current Status**")
        st.markdown(
            f"{status_badge_html(status)}<br><span style='font-size:0.75rem;color:#64748B;'>{ai_mode_lbl}</span>",
            unsafe_allow_html=True,
        )

    # Hire / No Hire & Feedback Box
    is_hire = hire_decision.strip().lower() == "hire"
    hire_badge = '<span class="tm-badge-green">HIRE</span>' if is_hire else '<span class="tm-badge-red">NO HIRE</span>'
    st.markdown(
        f"""
        <div class="tm-card" style="margin-top:0.6rem;margin-bottom:0.8rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong>Hiring Recommendation & Feedback</strong>
                {hire_badge}
            </div>
            <div style="margin-top:6px;color:#1E293B;font-size:0.92rem;">
                {hire_feedback}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Missing Skills & Matched Skills Summary
    m_col, p_col = st.columns(2)
    missing_skills = record.get("missing_skills", [])
    partial_skills = record.get("partial_skills", [])
    with m_col:
        st.markdown(f"**Missing Skills ({len(missing_skills)})**")
        if missing_skills:
            for ms in missing_skills:
                st.markdown(
                    f"- **{ms['skill']}** (`{ms.get('requirement_type', 'Required')}`) — {ms.get('reason', 'Not evidenced in resume')}"
                )
        else:
            st.success("No missing skills detected against the JD.")
    with p_col:
        st.markdown(f"**Partial / Unverified Skills ({len(partial_skills)})**")
        if partial_skills:
            for ps in partial_skills:
                st.markdown(
                    f"- **{ps['skill']}** (`{ps.get('requirement_type', 'Required')}`) — {ps.get('missing_detail', 'Needs project/work verification')}"
                )
        else:
            st.caption("No partial skill gaps.")

    # 10 Rubrics of Fit Table
    st.markdown("### 10 Rubrics of Fit Comparison")
    rubric_rows = record.get("rubric", [])
    if rubric_rows:
        rubric_df = pd.DataFrame(
            [
                {
                    "#": idx,
                    "Rubric Criterion": r.get("criterion", ""),
                    "Fit Score %": float(
                        r.get("score_num")
                        if r.get("score_num") is not None
                        else str(r.get("score", "0")).replace("%", "").strip() or 0
                    ),
                    "Fit Level": r.get("fit_level", ""),
                    "Evidence & Feedback": r.get("explanation") or r.get("evidence", ""),
                }
                for idx, r in enumerate(rubric_rows, 1)
            ]
        )
        st.dataframe(
            rubric_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "#": st.column_config.NumberColumn("#", width="small"),
                "Fit Score %": st.column_config.ProgressColumn(
                    "Fit Score %",
                    format="%.1f%%",
                    min_value=0,
                    max_value=100,
                ),
            },
        )
    else:
        st.caption("Rubric breakdown not available.")

    # Final Decision Buttons: Shortlist or Reject
    st.markdown("### Final Screening Decision")
    b1, b2, b3 = st.columns([1, 1, 2])
    with b1:
        if st.button(
            "✅ Final Shortlist",
            type="primary",
            key=f"final_shortlist_{record['id']}",
            use_container_width=True,
        ):
            update_candidate_status(
                record["id"],
                "Shortlisted",
                f"Final Shortlist confirmed on Resume Checker ({overall_pct:.1f}% fit).",
            )
            st.success(f"{cname} moved to Shortlisted! Reflected across Dashboard, Candidate History, Analytics, and Interview Kit (L1).")
            st.rerun()
    with b2:
        if st.button(
            "❌ Reject Candidate",
            key=f"final_reject_{record['id']}",
            use_container_width=True,
        ):
            update_candidate_status(
                record["id"],
                "Rejected",
                f"Final Reject confirmed on Resume Checker ({overall_pct:.1f}% fit).",
            )
            st.warning(f"{cname} marked as Rejected. Reflected across Dashboard, Candidate History, and Analytics.")
            st.rerun()
    with b3:
        st.caption(
            "All screened candidates are automatically saved to **Candidate History**, **Dashboard**, and **Analytics**. "
            "Shortlisted candidates appear in **Interview Kit → Technical Screening L1**."
        )

    with st.expander("Full Detailed Report & Downloads", expanded=False):
        render_candidate_report(record)


def render_resume_matcher() -> None:
    selected_id = st.session_state.get("selected_analysis_id")
    if selected_id:
        record = get_candidate_analysis(int(selected_id))
        if record:
            if st.button("← Back to Resume Checker"):
                st.session_state.pop("selected_analysis_id", None)
                st.rerun()
            _render_instant_evaluation_card(record)
            return

    st.markdown(
        "Upload a **Candidate Resume** first and provide a **Job Description (JD)** to instantly compare "
        "**10 rubrics of fit** using OpenAI, inspect **fit %**, **Hire / No-Hire feedback**, **missing skills**, "
        "and take a final **Shortlist** or **Reject** decision."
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

    left_col, right_col = st.columns([1, 1.15])

    with left_col:
        st.subheader("1. Upload Candidate Resume")
        uploaded_files = st.file_uploader(
            "Upload resume(s) (PDF, TXT, or text files)",
            accept_multiple_files=True,
            key="bulk_resume_uploader",
        )
        if uploaded_files:
            st.caption(f"{len(uploaded_files)} file(s) ready:")
            for uf in uploaded_files[:8]:
                st.caption(f"• {uf.name} ({format_file_size(uf.size)})")
            if len(uploaded_files) > 8:
                st.caption(f"...and {len(uploaded_files) - 8} more.")

        pasted_resume = st.text_area(
            "Or Paste Resume Text (Optional)",
            height=130,
            placeholder="Paste resume text here if not uploading a file...",
            key="bulk_pasted_resume",
        )
        recruiter_notes = st.text_input(
            "Recruiter Notes (Optional)",
            placeholder="e.g., L1 Screening Cohort",
            key="bulk_notes",
        )

    with right_col:
        st.subheader("2. Job Description (JD)")
        jd_text = st.text_area(
            "Paste Job Description",
            value=default_jd_text,
            height=220,
            placeholder="Paste the full job description including role title, required skills, preferred skills, experience...",
            key="bulk_jd_input",
        )
        explicit_role = st.text_input(
            "Override Role Title (Optional)",
            placeholder="Auto-observed from JD if left blank",
            key="bulk_role_override",
        )
        save_jd_chk = st.checkbox("Save this Job Description to Job Library", value=False, key="bulk_save_jd")

        if jd_text.strip():
            preview_jd = parse_job_description(jd_text, explicit_role)
            with st.expander("Observed JD Role & Requirements", expanded=False):
                st.markdown(f"**Observed Role:** {preview_jd.job_title}")
                st.markdown(
                    f"**Min Experience:** {f'{preview_jd.min_experience_years:g}+ years' if preview_jd.min_experience_years is not None else 'Not specified'}"
                )
                st.markdown(f"**Required Skills ({len(preview_jd.required_skills)}):** {', '.join(preview_jd.required_skills) or 'None detected'}")
                st.markdown(f"**Preferred Skills ({len(preview_jd.preferred_skills)}):** {', '.join(preview_jd.preferred_skills) or 'None detected'}")

    inputs: List[tuple[str, bytes]] = []
    if uploaded_files:
        for uf in uploaded_files:
            inputs.append((uf.name, uf.getvalue()))
    if pasted_resume.strip():
        inputs.append(("pasted_resume.txt", pasted_resume.strip().encode("utf-8")))

    ok_jd, err_jd = validate_jd_text(jd_text) if jd_text.strip() else (False, "")

    run_btn = st.button("Compare 10 Rubrics & Screen Now", type="primary", use_container_width=True, key="run_bulk_btn")

    # Instant automatic screening as soon as BOTH resume(s) and valid JD are present
    auto_triggered = False
    if inputs and ok_jd:
        current_sig = _compute_input_signature(inputs, jd_text, explicit_role)
        if st.session_state.get("last_auto_screen_sig") != current_sig:
            auto_triggered = True
            st.session_state["last_auto_screen_sig"] = current_sig

    if run_btn or auto_triggered:
        if not ok_jd:
            st.error(err_jd or "Please enter a valid Job Description (at least 40 characters).")
            return
        if not inputs:
            st.error("Please upload at least one resume file or paste resume text.")
            return

        saved_ids, skipped_items = _run_screening_batch(
            inputs=inputs,
            jd_text=jd_text,
            explicit_role=explicit_role,
            selected_jd_id=selected_jd_id,
            save_jd_chk=save_jd_chk,
            recruiter_notes=recruiter_notes,
        )
        st.session_state["last_batch_ids"] = saved_ids
        st.session_state["last_batch_skipped"] = skipped_items
        if saved_ids:
            st.session_state["bulk_selected_id"] = saved_ids[0]

    batch_ids = st.session_state.get("last_batch_ids", [])
    skipped = st.session_state.get("last_batch_skipped", [])

    if skipped:
        with st.expander(f"Skipped / Invalid Files ({len(skipped)})", expanded=True):
            for sk in skipped:
                st.warning(f"**{sk['file']}**: {sk['reason']}")

    if batch_ids:
        batch_records = [r for bid in batch_ids if (r := get_candidate_analysis(bid)) is not None]
        if batch_records:
            if len(batch_records) > 1:
                st.markdown("---")
                st.subheader(f"Screened Candidates Summary ({len(batch_records)})")
                df = pd.DataFrame(
                    [
                        {
                            "ID": r["id"],
                            "Candidate": r["candidate_name"],
                            "Email": r.get("candidate_email") or "—",
                            "Role (from JD)": r["target_role"],
                            "Fit %": float(r["overall_score"]),
                            "Hire / No-Hire": r.get("credibility", {}).get("hire_decision", "—"),
                            "Missing Skills": ", ".join(ms["skill"] for ms in r.get("missing_skills", [])) or "None",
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
                        "Fit %": st.column_config.ProgressColumn(
                            "Fit %",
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
                cur_idx = next((i for i, r in enumerate(batch_records) if r["id"] == cur_id), 0)
                chosen_lbl = st.selectbox(
                    "Select Screened Candidate to Review & Shortlist/Reject",
                    list(picker_map.keys()),
                    index=cur_idx,
                    key="batch_report_picker",
                )
                active_record = get_candidate_analysis(picker_map[chosen_lbl])
            else:
                active_record = batch_records[0]

            if active_record:
                _render_instant_evaluation_card(active_record)
