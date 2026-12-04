import streamlit as st

from database.db import list_candidate_analyses
from services.export_service import build_export_filename, format_interview_kit_txt


def render_interview_kit() -> None:
    analyses = [a for a in list_candidate_analyses() if a.get("questions")]
    if not analyses:
        st.info("No interview kits generated yet. Screen candidates in **Bulk Screening** first.")
        return

    c1, c2 = st.columns(2)
    cand_q = c1.text_input("Search by Candidate", placeholder="Candidate name...").strip().lower()
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = c2.selectbox("Filter by Job Title", roles)

    filtered = [
        a for a in analyses
        if (not cand_q or cand_q in a["candidate_name"].lower())
        and (role_filter == "All Roles" or a["target_role"] == role_filter)
    ]

    for item in filtered:
        with st.expander(
            f"{item['candidate_name']} — {item['target_role']} ({item['overall_score']:.0f}% · {item['created_at'][:10]})",
            expanded=len(filtered) == 1,
        ):
            for idx, q in enumerate(item.get("questions", []), 1):
                st.markdown(f"**Q{idx} ({q.get('source', 'Rule-based')}): {q.get('skill_or_claim', '')}**")
                st.write(q.get("question", ""))
                st.caption(f"Why it matters: {q.get('why_it_matters', '')}")
                if q.get("strong_answer_demonstrates"):
                    st.markdown("**Evaluation Rubric — Strong answer demonstrates:**")
                    for crit in q["strong_answer_demonstrates"]:
                        st.markdown(f"- {crit}")
                st.caption(f"Follow-up: {q.get('follow_up_question', '')}")
                st.code(q.get("question", ""), language="text")

            st.download_button(
                "Download Interview Kit (.txt)",
                data=format_interview_kit_txt(item),
                file_name=build_export_filename(item["candidate_name"], item["target_role"], "Interview_Kit", "txt"),
                mime="text/plain",
                key=f"kit_dl_{item['id']}",
            )
