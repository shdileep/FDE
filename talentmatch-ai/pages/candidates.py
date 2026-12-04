import streamlit as st

from database.db import delete_candidate_analysis, list_candidate_analyses
from services.export_service import build_export_filename, format_summary_txt


def render_candidates() -> None:
    analyses = list_candidate_analyses()
    if not analyses:
        st.info("No candidates analyzed yet. Run your first screening in **Resume Matcher**.")
        return

    f1, f2, f3, f4 = st.columns([1.5, 1, 1, 1])
    search_q = f1.text_input("Search Candidate", placeholder="Name or email...").strip().lower()
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = f2.selectbox("Filter by Role", roles)
    cat_filter = f3.selectbox("Match Category", ["All Categories", "Strong Match", "Moderate Match", "Low Match"])
    sort_by = f4.selectbox("Sort By", ["Newest First", "Highest Score", "Lowest Score"])

    filtered = [
        a for a in analyses
        if (not search_q or search_q in a["candidate_name"].lower() or search_q in a.get("candidate_email", "").lower())
        and (role_filter == "All Roles" or a["target_role"] == role_filter)
        and (cat_filter == "All Categories" or a["match_category"] == cat_filter)
    ]

    if sort_by == "Highest Score":
        filtered.sort(key=lambda x: x["overall_score"], reverse=True)
    elif sort_by == "Lowest Score":
        filtered.sort(key=lambda x: x["overall_score"])

    st.caption(f"Showing {len(filtered)} of {len(analyses)} candidate analyses")

    for item in filtered:
        cat = item["match_category"]
        badge_cls = (
            "tm-badge-green" if cat == "Strong Match" else ("tm-badge-amber" if cat == "Moderate Match" else "tm-badge-red")
        )
        with st.container():
            c_info, c_view, c_dl, c_del = st.columns([3.5, 1, 1.1, 1])
            with c_info:
                st.markdown(
                    f"""
                    <div class="tm-card">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong>{item['candidate_name']}</strong>
                            <span class="{badge_cls}">{item['overall_score']:.1f}% · {cat}</span>
                        </div>
                        <div style="font-size:0.82rem;color:#64748B;margin-top:4px;">
                            Role: {item['target_role']} · Date: {item['created_at'][:16]}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c_view:
                st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
                if st.button("View", key=f"cand_view_{item['id']}", use_container_width=True):
                    st.session_state["selected_analysis_id"] = item["id"]
                    st.session_state["nav_page"] = "Resume Matcher"
                    st.rerun()
            with c_dl:
                st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
                st.download_button(
                    "Summary",
                    data=format_summary_txt(item),
                    file_name=build_export_filename(item["candidate_name"], item["target_role"], "Summary", "txt"),
                    mime="text/plain",
                    key=f"cand_dl_{item['id']}",
                    use_container_width=True,
                )
            with c_del:
                st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
                confirm_key = f"confirm_del_cand_{item['id']}"
                if st.session_state.get(confirm_key):
                    if st.button("Confirm", key=f"cand_confirm_{item['id']}", type="primary", use_container_width=True):
                        delete_candidate_analysis(item["id"])
                        st.session_state.pop(confirm_key, None)
                        st.rerun()
                else:
                    if st.button("Delete", key=f"cand_del_{item['id']}", use_container_width=True):
                        st.session_state[confirm_key] = True
                        st.rerun()
