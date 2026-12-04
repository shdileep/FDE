from collections import Counter

import plotly.express as px
import streamlit as st

from database.db import list_candidate_analyses


def render_analytics() -> None:
    analyses = list_candidate_analyses()
    if not analyses:
        st.info("Insufficient data for analytics. Complete at least one analysis in **Resume Matcher** to populate charts.")
        return

    c1, c2 = st.columns(2)
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = c1.selectbox("Filter by Job Title", roles)
    dates = sorted({a["created_at"][:10] for a in analyses})
    date_filter = c2.selectbox("Filter by Date", ["All Dates"] + dates)

    filtered = [
        a for a in analyses
        if (role_filter == "All Roles" or a["target_role"] == role_filter)
        and (date_filter == "All Dates" or a["created_at"][:10] == date_filter)
    ]

    if not filtered:
        st.warning("No analyses match the selected filters.")
        return

    col_a, col_b = st.columns(2)

    with col_a:
        st.subheader("Match Score Distribution")
        fig_scores = px.histogram(
            x=[a["overall_score"] for a in filtered],
            nbins=10,
            labels={"x": "Match Score (%)", "y": "Candidates"},
            color_discrete_sequence=["#2563EB"],
        )
        fig_scores.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
        st.plotly_chart(fig_scores, use_container_width=True)

    with col_b:
        st.subheader("Match Categories")
        cat_counts = Counter(a["match_category"] for a in filtered)
        fig_cat = px.pie(
            names=list(cat_counts.keys()),
            values=list(cat_counts.values()),
            color=list(cat_counts.keys()),
            color_discrete_map={
                "Strong Match": "#16A34A",
                "Moderate Match": "#D97706",
                "Low Match": "#DC2626",
            },
        )
        fig_cat.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_cat, use_container_width=True)

    col_c, col_d = st.columns(2)

    with col_c:
        st.subheader("Most Frequently Matched Skills")
        matched_counter = Counter(m["skill"] for a in filtered for m in a.get("matched_skills", []))
        if matched_counter:
            top_m = matched_counter.most_common(8)
            fig_m = px.bar(
                x=[k for k, _ in top_m],
                y=[v for _, v in top_m],
                labels={"x": "Skill", "y": "Count"},
                color_discrete_sequence=["#16A34A"],
            )
            fig_m.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
            st.plotly_chart(fig_m, use_container_width=True)
        else:
            st.caption("No matched skills recorded yet.")

    with col_d:
        st.subheader("Most Frequently Missing Skills")
        missing_counter = Counter(ms["skill"] for a in filtered for ms in a.get("missing_skills", []))
        if missing_counter:
            top_miss = missing_counter.most_common(8)
            fig_miss = px.bar(
                x=[k for k, _ in top_miss],
                y=[v for _, v in top_miss],
                labels={"x": "Skill", "y": "Count"},
                color_discrete_sequence=["#DC2626"],
            )
            fig_miss.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
            st.plotly_chart(fig_miss, use_container_width=True)
        else:
            st.caption("No missing skills recorded yet.")

    st.subheader("Candidate Analyses Over Time")
    day_counts = Counter(a["created_at"][:10] for a in filtered)
    sorted_days = sorted(day_counts.items())
    fig_time = px.line(
        x=[d for d, _ in sorted_days],
        y=[c for _, c in sorted_days],
        markers=True,
        labels={"x": "Date", "y": "Analyses"},
        color_discrete_sequence=["#2563EB"],
    )
    fig_time.update_layout(height=250, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
    st.plotly_chart(fig_time, use_container_width=True)
