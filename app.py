from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from backend.db import ROOT_DIR, init_db
from backend.utils import ensure_session_state


load_dotenv(ROOT_DIR / ".env")
init_db()
ensure_session_state()

st.set_page_config(
    page_title="Am I Insurable?",
    page_icon="AII",
    layout="wide",
    initial_sidebar_state="expanded",
)


pages = [
    st.Page("pages/1_Home.py", title="Home"),
    st.Page("pages/2_Intake_Wizard.py", title="Start / Resume Intake"),
    st.Page("pages/3_Uploads.py", title="Upload Documents & Photos"),
    st.Page("pages/4_Voice_Intake.py", title="Voice Intake"),
    st.Page("pages/5_Dashboard.py", title="Readiness Dashboard"),
    st.Page("pages/6_Fix_It_Plan.py", title="Fix-It Plan"),
    st.Page("pages/7_Reports_Exports.py", title="Reports & Exports"),
]

if st.session_state.get("broker_mode"):
    pages.append(st.Page("pages/8_Broker_Portal.py", title="Broker Portal"))


navigation = st.navigation(pages, position="sidebar")
navigation.run()
