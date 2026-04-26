import streamlit as st

from backend.db import SessionLocal, create_business, replace_claims, update_business_core
from backend.db import upsert_employees, upsert_location, upsert_operations
from backend.utils import (
    BUSINESS_TYPE_OPTIONS,
    CLAIM_TYPES,
    COOKING_OPTIONS,
    DELIVERY_OPTIONS,
    HOOD_OPTIONS,
    OCCUPANCY_OPTIONS,
    YES_NO_NOT_SURE,
    get_time_options,
    get_year_options,
    load_business_profile,
    normalize_value,
    normalize_business_type,
    render_business_type_picker,
    render_page,
    render_section_heading,
    render_step_indicator,
    run_and_persist_scoring,
)


STEP_LABELS = ["Business Type", "Operations", "Location & Building", "Employees", "Claims History"]
STEP_SUBTITLES = {
    1: "Pick the closest business type and confirm the name you want to save on this profile.",
    2: "Tell us how the business operates so the readiness score reflects the real day-to-day exposure.",
    3: "Share the building and location basics carriers and brokers usually need first.",
    4: "Enter the employee counts so workers comp readiness is based on actual staffing.",
    5: "Add claim history if there is any. If you are unsure, choose not sure and move forward.",
}
TIME_OPTIONS = get_time_options()
YEAR_OPTIONS = get_year_options()


def select_index(options, value, default=0):
    return options.index(value) if value in options else default


def render_note_card(title: str, intro: str, bullets: list[str]) -> None:
    bullet_html = "".join(f"<li>{item}</li>" for item in bullets)
    st.markdown(
        f"""
        <div class="aii-card aii-card-subtle">
            <h4>{title}</h4>
            <p class="aii-muted" style="margin-bottom:0.75rem;">{intro}</p>
            <ul style="margin:0;padding-left:1.1rem;color:#6C6770;">
                {bullet_html}
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_profile_snapshot(profile: dict) -> None:
    st.markdown(
        f"""
        <div class="aii-card aii-card-subtle">
            <h4>{profile['business']['name']}</h4>
            <p class="aii-muted">Business type: {BUSINESS_TYPE_OPTIONS.get(profile['business']['business_type'], 'Not set')}</p>
            <p class="aii-muted">Completeness: <b>{profile['completeness']['percent']}%</b></p>
            <p class="aii-muted">Missing fields: {', '.join(profile['completeness']['missing_fields'][:3]) if profile['completeness']['missing_fields'] else 'None'}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


render_page(
    "Start / Resume Intake",
    "Work through the guided SMB intake, save at each step, and come back later without losing progress.",
)

top_left, top_right = st.columns([1.2, 1])
prefill_type = st.session_state.get("intake_business_type_prefill")
prefill_index = select_index(list(BUSINESS_TYPE_OPTIONS.keys()), normalize_business_type(prefill_type), default=0)

with top_left:
    render_section_heading("Create a new profile", "Start with a business name and the closest fit. You can refine the details as you go.")
    with st.form("create_profile_form", clear_on_submit=True):
        business_name = st.text_input("Business name", placeholder="Example: Golden Hour Cafe")
        business_type = st.selectbox(
            "Business type",
            options=list(BUSINESS_TYPE_OPTIONS.keys()),
            index=prefill_index,
            format_func=lambda item: BUSINESS_TYPE_OPTIONS[item],
        )
        submitted_new = st.form_submit_button("Create profile", type="primary")
        if submitted_new:
            if not business_name.strip():
                st.error("Enter a business name to create a profile.")
            else:
                with SessionLocal() as session:
                    business = create_business(session, business_name.strip(), business_type)
                    session.commit()
                    st.session_state["current_business_id"] = business.id
                    st.session_state["wizard_step"] = 1
                    st.session_state["wizard_business_type_selector"] = business_type
                st.toast("Business profile created.")
                st.rerun()

with top_right:
    render_section_heading("Resume current profile", "Pick up the latest saved profile from the sidebar or continue the one already selected.")
    current_profile = load_business_profile(st.session_state.get("current_business_id"))
    if current_profile:
        render_profile_snapshot(current_profile)
    else:
        st.info("Use the form on the left or select an existing business from the sidebar.")

profile = load_business_profile(st.session_state.get("current_business_id"))
if profile is None:
    st.stop()

step = st.session_state.get("wizard_step", 1)
render_step_indicator(step, len(STEP_LABELS), STEP_LABELS)
render_section_heading(f"Step {step}: {STEP_LABELS[step - 1]}", STEP_SUBTITLES[step])

business = profile["business"]
operations = profile["operations"]
location = profile["location"]
employees = profile["employees"]
claims = profile["claims"]

if step == 1:
    selected_business_type = render_business_type_picker(
        business.get("business_type") or st.session_state.get("intake_business_type_prefill"),
        "wizard_business_type_selector",
    )
    step_left, step_right = st.columns([1.55, 0.95])
    with step_left:
        with st.form("step_1_form"):
            name = st.text_input("Business name", value=business.get("name") or "")
            st.caption("Pick the closest fit above. You can change it later if needed.")
            nav_left, nav_right = st.columns([1, 1])
            with nav_left:
                st.form_submit_button("Back", disabled=True)
            with nav_right:
                next_clicked = st.form_submit_button("Save & Continue", type="primary")
            if next_clicked:
                if not name.strip():
                    st.error("Business name is required.")
                else:
                    with SessionLocal() as session:
                        update_business_core(
                            session,
                            business["id"],
                            name=name.strip(),
                            business_type=selected_business_type,
                        )
                        session.commit()
                    st.session_state["intake_business_type_prefill"] = selected_business_type
                    st.session_state["wizard_step"] = 2
                    st.toast("Business basics saved.")
                    st.rerun()
    with step_right:
        render_note_card(
            "What happens next",
            "The next steps adjust based on the business type you select here.",
            [
                "Food and beverage profiles ask kitchen safety questions.",
                "Not sure is always a valid answer for critical fields.",
                "Nothing is lost if you leave and resume later.",
            ],
        )

elif step == 2:
    step_left, step_right = st.columns([1.55, 0.95])
    with step_left:
        with st.form("step_2_form"):
            cooking_type = st.selectbox(
                "Cooking type",
                options=list(COOKING_OPTIONS.keys()),
                index=select_index(list(COOKING_OPTIONS.keys()), operations.get("cooking_type")),
                format_func=lambda item: COOKING_OPTIONS[item],
            )
            alcohol = st.selectbox(
                "Does the business serve alcohol?",
                options=list(YES_NO_NOT_SURE.keys()),
                index=select_index(list(YES_NO_NOT_SURE.keys()), operations.get("alcohol")),
                format_func=lambda item: YES_NO_NOT_SURE[item],
            )
            if alcohol == "yes":
                hours_left, hours_right = st.columns(2)
                with hours_left:
                    alcohol_start = st.selectbox(
                        "Alcohol start time",
                        options=TIME_OPTIONS,
                        index=select_index(TIME_OPTIONS, operations.get("alcohol_hours_start"), default=22),
                    )
                with hours_right:
                    alcohol_end = st.selectbox(
                        "Alcohol end time",
                        options=TIME_OPTIONS,
                        index=select_index(TIME_OPTIONS, operations.get("alcohol_hours_end"), default=34),
                    )
            else:
                alcohol_start = None
                alcohol_end = None
                st.caption("Alcohol hours only appear when alcohol service is marked yes.")
            delivery = st.selectbox(
                "Delivery",
                options=list(DELIVERY_OPTIONS.keys()),
                index=select_index(list(DELIVERY_OPTIONS.keys()), operations.get("delivery_type")),
                format_func=lambda item: DELIVERY_OPTIONS[item],
            )
            nav_left, nav_right = st.columns([1, 1])
            with nav_left:
                back_clicked = st.form_submit_button("Back")
            with nav_right:
                next_clicked = st.form_submit_button("Save & Continue", type="primary")
            if back_clicked:
                st.session_state["wizard_step"] = 1
                st.rerun()
            if next_clicked:
                with SessionLocal() as session:
                    upsert_operations(
                        session,
                        business["id"],
                        cooking_type=cooking_type,
                        alcohol=alcohol,
                        alcohol_hours_start=alcohol_start if alcohol == "yes" else None,
                        alcohol_hours_end=alcohol_end if alcohol == "yes" else None,
                        delivery_type=delivery,
                    )
                    session.commit()
                st.session_state["wizard_step"] = 3
                st.toast("Operations saved.")
                st.rerun()
    with step_right:
        render_note_card(
            "Why this step matters",
            "Operations details drive the clearest changes in liability and property readiness.",
            [
                "Late-night alcohol hours can affect general liability readiness.",
                "Cooking type changes the property fire profile.",
                "Delivery helps brokers understand how customers are served.",
            ],
        )

elif step == 3:
    is_food_or_bar = business.get("business_type") == "restaurants_cafes"
    step_left, step_right = st.columns([1.55, 0.95])
    with step_left:
        with st.form("step_3_form"):
            address = st.text_input("Address (optional)", value=location.get("address") or "")
            city_col, state_col, zip_col = st.columns([1.2, 0.7, 0.9])
            with city_col:
                city = st.text_input("City", value=location.get("city") or "")
            with state_col:
                state = st.text_input("State", value=location.get("state") or "CA")
            with zip_col:
                zip_code = st.text_input("ZIP", value=location.get("zip") or "")
            year_built = st.selectbox(
                "Year built",
                options=YEAR_OPTIONS,
                index=select_index(YEAR_OPTIONS, (location.get("year_built") or "").title(), default=0),
            )
            sprinklers = st.selectbox(
                "Sprinklers",
                options=list(YES_NO_NOT_SURE.keys()),
                index=select_index(list(YES_NO_NOT_SURE.keys()), location.get("sprinklers")),
                format_func=lambda item: YES_NO_NOT_SURE[item],
            )
            if is_food_or_bar:
                hood_suppression = st.selectbox(
                    "Hood / suppression",
                    options=list(HOOD_OPTIONS.keys()),
                    index=select_index(list(HOOD_OPTIONS.keys()), location.get("hood_suppression")),
                    format_func=lambda item: HOOD_OPTIONS[item],
                )
            else:
                hood_suppression = "not applicable"
                st.caption("Hood / suppression is not applicable for this business type.")
            alarms = st.selectbox(
                "Alarms / cameras",
                options=list(YES_NO_NOT_SURE.keys()),
                index=select_index(list(YES_NO_NOT_SURE.keys()), location.get("alarms")),
                format_func=lambda item: YES_NO_NOT_SURE[item],
            )
            occupancy = st.selectbox(
                "Occupancy",
                options=list(OCCUPANCY_OPTIONS.keys()),
                index=select_index(list(OCCUPANCY_OPTIONS.keys()), location.get("occupancy")),
                format_func=lambda item: OCCUPANCY_OPTIONS[item],
            )
            nav_left, nav_right = st.columns([1, 1])
            with nav_left:
                back_clicked = st.form_submit_button("Back")
            with nav_right:
                next_clicked = st.form_submit_button("Save & Continue", type="primary")
            if back_clicked:
                st.session_state["wizard_step"] = 2
                st.rerun()
            if next_clicked:
                if not city.strip() or not state.strip() or not zip_code.strip():
                    st.error("City, state, and ZIP are required for this step.")
                else:
                    with SessionLocal() as session:
                        upsert_location(
                            session,
                            business["id"],
                            address=address.strip() or None,
                            city=city.strip(),
                            state=state.strip() or "CA",
                            zip=zip_code.strip(),
                            year_built=normalize_value(year_built),
                            sprinklers=sprinklers,
                            hood_suppression=hood_suppression,
                            alarms=alarms,
                            occupancy=occupancy,
                        )
                        session.commit()
                    st.session_state["wizard_step"] = 4
                    st.toast("Location details saved.")
                    st.rerun()
    with step_right:
        render_note_card(
            "Helpful to have handy",
            "This step is usually easiest if you have a lease, listing, or a quick look around the space.",
            [
                "ZIP, occupancy, and building age help the profile feel complete.",
                "Sprinklers, alarms, and hood details improve property readiness.",
                "Unknown is okay when you do not have the answer yet.",
            ],
        )

elif step == 4:
    step_left, step_right = st.columns([1.55, 0.95])
    with step_left:
        with st.form("step_4_form"):
            st.caption("Enter `0` if there are no employees.")
            employee_count = st.number_input(
                "Employee count",
                min_value=0,
                step=1,
                value=int(employees.get("employee_count") or 0),
            )
            full_time_count = st.number_input(
                "Full-time count",
                min_value=0,
                step=1,
                value=int(employees.get("full_time_count") or 0),
            )
            part_time_count = st.number_input(
                "Part-time count",
                min_value=0,
                step=1,
                value=int(employees.get("part_time_count") or 0),
            )
            seasonal = st.selectbox(
                "Seasonal staff",
                options=list(YES_NO_NOT_SURE.keys()),
                index=select_index(list(YES_NO_NOT_SURE.keys()), employees.get("seasonal")),
                format_func=lambda item: YES_NO_NOT_SURE[item],
            )
            nav_left, nav_right = st.columns([1, 1])
            with nav_left:
                back_clicked = st.form_submit_button("Back")
            with nav_right:
                next_clicked = st.form_submit_button("Save & Continue", type="primary")
            if back_clicked:
                st.session_state["wizard_step"] = 3
                st.rerun()
            if next_clicked:
                with SessionLocal() as session:
                    upsert_employees(
                        session,
                        business["id"],
                        employee_count=int(employee_count),
                        full_time_count=int(full_time_count),
                        part_time_count=int(part_time_count),
                        seasonal=seasonal,
                    )
                    session.commit()
                st.session_state["wizard_step"] = 5
                st.toast("Employee details saved.")
                st.rerun()
    with step_right:
        render_note_card(
            "Keep this simple",
            "This MVP only needs the staffing basics to make the workers comp readiness output useful.",
            [
                "Total employees should match the full-time plus part-time counts.",
                "Seasonal can stay as not sure if you need to confirm it later.",
                "Zero employees is a valid answer.",
            ],
        )

elif step == 5:
    existing_claim_types = [claim["claim_type"] for claim in claims]
    existing_description = claims[0]["description"] if claims else ""
    existing_date = claims[0]["approx_date"] if claims else ""
    existing_cost = claims[0]["estimated_cost"] if claims and claims[0]["estimated_cost"] is not None else ""
    step_left, step_right = st.columns([1.55, 0.95])
    with step_left:
        with st.form("step_5_form"):
            claims_history = st.selectbox(
                "Any claims in the last 3 to 5 years?",
                options=list(YES_NO_NOT_SURE.keys()),
                index=select_index(list(YES_NO_NOT_SURE.keys()), business.get("claims_history_status")),
                format_func=lambda item: YES_NO_NOT_SURE[item],
            )
            if claims_history == "yes":
                claim_types = st.multiselect("Claim type", options=CLAIM_TYPES, default=existing_claim_types)
                description = st.text_area("Short description", value=existing_description, height=90)
                approx_date = st.text_input("Approximate date (optional MM/YYYY)", value=existing_date or "")
                estimated_cost = st.text_input(
                    "Estimated cost (optional)",
                    value=str(existing_cost) if existing_cost not in ("", None) else "",
                    placeholder="Example: 5000",
                )
            else:
                claim_types = []
                description = ""
                approx_date = ""
                estimated_cost = ""
                st.caption("If you are not sure, you can come back later and fill this in.")
            nav_left, nav_right = st.columns([1, 1])
            with nav_left:
                back_clicked = st.form_submit_button("Back")
            with nav_right:
                finish_clicked = st.form_submit_button("Save & Finish", type="primary")
            if back_clicked:
                st.session_state["wizard_step"] = 4
                st.rerun()
            if finish_clicked:
                if claims_history == "yes" and not claim_types:
                    st.error("Pick at least one claim type or change claims history to no / not sure.")
                else:
                    claim_rows = []
                    numeric_cost = None
                    if estimated_cost.strip():
                        try:
                            numeric_cost = float(estimated_cost.replace(",", "").replace("$", ""))
                        except ValueError:
                            st.error("Estimated cost must be a number if provided.")
                            st.stop()
                    if claims_history == "yes":
                        for claim_type in claim_types:
                            claim_rows.append(
                                {
                                    "claim_type": claim_type,
                                    "description": description.strip() or None,
                                    "approx_date": approx_date.strip() or None,
                                    "estimated_cost": numeric_cost,
                                }
                            )
                    with SessionLocal() as session:
                        replace_claims(session, business["id"], claims_history, claim_rows)
                        session.commit()
                    run_and_persist_scoring(business["id"])
                    st.toast("Intake saved. Dashboard refreshed.")
                    st.session_state["wizard_step"] = 5
                    st.switch_page("pages/5_Dashboard.py")
    with step_right:
        render_note_card(
            "Final step",
            "Claims history helps explain past losses, but the form still works if you need to confirm details later.",
            [
                "Use not sure if you need time to verify the history.",
                "A short description is enough for the MVP.",
                "Once saved, the dashboard and fix-it plan update automatically.",
            ],
        )
