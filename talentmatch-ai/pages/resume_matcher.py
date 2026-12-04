from typing import Any, Dict, List

import plotly.graph_objects as go
import streamlit as st

from database.db import (
    get_candidate_analysis,
    get_scoring_weights,
    list_job_descriptions,
    log_activity,
    save_candidate_analysis,
)
from services.export_service import (
    build_export_filename,
    format_analysis_json,
    format_interview_kit_txt,
    format_summary_markdown,
    format_summary_txt,
)
from services.jd_parser import ParsedJD, parse_job_description
from services.openai_service import generate_ai_insights
from services.question_generator import build_screening_questions
from services.resume_parser import ResumeParseError, parse_resume_file
from services.scoring_engine import calculate_match_score
from services.skill_matcher import match_skills
from services.summary_generator import build_five_line_summary
from utils.helpers import format_file_size
from utils.validators import validate_jd_text


def _render_gauge(score: float, category: str) -> None:
    bar_color = "#16A34A" if score >= 80 else ("#D97706" if score >= 60 else "#DC2626")
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": "%", "font": {"size": 36, "color": "#0F172A"}},
            title={"text": category, "font": {"size": 16, "color": bar_color}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1},
                "bar": {"color": bar_color},
                "bgcolor": "#F1F5F9",
                "steps": [
                    {"range": [0, 60], "color": "#FEE2E2"},
                    {"range": [60, 80], "color": "#FEF3C7"},
                    {"range": [80, 100], "color": "#DCFCE7"},
                ],
            },
        )
    )
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=40, b=10), paper_bgcolor="white")
    st.plotly_chart(fig, use_container_width=True)


def _render_analysis_results(record: Dict[str, Any]) -> None:
    st.markdown("---")
    st.subheader(f"Match Analysis: {record['candidate_name']} — {record['target_role']}")
    ai_badge = (
        '<span class="tm-badge-blue">AI-Generated Insights (OpenAI)</span>'
        if record.get("ai_mode") == "openai"
        else '<span class="tm-badge-amber">Rule-Based Fallback Mode</span>'
    )
    st.markdown(
        f"{ai_badge} &nbsp; <span style='font-size:0.82rem;color:#64748B;'>Screening aid only — not an automated hiring or rejection decision.</span>",
        unsafe_allow_html=True,
    )

    g_col, s_col = st.columns([1, 1.4])
    with g_col:
        _render_gauge(record["overall_score"], record["match_category"])
    with s_col:
        c1, c2, c3 = st.columns(3)
        c1.metric("Matched", record["matched_count"])
        c2.metric("Partial", record["partial_count"])
        c3.metric("Missing", record["missing_count"])

        st.markdown("**Scoring Breakdown & Formula**")
        st.caption(
            "Overall Match = (Required × 60%) + (Preferred × 15%) + (Experience × 15%) + (Project Alignment × 10%). "
            "Categories not specified in the JD are excluded and remaining weights renormalized."
        )
        comp_cols = st.columns(4)
        comp_cols[0].metric("Required", f"{record['required_score']:.0f}%")
        comp_cols[1].metric(
            "Preferred",
            f"{record['preferred_score']:.0f}%" if record.get("preferred_score") is not None else "N/A",
        )
        comp_cols[2].metric(
            "Experience",
            f"{record['experience_score']:.0f}%" if record.get("experience_score") is not None else "N/A",
        )
        comp_cols[3].metric(
            "Projects",
            f"{record['project_score']:.0f}%" if record.get("project_score") is not None else "N/A",
        )
        if record.get("ai_explanation"):
            st.info(record["ai_explanation"])

    # Recruiter-Ready 5-Line Summary
    st.markdown("### Recruiter-Ready 5-Line Summary")
    summary_text = "\n".join(record.get("summary_lines", []))
    st.code(summary_text, language="text")

    ex1, ex2, ex3, ex4 = st.columns(4)
    cname = record["candidate_name"]
    role = record["target_role"]
    with ex1:
        if st.download_button(
            "Download TXT",
            data=format_summary_txt(record),
            file_name=build_export_filename(cname, role, "Analysis", "txt"),
            mime="text/plain",
            use_container_width=True,
        ):
            log_activity("summary_exported", f"Exported TXT summary for {cname}", record.get("id"))
    with ex2:
        if st.download_button(
            "Download Markdown",
            data=format_summary_markdown(record),
            file_name=build_export_filename(cname, role, "Analysis", "md"),
            mime="text/markdown",
            use_container_width=True,
        ):
            log_activity("summary_exported", f"Exported Markdown summary for {cname}", record.get("id"))
    with ex3:
        if st.download_button(
            "Export JSON",
            data=format_analysis_json(record),
            file_name=build_export_filename(cname, role, "Analysis", "json"),
            mime="application/json",
            use_container_width=True,
        ):
            log_activity("summary_exported", f"Exported JSON analysis for {cname}", record.get("id"))
    with ex4:
        st.download_button(
            "Download Interview Kit",
            data=format_interview_kit_txt(record),
            file_name=build_export_filename(cname, role, "Interview_Kit", "txt"),
            mime="text/plain",
            use_container_width=True,
        )

    # Skills Sections (Green / Amber / Red)
    st.markdown("### Evidence-Based Skill Comparison")
    col_m, col_p, col_miss = st.columns(3)

    with col_m:
        st.markdown(f"#### Matched Skills ({len(record.get('matched_skills', []))})")
        if not record.get("matched_skills"):
            st.caption("No matched skills found.")
        for m in record.get("matched_skills", []):
            st.markdown(
                f"""
                <div class="tm-skill-matched">
                    <strong>{m['skill']}</strong> <span class="tm-badge-green">{m['match_type']} · {m['requirement_type']}</span>
                    <div style="font-size:0.8rem;color:#334155;margin-top:4px;"><strong>Section:</strong> {m['source_section']}</div>
                    <div style="font-size:0.78rem;color:#475569;margin-top:2px;">"{m['evidence_snippet']}"</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with col_p:
        st.markdown(f"#### Partial Matches ({len(record.get('partial_skills', []))})")
        if not record.get("partial_skills"):
            st.caption("No partially matched skills.")
        for p in record.get("partial_skills", []):
            st.markdown(
                f"""
                <div class="tm-skill-partial">
                    <strong>{p['skill']}</strong> <span class="tm-badge-amber">{p['requirement_type']}</span>
                    <div style="font-size:0.8rem;color:#334155;margin-top:4px;"><strong>Found:</strong> {p['evidence_snippet']}</div>
                    <div style="font-size:0.78rem;color:#92400E;margin-top:2px;"><strong>Missing:</strong> {p['missing_detail']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with col_miss:
        st.markdown(f"#### Missing Skills / Gaps ({len(record.get('missing_skills', []))})")
        if not record.get("missing_skills"):
            st.caption("No missing skills identified.")
        for ms in record.get("missing_skills", []):
            st.markdown(
                f"""
                <div class="tm-skill-missing">
                    <strong>{ms['skill']}</strong> <span class="tm-badge-red">{ms['requirement_type']}</span>
                    <div style="font-size:0.78rem;color:#7F1D1D;margin-top:4px;">{ms['missing_detail']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Experience & Project Relevance
    exp_col, proj_col = st.columns(2)
    with exp_col:
        st.markdown("### Experience Alignment")
        exp = record.get("experience_alignment", {})
        st.markdown(
            f"""
            <div class="tm-card">
                <div><strong>JD Requirement:</strong> {exp.get('required_years', 'Not specified')}</div>
                <div><strong>Candidate Evidence:</strong> {exp.get('candidate_years', 'Not explicitly stated')}</div>
                <div style="font-size:0.82rem;color:#64748B;margin-top:6px;">{exp.get('uncertainty', '')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with proj_col:
        st.markdown("### Project Relevance")
        projects = record.get("project_relevance", [])
        if not projects:
            st.caption("No distinct project section extracted from the resume.")
        for proj in projects:
            techs = ", ".join(proj.get("relevant_technologies", [])) or "General software"
            st.markdown(
                f"""
                <div class="tm-card">
                    <strong>{proj.get('project_name', 'Project')}</strong>
                    <div style="font-size:0.8rem;color:#2563EB;margin-top:2px;">Technologies: {techs}</div>
                    <div style="font-size:0.8rem;color:#475569;margin-top:4px;">{proj.get('alignment_explanation', '')}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # 3 Tailored Screening Questions
    st.markdown("### AI-Generated Screening Interview Kit (3 Questions)")
    questions = record.get("questions", [])
    for idx, q in enumerate(questions, 1):
        with st.expander(f"Q{idx}: {q.get('skill_or_claim', '')} ({q.get('source', 'Rule-based')})", expanded=True):
            st.write(q.get("question", ""))
            st.caption(f"**Why it matters:** {q.get('why_it_matters', '')}")
            st.caption("**Strong answer demonstrates:** " + "; ".join(q.get("strong_answer_demonstrates", [])))
            st.caption(f"**Follow-up:** {q.get('follow_up_question', '')}")
            st.code(q.get("question", ""), language="text")


def render_resume_matcher() -> None:
    if "uploader_key" not in st.session_state:
        st.session_state["uploader_key"] = 0

    # If navigated from Dashboard/Candidates "View Details", load that saved analysis
    selected_id = st.session_state.get("selected_analysis_id")
    if selected_id:
        saved_rec = get_candidate_analysis(selected_id)
        if saved_rec:
            if st.button("← Back to New Screening"):
                st.session_state.pop("selected_analysis_id", None)
                st.rerun()
            _render_analysis_results(saved_rec)
            return

    saved_jds = list_job_descriptions()
    prefill_jd = st.session_state.pop("prefill_jd", None)

    col_left, col_right = st.columns([1, 1.15], gap="large")

    with col_left:
        st.subheader("1. Candidate & Resume")
        cand_name = st.text_input("Candidate Name (optional — auto-extracted if omitted)", placeholder="e.g., Dileep Sai")
        cand_email = st.text_input("Candidate Email (optional)", placeholder="e.g., dileep@example.com")
        recruiter_notes = st.text_area("Recruiter Notes (optional)", height=70, placeholder="Context from sourcing or initial call...")

        uploaded_file = st.file_uploader(
            "Upload Resume (PDF or TXT)",
            type=["pdf", "txt"],
            key=f"resume_uploader_{st.session_state['uploader_key']}",
            help="Text-based PDF or UTF-8 TXT up to 10 MB. Scanned/image-only PDFs are detected safely.",
        )

        if uploaded_file is not None:
            raw_bytes = uploaded_file.getvalue()
            st.markdown(
                f"<div class='tm-card'><strong>{uploaded_file.name}</strong> · {format_file_size(len(raw_bytes))}</div>",
                unsafe_allow_html=True,
            )
            if st.button("Remove / Replace Resume", key="remove_resume_btn"):
                st.session_state["uploader_key"] += 1
                st.rerun()

    with col_right:
        st.subheader("2. Job Description")
        if saved_jds:
            jd_options = ["-- Paste a new JD --"] + [f"#{j['id']}: {j['job_title']}" for j in saved_jds]
            selected_jd_label = st.selectbox("Reuse from Job Library (optional)", jd_options)
            if selected_jd_label != "-- Paste a new JD --":
                chosen_id = int(selected_jd_label.split(":")[0].lstrip("#"))
                chosen = next((j for j in saved_jds if j["id"] == chosen_id), None)
                if chosen:
                    prefill_jd = chosen

        default_title = prefill_jd["job_title"] if prefill_jd else ""
        default_jd_text = prefill_jd["full_jd"] if prefill_jd else ""

        target_role_input = st.text_input("Target Job Title", value=default_title, placeholder="e.g., Senior Backend Engineer")
        jd_text = st.text_area(
            "Paste Full Job Description",
            value=default_jd_text,
            height=210,
            placeholder="Paste requirements, preferred skills, responsibilities, and experience...",
        )

        # Live JD extraction + recruiter override editor
        if jd_text.strip():
            preview_jd = parse_job_description(jd_text, explicit_title=target_role_input)
            with st.expander("Review / Edit Extracted JD Requirements", expanded=False):
                req_edit = st.text_input(
                    "Required Skills (comma-separated)",
                    value=", ".join(preview_jd.required_skills),
                )
                pref_edit = st.text_input(
                    "Preferred Skills (comma-separated)",
                    value=", ".join(preview_jd.preferred_skills),
                )
                min_exp_edit = st.number_input(
                    "Minimum Years Experience (0 if not specified)",
                    min_value=0.0,
                    max_value=30.0,
                    value=float(preview_jd.min_experience_years or 0.0),
                    step=0.5,
                )
        else:
            req_edit = ""
            pref_edit = ""
            min_exp_edit = 0.0

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
    analyze_clicked = st.button("Analyze Candidate", type="primary", use_container_width=True)

    if analyze_clicked:
        if uploaded_file is None:
            st.error("Please upload a candidate resume (.pdf or .txt) before analyzing.")
            return

        jd_ok, jd_err = validate_jd_text(jd_text)
        if not jd_ok:
            st.error(jd_err)
            return

        with st.status("Running TalentMatch AI screening pipeline...", expanded=True) as status:
            st.write("1/5 Validating and extracting resume text...")
            try:
                parsed_resume = parse_resume_file(uploaded_file.name, uploaded_file.getvalue())
            except ResumeParseError as exc:
                status.update(label="Resume validation failed", state="error")
                st.error(str(exc))
                return

            log_activity("resume_uploaded", f"Uploaded resume: {uploaded_file.name}")

            st.write("2/5 Parsing job description requirements...")
            parsed_jd = parse_job_description(jd_text, explicit_title=target_role_input)
            if req_edit.strip():
                parsed_jd.required_skills = [s.strip() for s in req_edit.split(",") if s.strip()]
            if pref_edit.strip():
                parsed_jd.preferred_skills = [s.strip() for s in pref_edit.split(",") if s.strip()]
            if min_exp_edit > 0:
                parsed_jd.min_experience_years = min_exp_edit

            st.write("3/5 Running deterministic skill matching & weighted scoring...")
            match_res = match_skills(parsed_resume, parsed_jd.required_skills, parsed_jd.preferred_skills)
            weights = get_scoring_weights()
            score_res = calculate_match_score(parsed_resume, parsed_jd, match_res, weights=weights)

            final_name = cand_name.strip() or parsed_resume.candidate_name or "Unnamed Candidate"
            final_email = cand_email.strip() or parsed_resume.email

            st.write("4/5 Generating screening questions & recruiter summary...")
            ai_schema, ai_mode, ai_msg = generate_ai_insights(
                parsed_resume, parsed_jd, match_res, score_res, final_name
            )
            questions = build_screening_questions(parsed_resume, parsed_jd, match_res, ai_schema)
            summary_lines = build_five_line_summary(final_name, parsed_jd, match_res, score_res, ai_schema)

            st.write("5/5 Saving analysis to database history...")
            record: Dict[str, Any] = {
                "candidate_name": final_name,
                "candidate_email": final_email,
                "target_role": parsed_jd.job_title,
                "recruiter_notes": recruiter_notes.strip(),
                "resume_filename": uploaded_file.name,
                "resume_text_excerpt": parsed_resume.normalized_text[:1500],
                "jd_id": prefill_jd["id"] if prefill_jd else None,
                "jd_text_excerpt": parsed_jd.raw_text[:1500],
                "overall_score": score_res.overall_score,
                "match_category": score_res.match_category,
                "required_score": score_res.required_score,
                "preferred_score": score_res.preferred_score,
                "experience_score": score_res.experience_score,
                "project_score": score_res.project_score,
                "matched_count": score_res.matched_count,
                "partial_count": score_res.partial_count,
                "missing_count": score_res.missing_count,
                "matched_skills": [vars(m) for m in match_res.matched],
                "partial_skills": [vars(p) for p in match_res.partial],
                "missing_skills": [vars(ms) for ms in match_res.missing],
                "experience_alignment": score_res.experience_alignment,
                "project_relevance": score_res.project_relevance,
                "questions": questions,
                "summary_lines": summary_lines,
                "weights": weights,
                "ai_mode": ai_mode,
                "ai_explanation": ai_schema.alignment_explanation if ai_schema else ai_msg,
            }
            record["id"] = save_candidate_analysis(record)
            st.session_state["last_analysis_record"] = record
            status.update(label=f"Analysis complete — {score_res.overall_score:.1f}% ({score_res.match_category})", state="complete")

    if "last_analysis_record" in st.session_state:
        _render_analysis_results(st.session_state["last_analysis_record"])
