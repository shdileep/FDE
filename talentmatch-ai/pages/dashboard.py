import plotly.express as px
import streamlit as st

from database.db import get_dashboard_metrics, get_recent_activities, list_candidate_analyses


def render_dashboard() -> None:
    metrics = get_dashboard_metrics()
    analyses = list_candidate_analyses()
    activities = get_recent_activities(limit=8)

    cols = st.columns(5)
    metric_specs = [
        ("Candidates Analyzed", str(metrics["total_candidates"])),
        ("Job Descriptions", str(metrics["total_jds"])),
        ("Strong Matches", str(metrics["strong_matches"])),
        ("Average Match Score", f"{metrics['avg_score']:.1f}%"),
        ("Questions Generated", str(metrics["total_questions"])),
    ]
    for col, (label, val) in zip(cols, metric_specs):
        with col:
            st.markdown(
                f"""
                <div class="tm-metric-card">
                    <div class="tm-metric-label">{label}</div>
                    <div class="tm-metric-value">{val}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

    if not analyses:
        st.info(
            "No candidate analyses yet. Upload a candidate resume and paste a job description in **Resume Matcher** to run your first screening."
        )
        if st.button("Analyze First Resume", type="primary"):
            st.session_state["nav_page"] = "Resume Matcher"
            st.rerun()
        return

    left, right = st.columns([1.35, 1])

    with left:
        st.subheader("Recent Candidate Analyses")
        for item in analyses[:6]:
            cat = item["match_category"]
            badge_cls = (
                "tm-badge-green"
                if cat == "Strong Match"
                else ("tm-badge-amber" if cat == "Moderate Match" else "tm-badge-red")
            )
            c1, c2 = st.columns([3.5, 1])
            with c1:
                st.markdown(
                    f"""
                    <div class="tm-card">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong>{item['candidate_name']}</strong>
                            <span class="{badge_cls}">{item['overall_score']:.1f}% · {cat}</span>
                        </div>
                        <div style="font-size:0.82rem;color:#64748B;margin-top:4px;">
                            Role: {item['target_role']} · Analyzed: {item['created_at'][:16]}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c2:
                st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
                if st.button("View Details", key=f"dash_view_{item['id']}"):
                    st.session_state["selected_analysis_id"] = item["id"]
                    st.session_state["nav_page"] = "Resume Matcher"
                    st.rerun()

    with right:
        st.subheader("Match Distribution")
        dist_data = {
            "Category": ["Strong Match", "Moderate Match", "Low Match"],
            "Count": [metrics["strong_matches"], metrics["moderate_matches"], metrics["low_matches"]],
        }
        fig = px.bar(
            dist_data,
            x="Category",
            y="Count",
            color="Category",
            color_discrete_map={
                "Strong Match": "#16A34A",
                "Moderate Match": "#D97706",
                "Low Match": "#DC2626",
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

        st.subheader("Recent Activity")
        if activities:
            for act in activities[:5]:
                st.caption(f"• {act['description']} ({act['created_at'][:16]})")
        else:
            st.caption("No recent activity logged.")
