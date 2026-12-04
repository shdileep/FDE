from collections import Counter

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db import list_candidate_analyses


def render_analytics() -> None:
    analyses = list_candidate_analyses()
    if not analyses:
        st.info("Insufficient data for analytics. Complete at least one screening in **Bulk Screening** to populate charts.")
        return

    c1, c2 = st.columns(2)
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = c1.selectbox("Filter by Job Role", roles)
    dates = sorted({a["created_at"][:10] for a in analyses})
    date_filter = c2.selectbox("Filter by Date", ["All Dates"] + dates)

    filtered = [
        a
        for a in analyses
        if (role_filter == "All Roles" or a["target_role"] == role_filter)
        and (date_filter == "All Dates" or a["created_at"][:10] == date_filter)
    ]

    if not filtered:
        st.warning("No analyses match the selected filters.")
        return

    total = len(filtered)
    shortlisted = sum(1 for a in filtered if a.get("screening_status") == "Shortlisted")
    review_req = sum(1 for a in filtered if a.get("screening_status") == "Review Required")
    rejected = sum(1 for a in filtered if a.get("screening_status") == "Rejected")
    avg_score = sum(a["overall_score"] for a in filtered) / total

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Average Match Score", f"{avg_score:.1f}%")
    k2.metric("Shortlisted %", f"{(shortlisted / total) * 100:.1f}%", f"{shortlisted} of {total}")
    k3.metric("Review Required %", f"{(review_req / total) * 100:.1f}%", f"{review_req} of {total}")
    k4.metric("Rejected %", f"{(rejected / total) * 100:.1f}%", f"{rejected} of {total}")

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Candidate Score Distribution")
        fig_scores = px.histogram(
            x=[a["overall_score"] for a in filtered],
            nbins=10,
            labels={"x": "Match Score (%)", "y": "Candidates"},
            color_discrete_sequence=["#2563EB"],
        )
        fig_scores.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
        st.plotly_chart(fig_scores, use_container_width=True)

    with col_b:
        st.subheader("Classification Breakdown")
        status_counts = {
            "Shortlisted": shortlisted,
            "Review Required": review_req,
            "Rejected": rejected,
        }
        fig_cat = px.pie(
            names=list(status_counts.keys()),
            values=list(status_counts.values()),
            color=list(status_counts.keys()),
            color_discrete_map={
                "Shortlisted": "#16A34A",
                "Review Required": "#D97706",
                "Rejected": "#DC2626",
            },
        )
        fig_cat.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_cat, use_container_width=True)

    col_c, col_d = st.columns(2)
    with col_c:
        st.subheader("Required vs Preferred Skill Coverage")
        avg_req = sum(a.get("required_score", 0) or 0 for a in filtered) / total
        pref_vals = [a["preferred_score"] for a in filtered if a.get("preferred_score") is not None]
        avg_pref = sum(pref_vals) / len(pref_vals) if pref_vals else 0.0
        cov_df = pd.DataFrame(
            {
                "Skill Category": ["Required Skills", "Preferred Skills"],
                "Average Coverage (%)": [round(avg_req, 1), round(avg_pref, 1)],
            }
        )
        fig_cov = px.bar(
            cov_df,
            x="Skill Category",
            y="Average Coverage (%)",
            color="Skill Category",
            color_discrete_map={"Required Skills": "#2563EB", "Preferred Skills": "#0EA5E9"},
        )
        fig_cov.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), showlegend=False, plot_bgcolor="white")
        st.plotly_chart(fig_cov, use_container_width=True)

    with col_d:
        st.subheader("Most Common Missing Skills")
        missing_counter = Counter(ms["skill"] for a in filtered for ms in a.get("missing_skills", []))
        if missing_counter:
            top_miss = missing_counter.most_common(8)
            fig_miss = px.bar(
                x=[k for k, _ in top_miss],
                y=[v for _, v in top_miss],
                labels={"x": "Skill", "y": "Missing Count"},
                color_discrete_sequence=["#DC2626"],
            )
            fig_miss.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
            st.plotly_chart(fig_miss, use_container_width=True)
        else:
            st.caption("No missing skills recorded yet.")

    # Experience Alignment & Project Relevance Comparison
    st.subheader("Candidate Experience Alignment & Project Relevance")
    comp_rows = []
    for a in filtered[:15]:
        comp_rows.append(
            {
                "Candidate": a["candidate_name"],
                "Overall %": a["overall_score"],
                "Required Skills %": a.get("required_score", 0),
                "Experience %": a.get("experience_score") if a.get("experience_score") is not None else 0,
                "Project Relevance %": a.get("project_score") if a.get("project_score") is not None else 0,
            }
        )
    comp_df = pd.DataFrame(comp_rows)
    fig_comp = px.bar(
        comp_df,
        x="Candidate",
        y=["Required Skills %", "Experience %", "Project Relevance %"],
        barmode="group",
    )
    fig_comp.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
    st.plotly_chart(fig_comp, use_container_width=True)

    # Candidate-wise Evaluation Rubrics & Evidence Gaps
    st.subheader("Candidate-Wise Evaluation Rubrics & Evidence Gaps")
    for a in filtered[:10]:
        cred = a.get("credibility", {})
        ev_label = cred.get("evidence_strength", "N/A")
        with st.expander(
            f"{a['candidate_name']} — {a['target_role']} ({a['overall_score']:.1f}% · {a.get('screening_status', 'Review Required')} · Evidence: {ev_label})"
        ):
            rubric = a.get("rubric", [])
            if rubric:
                st.dataframe(rubric, use_container_width=True, hide_index=True)
            if cred:
                st.markdown(f"**Skills-only mentions (no work/project proof):** {', '.join(cred.get('skills_only_mentions', [])) or 'None'}")
                if cred.get("claims_to_verify"):
                    st.markdown("**Claims requiring verification:**")
                    for cl in cred["claims_to_verify"]:
                        st.caption(f"• {cl['project']}: {cl['verification_note']}")
                if cred.get("missing_outcomes"):
                    for mo in cred["missing_outcomes"]:
                        st.caption(f"• {mo}")
            questions = a.get("questions", [])
            if questions:
                st.markdown("**Interview Question Evaluation Criteria:**")
                for idx, q in enumerate(questions, 1):
                    st.caption(
                        f"Q{idx} ({q.get('skill_or_claim', '')}): Strong answer demonstrates → {'; '.join(q.get('strong_answer_demonstrates', []))}"
                    )
