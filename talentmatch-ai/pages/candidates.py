import pandas as pd
import streamlit as st

from database.db import (
    delete_candidate_analysis,
    get_candidate_analysis,
    list_candidate_analyses,
    update_candidate_status,
)
from pages.candidate_report import render_candidate_report, status_badge_html
from services.export_service import (
    build_export_filename,
    format_candidate_report_pdf,
    format_summary_txt,
)


def render_candidates() -> None:
    selected_id = st.session_state.get("cand_selected_id")
    if selected_id:
        record = get_candidate_analysis(int(selected_id))
        if record:
            if st.button("← Back to All Candidates"):
                st.session_state.pop("cand_selected_id", None)
                st.rerun()
            render_candidate_report(record)
            return

    analyses = list_candidate_analyses()
    if not analyses:
        st.info("No candidate history yet. Upload a resume and JD in **Resume Checker** to screen your first candidate.")
        return

    f1, f2, f3, f4, f5 = st.columns([1.4, 1, 1, 0.9, 1])
    search_q = f1.text_input("Search Candidate", placeholder="Name, email, phone, or skill...").strip().lower()
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = f2.selectbox("Filter by Role", roles)
    status_filter = f3.selectbox(
        "Status",
        ["All Statuses", "Shortlisted", "Review Required", "Rejected"],
    )
    min_score = f4.number_input("Min Score %", min_value=0, max_value=100, value=0, step=5)
    sort_by = f5.selectbox("Sort By", ["Newest First", "Highest Score", "Lowest Score"])

    filtered = []
    for a in analyses:
        skill_text = " ".join(m["skill"].lower() for m in a.get("matched_skills", []))
        if search_q and not (
            search_q in a["candidate_name"].lower()
            or search_q in a.get("candidate_email", "").lower()
            or search_q in a.get("candidate_phone", "").lower()
            or search_q in skill_text
        ):
            continue
        if role_filter != "All Roles" and a["target_role"] != role_filter:
            continue
        if status_filter != "All Statuses" and a.get("screening_status") != status_filter:
            continue
        if float(a["overall_score"]) < float(min_score):
            continue
        filtered.append(a)

    if sort_by == "Highest Score":
        filtered.sort(key=lambda x: x["overall_score"], reverse=True)
    elif sort_by == "Lowest Score":
        filtered.sort(key=lambda x: x["overall_score"])

    st.caption(f"Showing {len(filtered)} of {len(analyses)} candidate analyses")

    if not filtered:
        st.warning("No candidates match the selected filters.")
        return

    # Automatic Candidate History Table
    st.subheader("Candidate Automatic History")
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
                "Screened At": a.get("created_at", "")[:16],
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
    sel_rows = event.selection.rows if event and hasattr(event, "selection") else []
    if sel_rows:
        st.session_state["cand_selected_id"] = int(table_df.iloc[sel_rows[0]]["ID"])
        st.rerun()

    st.markdown("### Candidate Actions")
    for item in filtered:
        status = item.get("screening_status", "Review Required")
        badge_html = status_badge_html(status)
        with st.container():
            c_info, c_status, c_view, c_dl, c_del = st.columns([3.0, 1.3, 0.9, 1.0, 0.9])
            with c_info:
                st.markdown(
                    f"""
                    <div class="tm-card">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong>{item['candidate_name']}</strong>
                            <span>{badge_html} &nbsp; <strong>{item['overall_score']:.1f}%</strong></span>
                        </div>
                        <div style="font-size:0.82rem;color:#64748B;margin-top:4px;">
                            Role: {item['target_role']} · Email: {item.get('candidate_email') or 'N/A'} · Phone: {item.get('candidate_phone') or 'N/A'}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c_status:
                status_opts = ["Shortlisted", "Review Required", "Rejected"]
                cur_idx = status_opts.index(status) if status in status_opts else 1
                chosen = st.selectbox(
                    "Status",
                    status_opts,
                    index=cur_idx,
                    key=f"cand_stat_{item['id']}",
                    label_visibility="collapsed",
                )
                if chosen != status:
                    update_candidate_status(item["id"], chosen, f"Manually moved to {chosen}.")
                    st.rerun()
            with c_view:
                if st.button("Report", key=f"cand_view_{item['id']}", use_container_width=True):
                    st.session_state["cand_selected_id"] = item["id"]
                    st.rerun()
            with c_dl:
                st.download_button(
                    "PDF",
                    data=format_candidate_report_pdf(item),
                    file_name=build_export_filename(item["candidate_name"], item["target_role"], "Report", "pdf"),
                    mime="application/pdf",
                    key=f"cand_dl_pdf_{item['id']}",
                    use_container_width=True,
                )
            with c_del:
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
