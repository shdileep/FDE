from collections import Counter

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db import list_candidate_analyses


def render_analytics() -> None:
    analyses = list_candidate_analyses()
    if not analyses:
        st.info("Insufficient data for analytics. Complete at least one screening in **Resume Checker** to populate charts.")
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
    matching_criteria_cnt = sum(
        1 for a in filtered if a.get("screening_status") == "Shortlisted" or float(a.get("overall_score", 0)) >= 75.0
    )
    avg_score = sum(a["overall_score"] for a in filtered) / total

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Total Screenings", str(total))
    k2.metric("Matching Criteria", f"{matching_criteria_cnt} of {total}", f"{(matching_criteria_cnt / total) * 100:.1f}% pass rate")
    k3.metric("Average Fit %", f"{avg_score:.1f}%")
    k4.metric("Shortlisted", f"{shortlisted}", f"{(shortlisted / total) * 100:.1f}%")
    k5.metric("Rejected", f"{rejected}", f"{(rejected / total) * 100:.1f}%")

    # Total Screenings vs Matching Criteria Chart + Classification Breakdown
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Total Screenings vs Matching Criteria")
        vs_df = pd.DataFrame(
            {
                "Category": ["Total Screenings", "Matching Criteria (>=75% / Shortlisted)", "Needs Review", "Did Not Match"],
                "Candidates": [total, matching_criteria_cnt, review_req, rejected],
            }
        )
        fig_vs = px.bar(
            vs_df,
            x="Category",
            y="Candidates",
            color="Category",
            color_discrete_map={
                "Total Screenings": "#2563EB",
                "Matching Criteria (>=75% / Shortlisted)": "#16A34A",
                "Needs Review": "#D97706",
                "Did Not Match": "#DC2626",
            },
        )
        fig_vs.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), showlegend=False, plot_bgcolor="white")
        st.plotly_chart(fig_vs, use_container_width=True)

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

    # Top People Matching Skills & Criteria
    st.subheader("Top Candidates Matching Skills & Criteria")
    top_sorted = sorted(filtered, key=lambda x: (float(x.get("overall_score", 0)), int(x.get("matched_count", 0))), reverse=True)
    top_df = pd.DataFrame(
        [
            {
                "Rank": idx,
                "Candidate": a["candidate_name"],
                "Email": a.get("candidate_email") or "—",
                "Role (from JD)": a["target_role"],
                "Fit %": float(a["overall_score"]),
                "Required Skills %": float(a.get("required_score") or 0),
                "Matched Skills": ", ".join(m["skill"] for m in a.get("matched_skills", [])[:6]) or "None",
                "Status": a.get("screening_status", "Review Required"),
            }
            for idx, a in enumerate(top_sorted[:15], 1)
        ]
    )
    st.dataframe(
        top_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Rank": st.column_config.NumberColumn("Rank", width="small"),
            "Fit %": st.column_config.ProgressColumn("Fit %", format="%.1f%%", min_value=0, max_value=100),
            "Required Skills %": st.column_config.ProgressColumn("Required Skills %", format="%.1f%%", min_value=0, max_value=100),
        },
    )

    # All Matching Criteria Analytics (10-Rubric Averages)
    rubric_totals: dict[str, list[float]] = {}
    for a in filtered:
        for r in a.get("rubric", []):
            cname = r.get("criterion", "")
            raw_s = r.get("score_num") if r.get("score_num") is not None else str(r.get("score", "")).replace("%", "").strip()
            try:
                val = float(raw_s)
            except (TypeError, ValueError):
                continue
            if cname:
                rubric_totals.setdefault(cname, []).append(val)

    if rubric_totals:
        st.subheader("All Matching Criteria Analytics (Rubric Averages)")
        rub_avg_df = pd.DataFrame(
            [
                {"Criterion": k, "Average Score (%)": round(sum(v) / len(v), 1)}
                for k, v in rubric_totals.items()
            ]
        )
        fig_rub = px.bar(
            rub_avg_df,
            x="Average Score (%)",
            y="Criterion",
            orientation="h",
            color="Average Score (%)",
            color_continuous_scale=["#DC2626", "#D97706", "#16A34A"],
            range_x=[0, 100],
        )
        fig_rub.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig_rub, use_container_width=True)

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

    # Missed Skills by Candidates (Live Post-Screening Breakdown)
    st.subheader("Missed Skills by Candidates (Live Post-Screening)")
    missed_rows = [
        {
            "Candidate": a["candidate_name"],
            "Email": a.get("candidate_email") or "—",
            "Role (from JD)": a["target_role"],
            "Fit %": float(a["overall_score"]),
            "Status": a.get("screening_status", "Review Required"),
            "Missing Count": len(a.get("missing_skills", [])),
            "Missed Skills": ", ".join(ms["skill"] for ms in a.get("missing_skills", [])) or "None",
        }
        for a in filtered
    ]
    missed_df = pd.DataFrame(missed_rows)
    st.dataframe(
        missed_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Fit %": st.column_config.ProgressColumn("Fit %", format="%.1f%%", min_value=0, max_value=100),
            "Missing Count": st.column_config.NumberColumn("Missing Count", width="small"),
        },
    )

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
