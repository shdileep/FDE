from typing import Any, Dict, List

import streamlit as st

from database.db import list_candidate_analyses
from services.export_service import build_export_filename, format_interview_kit_txt


def _render_candidate_questions(item: Dict[str, Any], key_prefix: str, expanded_default: bool = False) -> None:
    status = item.get("screening_status", "Review Required")
    with st.expander(
        f"{item['candidate_name']} — {item['target_role']} ({item['overall_score']:.1f}% · {status} · {item['created_at'][:10]})",
        expanded=expanded_default,
    ):
        st.caption(
            f"Email: {item.get('candidate_email') or 'N/A'} · "
            f"Missing Skills: {', '.join(ms['skill'] for ms in item.get('missing_skills', [])) or 'None'}"
        )
        for idx, q in enumerate(item.get("questions", []), 1):
            st.markdown(f"**L1 Technical Q{idx} ({q.get('source', 'Rule-based')}): {q.get('skill_or_claim', '')}**")
            st.write(q.get("question", ""))
            st.caption(f"Why it matters: {q.get('why_it_matters', '')}")
            if q.get("strong_answer_demonstrates"):
                st.markdown("**Evaluation Rubric — Strong answer demonstrates:**")
                for crit in q["strong_answer_demonstrates"]:
                    st.markdown(f"- {crit}")
            st.caption(f"Follow-up: {q.get('follow_up_question', '')}")
            st.code(q.get("question", ""), language="text")

        st.download_button(
            "Download Technical Screening L1 Kit (.txt)",
            data=format_interview_kit_txt(item),
            file_name=build_export_filename(item["candidate_name"], item["target_role"], "Interview_Kit_L1", "txt"),
            mime="text/plain",
            key=f"{key_prefix}_dl_{item['id']}",
        )


def render_interview_kit() -> None:
    analyses = [a for a in list_candidate_analyses() if a.get("questions")]
    if not analyses:
        st.info("No interview kits generated yet. Screen candidates in **Resume Checker** first.")
        return

    c1, c2 = st.columns(2)
    cand_q = c1.text_input("Search by Candidate", placeholder="Candidate name...").strip().lower()
    roles = ["All Roles"] + sorted({a["target_role"] for a in analyses})
    role_filter = c2.selectbox("Filter by Job Title", roles)

    filtered: List[Dict[str, Any]] = [
        a
        for a in analyses
        if (not cand_q or cand_q in a["candidate_name"].lower())
        and (role_filter == "All Roles" or a["target_role"] == role_filter)
    ]

    shortlisted = [a for a in filtered if a.get("screening_status") == "Shortlisted"]
    others = [a for a in filtered if a.get("screening_status") != "Shortlisted"]

    st.subheader(f"Technical Screening L1 — Shortlisted Candidates ({len(shortlisted)})")
    if not shortlisted:
        st.info(
            "No shortlisted candidates match the current filter. "
            "Use **✅ Final Shortlist** in **Resume Checker** (or **Candidates**) to move a candidate into **Technical Screening L1**."
        )
    else:
        for item in shortlisted:
            _render_candidate_questions(item, key_prefix="l1_short", expanded_default=len(shortlisted) == 1)

    if others:
        st.markdown("---")
        with st.expander(f"Other Screened Candidates — Review Required / Rejected ({len(others)})", expanded=False):
            for item in others:
                _render_candidate_questions(item, key_prefix="l1_other", expanded_default=False)
