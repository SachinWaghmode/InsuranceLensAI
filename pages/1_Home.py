import streamlit as st

from backend.utils import (
    BUSINESS_TYPE_OPTIONS,
    load_business_profile,
    render_business_type_picker,
    render_page,
    render_section_heading,
)


render_page(
    "See how ready your business is for insurance",
    "Pick your business type, answer a few simple questions, and get clear next steps.",
)

st.markdown(
    """
    <style>
        .aii-hero {
            padding: 0.1rem 0 1rem;
            margin-bottom: 1.1rem;
        }
        .aii-hero h1 {
            font-size: 3rem;
            max-width: 820px;
        }
        .aii-hero p {
            font-size: 1.08rem;
            line-height: 1.6;
            max-width: 760px;
        }
        .eyebrow {
            font-size: 1rem;
            margin-bottom: 0.3rem;
        }
        .aii-section-title {
            margin: 0 0 0.8rem;
        }
        .aii-section-title h2 {
            font-size: 2.1rem;
        }
        .aii-choice-card {
            min-height: 205px;
            gap: 0.8rem;
        }
        .aii-choice-icon {
            width: 84px;
            height: 84px;
        }
        .aii-choice-icon svg {
            width: 66px;
            height: 66px;
        }
        .aii-choice-card h4 {
            font-size: 1.28rem;
            min-height: 2.9rem;
        }
        .stButton > button {
            min-height: 2.85rem;
            font-size: 0.98rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

current_profile = load_business_profile(st.session_state.get("current_business_id"))
render_section_heading(
    "Choose your business type",
    None,
)
selected_type = render_business_type_picker(
    st.session_state.get("intake_business_type_prefill") or (current_profile["business"]["business_type"] if current_profile else None),
    "home_business_type_selector",
)
if st.button(
    f"Start {BUSINESS_TYPE_OPTIONS[selected_type]} Intake",
    type="primary",
    use_container_width=True,
):
    st.session_state["intake_business_type_prefill"] = selected_type
    st.switch_page("pages/2_Intake_Wizard.py")
