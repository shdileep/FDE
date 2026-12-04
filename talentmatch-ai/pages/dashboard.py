import pandas as pd
import plotly.express as px
import streamlit as st

from database.db import (
    get_candidate_analysis,
    get_dashboard_metrics,
    get_recent_activities,
    list_candidate_analyses,
)
from pages.candidate_report import render_candidate_report


def render_dashboard() -> None:
    metrics = get_dashboard_metrics()
    analyses = list_candidate_analyses()
    activities = get_recent_activities(limit=6)

    # Three live metric cards at the top (Total Candidates, Shortlisted, Rejected)
    cols = st.columns(3)
    metric_specs = [
        ("Total Candidates", str(metrics["total_candidates"]), "Unique analyzed candidates"),
        ("Shortlisted", str(metrics["shortlisted_count"]), "Meets shortlist threshold or approved"),
        ("Rejected", str(metrics["rejected_count"]), "Below review threshold or rejected"),
    ]
    for col, (label, val, sub) in zip(cols, metric_specs):
        with col:
            st.markdown(
                f"""
                <div class="tm-metric-card">
                    <div class="tm-metric-label">{label}</div>
                    <div class="tm-metric-value">{val}</div>
                    <div style="font-size:0.78rem;color:#64748B;margin-top:4px;">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

    if not analyses:
        st.info(
            "No candidate analyses yet. Upload a resume and Job Description in **Resume Checker** to run your first instant 10-rubric screening."
        )
        if st.button("Open Resume Checker", type="primary"):
            st.session_state["nav_page"] = "Resume Checker"
            st.rerun()
        return

    # Searchable, filterable Candidate Screening Table
    st.subheader("Candidate Screening Table")
    f1, f2, f3 = st.columns([1.8, 1, 1])
    search_q = f1.text_input(
        "Search Candidate",
        placeholder="Search by name, email, phone, or role...",
        key="dash_search",
    ).strip().lower()
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = f2.selectbox("Filter by Job Role", roles, key="dash_role_filter")
    status_filter = f3.selectbox(
        "Filter by Status",
        ["All Statuses", "Shortlisted", "Review Required", "Rejected"],
        key="dash_status_filter",
    )

    filtered = [
        a
        for a in analyses
        if (
            not search_q
            or search_q in a["candidate_name"].lower()
            or search_q in a.get("candidate_email", "").lower()
            or search_q in a.get("candidate_phone", "").lower()
            or search_q in a.get("target_role", "").lower()
        )
        and (role_filter == "All Roles" or a["target_role"] == role_filter)
        and (status_filter == "All Statuses" or a.get("screening_status") == status_filter)
    ]

    if filtered:
        table_df = pd.DataFrame(
            [
                {
                    "ID": a["id"],
                    "Candidate Profile": a["candidate_name"],
                    "Email": a.get("candidate_email") or "—",
                    "Role (from JD)": a["target_role"],
                    "Fit %": float(a["overall_score"]),
                    "Hire / No-Hire": a.get("credibility", {}).get("hire_decision", "—"),
                    "Missing Skills": ", ".join(ms["skill"] for ms in a.get("missing_skills", [])) or "None",
                    "Status": a.get("screening_status", "Review Required"),
                }
                for a in filtered
            ]
        )

        event = st.dataframe(
            table_df.drop(columns=["ID"]),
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
        selected_rows = event.selection.rows if event and hasattr(event, "selection") else []
        if selected_rows:
            chosen_id = int(table_df.iloc[selected_rows[0]]["ID"])
            st.session_state["dash_selected_id"] = chosen_id

        # Quick selector fallback for accessibility
        options_map = {
            f"{a['candidate_name']} — {a['target_role']} ({a['overall_score']:.1f}% · {a.get('screening_status', 'Review Required')})": a["id"]
            for a in filtered
        }
        sel_label = st.selectbox(
            "Open Candidate Evaluation Report (or click a row above)",
            ["— Select a candidate —"] + list(options_map.keys()),
            key="dash_candidate_picker",
        )
        if sel_label != "— Select a candidate —":
            st.session_state["dash_selected_id"] = options_map[sel_label]
    else:
        st.warning("No candidates match your current search or filters.")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Overview Charts & Recent Activity
    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Screening Status Breakdown")
        dist_data = {
            "Status": ["Shortlisted", "Review Required", "Rejected"],
            "Count": [
                metrics["shortlisted_count"],
                metrics["review_required_count"],
                metrics["rejected_count"],
            ],
        }
        fig = px.bar(
            dist_data,
            x="Status",
            y="Count",
            color="Status",
            color_discrete_map={
                "Shortlisted": "#16A34A",
                "Review Required": "#D97706",
                "Rejected": "#DC2626",
            },
        )
        fig.update_layout(
            height=260,
            margin=dict(l=10, r=10, t=10, b=10),
            showlegend=False,
            plot_bgcolor="white",
            paper_bgcolor="white",
        )
        st.plotly_chart(fig, use_container_width=True)

    with right:
        st.subheader("Pipeline Summary")
        st.metric("Average Match Score", f"{metrics['avg_score']:.1f}%")
        st.metric("Review Required", str(metrics["review_required_count"]))
        st.markdown("**Recent Activity**")
        if activities:
            for act in activities[:4]:
                st.caption(f"• {act['description']} ({act['created_at'][:16]})")
        else:
            st.caption("No recent activity logged.")

    # Render selected candidate full report if chosen
    selected_id = st.session_state.get("dash_selected_id")
    if selected_id:
        record = get_candidate_analysis(int(selected_id))
        if record:
            render_candidate_report(record)
