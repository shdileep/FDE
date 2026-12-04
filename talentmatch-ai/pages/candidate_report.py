from typing import Any, Dict

import plotly.graph_objects as go
import streamlit as st

from database.db import log_activity, update_candidate_status
from services.export_service import (
    build_export_filename,
    format_analysis_json,
    format_candidate_report_pdf,
    format_interview_kit_txt,
    format_summary_markdown,
    format_summary_txt,
)


def status_badge_html(status: str) -> str:
    if status == "Shortlisted":
        return '<span class="tm-badge-green">Shortlisted</span>'
    if status == "Review Required":
        return '<span class="tm-badge-amber">Review Required</span>'
    return '<span class="tm-badge-red">Rejected</span>'


def _render_gauge(score: float, status: str) -> None:
    bar_color = "#16A34A" if status == "Shortlisted" else ("#D97706" if status == "Review Required" else "#DC2626")
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": "%", "font": {"size": 36, "color": "#0F172A"}},
            title={"text": status, "font": {"size": 16, "color": bar_color}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1},
                "bar": {"color": bar_color},
                "bgcolor": "#F1F5F9",
                "steps": [
                    {"range": [0, 50], "color": "#FEE2E2"},
                    {"range": [50, 75], "color": "#FEF3C7"},
                    {"range": [75, 100], "color": "#DCFCE7"},
                ],
            },
        )
    )
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=40, b=10), paper_bgcolor="white")
    st.plotly_chart(fig, use_container_width=True)


def render_candidate_report(record: Dict[str, Any]) -> None:
    """Render the full evaluation report for a single candidate record."""
    st.markdown("---")
    cname = record.get("candidate_name", "Candidate")
    role = record.get("target_role", "Target Role")
    status = record.get("screening_status", "Review Required")
    email = record.get("candidate_email") or "Not provided"
    phone = record.get("candidate_phone") or "Not provided"

    h_left, h_right = st.columns([3, 1.4])
    with h_left:
        st.subheader(f"Candidate Report: {cname}")
        st.markdown(
            f"**Role:** {role} &nbsp;|&nbsp; **Email:** {email} &nbsp;|&nbsp; **Phone:** {phone}"
        )
        ai_badge = (
            '<span class="tm-badge-blue">AI Insights (OpenAI)</span>'
            if record.get("ai_mode") == "openai"
            else '<span class="tm-badge-amber">Deterministic Rule-Based Mode</span>'
        )
        override_note = " (Manual Override)" if record.get("status_overridden") else ""
        st.markdown(
            f"{status_badge_html(status)}{override_note} &nbsp; {ai_badge} &nbsp; "
            "<span style='font-size:0.8rem;color:#64748B;'>Screening workflow label — not an automated hiring decision.</span>",
            unsafe_allow_html=True,
        )

    with h_right:
        if record.get("id"):
            status_options = ["Shortlisted", "Review Required", "Rejected"]
            cur_idx = status_options.index(status) if status in status_options else 1
            new_status = st.selectbox(
                "Override Classification",
                status_options,
                index=cur_idx,
                key=f"override_status_{record['id']}",
            )
            if st.button("Save Status", key=f"save_status_{record['id']}", use_container_width=True):
                update_candidate_status(
                    record["id"],
                    new_status,
                    f"Manually updated to {new_status} by recruiter.",
                )
                st.success(f"Status updated to {new_status}.")
                st.rerun()

    if record.get("classification_reason"):
        st.caption(f"**Classification Rationale:** {record['classification_reason']}")

    g_col, s_col = st.columns([1, 1.5])
    with g_col:
        _render_gauge(record.get("overall_score", 0.0), status)
    with s_col:
        c1, c2, c3 = st.columns(3)
        c1.metric("Matched Skills", record.get("matched_count", 0))
        c2.metric("Partial Skills", record.get("partial_count", 0))
        c3.metric("Missing Skills", record.get("missing_count", 0))

        comp_cols = st.columns(4)
        comp_cols[0].metric("Required", f"{record.get('required_score', 0):.0f}%")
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

    # 5-Line Recruiter Summary & Exports
    st.markdown("### 5-Line Recruiter Summary & Export")
    summary_text = "\n".join(record.get("summary_lines", []))
    st.code(summary_text, language="text")

    ex1, ex2, ex3, ex4 = st.columns(4)
    with ex1:
        if st.download_button(
            "Download PDF Report",
            data=format_candidate_report_pdf(record),
            file_name=build_export_filename(cname, role, "Report", "pdf"),
            mime="application/pdf",
            key=f"dl_pdf_{record.get('id', cname)}",
            use_container_width=True,
        ):
            log_activity("summary_exported", f"Exported PDF report for {cname}", record.get("id"))
    with ex2:
        if st.download_button(
            "Download TXT Summary",
            data=format_summary_txt(record),
            file_name=build_export_filename(cname, role, "Summary", "txt"),
            mime="text/plain",
            key=f"dl_txt_{record.get('id', cname)}",
            use_container_width=True,
        ):
            log_activity("summary_exported", f"Exported TXT summary for {cname}", record.get("id"))
    with ex3:
        st.download_button(
            "Download Markdown",
            data=format_summary_markdown(record),
            file_name=build_export_filename(cname, role, "Analysis", "md"),
            mime="text/markdown",
            key=f"dl_md_{record.get('id', cname)}",
            use_container_width=True,
        )
    with ex4:
        st.download_button(
            "Download JSON",
            data=format_analysis_json(record),
            file_name=build_export_filename(cname, role, "Analysis", "json"),
            mime="application/json",
            key=f"dl_json_{record.get('id', cname)}",
            use_container_width=True,
        )

    # Detailed Evaluation Rubric
    st.markdown("### Detailed Evaluation Rubric")
    rubric = record.get("rubric", [])
    if rubric:
        st.dataframe(rubric, use_container_width=True, hide_index=True)
    else:
        st.caption("Rubric details not available for this legacy record.")

    # Strengths, Gaps & Recommendation
    sg1, sg2 = st.columns(2)
    with sg1:
        st.markdown("### Strengths")
        for s in record.get("strengths", []):
            st.markdown(f"- {s}")
    with sg2:
        st.markdown("### Gaps")
        for g in record.get("gaps", []):
            st.markdown(f"- {g}")
    if record.get("recommendation"):
        st.success(f"**Recruiter Recommendation:** {record['recommendation']}")

    # Tabs for Deep Dive
    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Skills & Evidence",
            "Credibility & Evidence Check",
            "Experience, Education & Projects",
            "Interview Questions & Rubrics",
        ]
    )

    with tab1:
        st.markdown("#### Matched Skills (Verified in Resume)")
        matched_skills = record.get("matched_skills", [])
        if matched_skills:
            for item in matched_skills:
                st.markdown(
                    f"""
                    <div class="tm-skill-matched">
                        <strong>{item['skill']}</strong> · <span class="tm-badge-green">{item['requirement_type']} · {item['match_type']}</span>
                        <div style="font-size:0.84rem;color:#334155;margin-top:4px;">
                            <strong>Evidence ({item['source_section']}):</strong> {item['evidence_snippet']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No matched skills found.")

        st.markdown("#### Partially Matched Skills (Needs Verification)")
        partial_skills = record.get("partial_skills", [])
        if partial_skills:
            for item in partial_skills:
                st.markdown(
                    f"""
                    <div class="tm-skill-partial">
                        <strong>{item['skill']}</strong> · <span class="tm-badge-amber">{item['requirement_type']} · Partial</span>
                        <div style="font-size:0.84rem;color:#334155;margin-top:4px;">
                            <strong>Resume mention ({item.get('source_section', 'Skills')}):</strong> {item.get('evidence_snippet', '')}<br>
                            <strong>Missing detail:</strong> {item.get('missing_detail', '')}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No partially matched skills.")

        st.markdown("#### Missing Skills")
        missing_skills = record.get("missing_skills", [])
        if missing_skills:
            for item in missing_skills:
                st.markdown(
                    f"""
                    <div class="tm-skill-missing">
                        <strong>{item['skill']}</strong> · <span class="tm-badge-red">{item['requirement_type']} · Missing</span>
                        <div style="font-size:0.84rem;color:#334155;margin-top:4px;">{item.get('reason', '')}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No missing skills.")

    with tab2:
        cred = record.get("credibility", {})
        if not cred:
            st.caption("Evidence strength analysis not available for this record.")
        else:
            strength_label = cred.get("evidence_strength", "Moderate Evidence")
            badge_cls = (
                "tm-badge-green"
                if strength_label == "Strong Evidence"
                else ("tm-badge-amber" if strength_label == "Moderate Evidence" else "tm-badge-red")
            )
            st.markdown(
                f"**Evidence Strength:** <span class='{badge_cls}'>{strength_label}</span> "
                "<span style='font-size:0.8rem;color:#64748B;'>(Objective evidence check — not a judgment of character)</span>",
                unsafe_allow_html=True,
            )

            c_left, c_right = st.columns(2)
            with c_left:
                st.markdown("**Skills Supported by Experience/Projects**")
                sup = cred.get("supported_skills", [])
                st.write(", ".join(sup) if sup else "None detected")

                st.markdown("**Skills Mentioned Only in Skills Section**")
                so = cred.get("skills_only_mentions", [])
                st.write(", ".join(so) if so else "None")

            with c_right:
                st.markdown("**Repeated Keywords Without Supporting Evidence**")
                rk = cred.get("repeated_keywords", [])
                if rk:
                    for r_item in rk:
                        st.markdown(f"- **{r_item['skill']}** ({r_item['occurrences']}x): {r_item['note']}")
                else:
                    st.caption("No excessive keyword repetition detected.")

                st.markdown("**Duplicate Phrases**")
                dp = cred.get("duplicate_phrases", [])
                if dp:
                    for d_item in dp:
                        st.markdown(f"- Repeated {d_item['count']}x: _{d_item['phrase']}_")
                else:
                    st.caption("No duplicate phrases detected.")

            st.markdown("**Project Claims Requiring Verification**")
            ctv = cred.get("claims_to_verify", [])
            if ctv:
                for cl in ctv:
                    st.warning(f"**{cl['project']}**: {cl['verification_note']}")
            else:
                st.caption("No unsubstantiated broad project claims flagged.")

            st.markdown("**Measurable Outcomes Check**")
            mo = cred.get("missing_outcomes", [])
            if mo:
                for m_item in mo:
                    st.info(m_item)
            else:
                st.success("Quantifiable outcomes/metrics found in experience or projects.")

    with tab3:
        exp = record.get("experience_alignment", {})
        st.markdown("#### Experience Alignment")
        e1, e2, e3 = st.columns(3)
        e1.metric("JD Requirement", exp.get("required_years", "Not specified"))
        e2.metric("Candidate Stated", exp.get("candidate_years", "Not explicitly stated"))
        e3.metric("Work Section", "Present" if exp.get("has_work_experience") else "Not found")
        if exp.get("uncertainty"):
            st.warning(exp["uncertainty"])

        if record.get("education_summary"):
            st.markdown("#### Education")
            st.write(record["education_summary"])

        st.markdown("#### Project Relevance")
        projects = record.get("project_relevance", [])
        if projects:
            for proj in projects:
                techs = ", ".join(proj.get("relevant_technologies", [])) or "No direct JD stack match"
                st.markdown(
                    f"""
                    <div class="tm-card">
                        <strong>{proj['project_name']}</strong>
                        <div style="font-size:0.84rem;color:#475569;margin-top:4px;">
                            <strong>Matched Tech:</strong> {techs}<br>
                            <strong>Evidence:</strong> {proj.get('evidence', '')}<br>
                            <strong>Assessment:</strong> {proj.get('alignment_explanation', '')}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No dedicated projects extracted from the resume.")

    with tab4:
        st.markdown("#### Tailored Screening Questions & Evaluation Rubrics")
        for idx, q in enumerate(record.get("questions", []), 1):
            with st.expander(f"Q{idx}: {q.get('skill_or_claim', 'Screening Question')}", expanded=True):
                st.markdown(f"**Question:** {q.get('question', '')}")
                st.markdown(f"**Why it matters:** {q.get('why_it_matters', '')}")
                st.markdown("**Evaluation Rubric — Strong Answer Demonstrates:**")
                for bullet in q.get("strong_answer_demonstrates", []):
                    st.markdown(f"- {bullet}")
                st.markdown(f"**Follow-up Probe:** {q.get('follow_up_question', '')}")

        st.download_button(
            "Download Interview Kit (TXT)",
            data=format_interview_kit_txt(record),
            file_name=build_export_filename(cname, role, "Interview_Kit", "txt"),
            mime="text/plain",
            key=f"dl_kit_{record.get('id', cname)}",
        )
