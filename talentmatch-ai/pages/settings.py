import streamlit as st

from config import APP_VERSION, MAX_UPLOAD_MB, get_openai_model, is_openai_configured
from database.db import (
    get_classification_thresholds,
    get_scoring_weights,
    save_classification_thresholds,
    save_scoring_weights,
)
from utils.validators import validate_scoring_weights


def render_settings() -> None:
    st.subheader("OpenAI Integration Status")
    connected = is_openai_configured()
    status_badge = (
        '<span class="tm-badge-green">Connected (API key detected in environment)</span>'
        if connected
        else '<span class="tm-badge-amber">Not Connected — Deterministic Fallback Active</span>'
    )
    st.markdown(status_badge, unsafe_allow_html=True)
    st.markdown(f"**Selected Model:** `{get_openai_model()}` &nbsp;|&nbsp; **Max Upload Size:** `{MAX_UPLOAD_MB} MB` &nbsp;|&nbsp; **Version:** `{APP_VERSION}`")

    with st.expander("API Key Configuration Instructions", expanded=not connected):
        st.markdown(
            """
            1. Copy `.env.example` to `.env` in the `talentmatch-ai/` directory.
            2. Set `OPENAI_API_KEY=sk-...` and optionally `OPENAI_MODEL=gpt-5.4-mini`.
            3. Restart `streamlit run app.py`.

            *For security, API keys are read strictly on the backend via environment variables and are never displayed or stored in frontend code.*
            """
        )

    st.markdown("---")
    st.subheader("Configurable Scoring Weights")
    st.caption("Weights must sum to 100%. Categories missing from a JD are automatically excluded and renormalized.")

    current_weights = get_scoring_weights()
    with st.form("weights_form"):
        c1, c2, c3, c4 = st.columns(4)
        w_req = c1.number_input("Required Skills (%)", min_value=0, max_value=100, value=current_weights["required_skills"], step=5)
        w_pref = c2.number_input("Preferred Skills (%)", min_value=0, max_value=100, value=current_weights["preferred_skills"], step=5)
        w_exp = c3.number_input("Experience (%)", min_value=0, max_value=100, value=current_weights["experience"], step=5)
        w_proj = c4.number_input("Project Alignment (%)", min_value=0, max_value=100, value=current_weights["project_alignment"], step=5)

        if st.form_submit_button("Save Scoring Weights", type="primary"):
            new_weights = {
                "required_skills": int(w_req),
                "preferred_skills": int(w_pref),
                "experience": int(w_exp),
                "project_alignment": int(w_proj),
            }
            ok, err = validate_scoring_weights(new_weights)
            if not ok:
                st.error(err)
            else:
                save_scoring_weights(new_weights)
                st.success("Scoring weights updated.")

    st.markdown("---")
    st.subheader("Configurable Classification Thresholds")
    st.caption(
        "Automatic workflow classification labels (screening aid only — recruiters can override any candidate manually)."
    )
    cur_thresh = get_classification_thresholds()
    with st.form("thresholds_form"):
        t1, t2 = st.columns(2)
        s_min = t1.number_input(
            "Shortlisted Minimum Score (%)",
            min_value=1,
            max_value=100,
            value=cur_thresh["shortlist_min"],
            step=5,
        )
        r_min = t2.number_input(
            "Review Required Minimum Score (%)",
            min_value=0,
            max_value=99,
            value=cur_thresh["review_min"],
            step=5,
        )
        st.caption(
            f"Current bands: **Shortlisted** ≥ {int(s_min)}% | "
            f"**Review Required** {int(r_min)}%–{int(s_min) - 1}% | "
            f"**Rejected** < {int(r_min)}%"
        )
        if st.form_submit_button("Save Classification Thresholds", type="primary"):
            try:
                save_classification_thresholds({"shortlist_min": int(s_min), "review_min": int(r_min)})
                st.success("Classification thresholds updated.")
            except ValueError as exc:
                st.error(str(exc))

    st.markdown("---")
    st.subheader("Data Retention & Privacy")
    from database.db import is_postgres_enabled

    storage_backend = (
        "Neon Lakebase Postgres (`DATABASE_URL`)"
        if is_postgres_enabled()
        else "local SQLite (`database/talentmatch.db`)"
    )
    st.info(
        "Uploaded resume files are processed in memory and are not stored on disk. "
        f"Only structured screening results and short text excerpts are saved in {storage_backend}."
    )
