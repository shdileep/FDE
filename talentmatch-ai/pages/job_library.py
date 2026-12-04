import streamlit as st

from database.db import delete_job_description, list_job_descriptions, save_job_description
from services.jd_parser import parse_job_description
from utils.validators import validate_jd_text


def render_job_library() -> None:
    editing_id = st.session_state.get("editing_jd_id")
    jds = list_job_descriptions()
    editing_jd = next((j for j in jds if j["id"] == editing_id), None) if editing_id else None

    with st.expander("Add or Edit Job Description", expanded=bool(editing_jd) or not jds):
        with st.form("jd_library_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            job_title = c1.text_input("Job Title *", value=editing_jd["job_title"] if editing_jd else "")
            company = c2.text_input("Company Name (optional)", value=editing_jd["company_name"] if editing_jd else "")
            full_jd = st.text_area("Full Job Description *", value=editing_jd["full_jd"] if editing_jd else "", height=160)
            req_skills_str = st.text_input(
                "Required Skills (optional comma-separated; auto-extracted if left blank)",
                value=", ".join(editing_jd["required_skills"]) if editing_jd else "",
            )
            pref_skills_str = st.text_input(
                "Preferred Skills (optional comma-separated)",
                value=", ".join(editing_jd["preferred_skills"]) if editing_jd else "",
            )
            submitted = st.form_submit_button("Save Job Description", type="primary")
            if submitted:
                ok, err = validate_jd_text(full_jd)
                if not job_title.strip():
                    st.error("Job Title is required.")
                elif not ok:
                    st.error(err)
                else:
                    parsed = parse_job_description(full_jd, explicit_title=job_title)
                    req_list = [s.strip() for s in req_skills_str.split(",") if s.strip()] if req_skills_str.strip() else parsed.required_skills
                    pref_list = [s.strip() for s in pref_skills_str.split(",") if s.strip()] if pref_skills_str.strip() else parsed.preferred_skills
                    save_job_description(
                        job_title=job_title,
                        company_name=company,
                        full_jd=full_jd,
                        required_skills=req_list,
                        preferred_skills=pref_list,
                        min_experience_years=parsed.min_experience_years,
                        education_req=parsed.education_req,
                        jd_id=editing_jd["id"] if editing_jd else None,
                    )
                    st.session_state.pop("editing_jd_id", None)
                    st.success("Job description saved.")
                    st.rerun()

    st.subheader("Saved Job Descriptions")
    if not jds:
        st.info("No saved job descriptions yet.")
        return

    for jd in jds:
        with st.container():
            st.markdown(
                f"""
                <div class="tm-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <strong>{jd['job_title']}</strong>
                        <span style="font-size:0.78rem;color:#64748B;">Added: {jd['created_at'][:16]}</span>
                    </div>
                    <div style="font-size:0.82rem;color:#475569;margin-top:4px;">
                        {jd['company_name'] + ' · ' if jd['company_name'] else ''}
                        Required: {', '.join(jd['required_skills']) or 'Auto-parsed'}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            b1, b2, b3, _ = st.columns([1.2, 0.8, 0.8, 3])
            if b1.button("Reuse in Matcher", key=f"jd_reuse_{jd['id']}", type="primary"):
                st.session_state["prefill_jd"] = jd
                st.session_state.pop("selected_analysis_id", None)
                st.session_state["nav_page"] = "Resume Matcher"
                st.rerun()
            if b2.button("Edit", key=f"jd_edit_{jd['id']}"):
                st.session_state["editing_jd_id"] = jd["id"]
                st.rerun()
            if b3.button("Delete", key=f"jd_del_{jd['id']}"):
                delete_job_description(jd["id"])
                st.rerun()
