from pathlib import Path

import streamlit as st

from config import APP_NAME, APP_SUBTITLE, APP_VERSION, is_openai_configured
from database.db import init_db
from pages.analytics import render_analytics
from pages.candidates import render_candidates
from pages.dashboard import render_dashboard
from pages.interview_kit import render_interview_kit
from pages.job_library import render_job_library
from pages.resume_matcher import render_resume_matcher
from pages.settings import render_settings

st.set_page_config(
    page_title=f"{APP_NAME} — {APP_SUBTITLE}",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize SQLite schema on startup
init_db()

# Load custom CSS
css_path = Path(__file__).parent / "assets" / "styles.css"
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

PAGES = [
    "Dashboard",
    "Resume Checker",
    "Candidates",
    "Job Library",
    "Interview Kit",
    "Analytics",
    "Settings",
]

if "nav_page" not in st.session_state or st.session_state["nav_page"] not in PAGES:
    st.session_state["nav_page"] = "Dashboard"

api_connected = is_openai_configured()
api_status_text = "OpenAI Connected" if api_connected else "Rule-Based Fallback"
api_badge_cls = "tm-badge-green" if api_connected else "tm-badge-amber"

with st.sidebar:
    st.markdown(
        f"""
        <div style="padding: 0.4rem 0 1rem 0; border-bottom: 1px solid #1E293B; margin-bottom: 0.9rem;">
            <div style="font-size: 1.2rem; font-weight: 700; color: #FFFFFF;">🎯 {APP_NAME}</div>
            <div style="font-size: 0.78rem; color: #94A3B8; margin-top: 2px;">{APP_SUBTITLE}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    selected = st.radio(
        "Navigation",
        PAGES,
        index=PAGES.index(st.session_state["nav_page"]),
        key="sidebar_nav_radio",
    )
    if selected != st.session_state["nav_page"]:
        st.session_state["nav_page"] = selected
        if selected != "Resume Checker":
            st.session_state.pop("selected_analysis_id", None)
        st.rerun()

    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
    st.markdown(
        f"""
        <div style="border-top: 1px solid #1E293B; padding-top: 0.85rem; font-size: 0.78rem; color: #94A3B8;">
            <div style="color: #F8FAFC; font-weight: 600;">Recruiter Workspace</div>
            <div style="margin-top: 4px;">Version {APP_VERSION}</div>
            <div style="margin-top: 6px;"><span class="{api_badge_cls}">{api_status_text}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

current_page = st.session_state["nav_page"]

# Top Header
st.markdown(
    f"""
    <div class="tm-top-header">
        <div>
            <div style="font-size: 0.75rem; color: #64748B;">TalentMatch AI / {current_page}</div>
            <div style="font-size: 1.35rem; font-weight: 700; color: #0F172A;">{current_page}</div>
        </div>
        <div style="display: flex; align-items: center; gap: 10px;">
            <span class="{api_badge_cls}">{api_status_text}</span>
            <span class="tm-badge-blue">Recruiter</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if current_page == "Dashboard":
    render_dashboard()
elif current_page == "Resume Checker":
    render_resume_matcher()
elif current_page == "Candidates":
    render_candidates()
elif current_page == "Job Library":
    render_job_library()
elif current_page == "Interview Kit":
    render_interview_kit()
elif current_page == "Analytics":
    render_analytics()
elif current_page == "Settings":
    render_settings()
