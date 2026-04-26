from datetime import datetime

import streamlit as st

from backend.utils import (
    COOKING_OPTIONS,
    DELIVERY_OPTIONS,
    HOOD_OPTIONS,
    YES_NO_NOT_SURE,
    estimate_action_benefit,
    render_page,
    render_benefit_donut,
    render_score_gauge,
    render_status_card,
    require_current_business,
    run_and_persist_scoring,
)


def format_choice(options: dict, value: str | None, default: str = "Not provided") -> str:
    if not value:
        return default
    return options.get(value, str(value).replace("_", " ").title())


def parse_hour_label(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip().upper()
    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
        try:
            parsed = datetime.strptime(value, fmt)
            hour = parsed.hour + (parsed.minute / 60)
            if "AM" in value and hour < 5:
                hour += 24
            return hour
        except ValueError:
            continue
    return None


def severity_color(level: str) -> str:
    return {"high": "#EF4444", "medium": "#F59E0B", "low": "#22C55E", "good": "#22C55E"}.get(level, "#64748B")


def build_key_driver_metrics(profile: dict) -> list[dict]:
    business = profile["business"]
    operations = profile["operations"]
    location = profile["location"]
    employees = profile["employees"]
    claims = profile["claims"]
    documents = profile["documents"]

    drivers = []

    def add_driver(label: str, value: str, effect: str, coverage: str, level: str, sort_value: int) -> None:
        drivers.append(
            {
                "label": label,
                "value": value,
                "effect": effect,
                "coverage": coverage,
                "level": level,
                "sort_value": sort_value,
            }
        )

    cooking_type = operations.get("cooking_type")
    if cooking_type in {"fryer", "open flame"}:
        add_driver("Cooking setup", format_choice(COOKING_OPTIONS, cooking_type), "Property: -24 points", "Property", "high", 24)
    elif cooking_type == "light":
        add_driver("Cooking setup", format_choice(COOKING_OPTIONS, cooking_type), "Property: -8 points", "Property", "medium", 8)
    else:
        add_driver("Cooking setup", format_choice(COOKING_OPTIONS, cooking_type, "None"), "No current property penalty", "Property", "good", 0)

    if business.get("business_type") == "restaurants_cafes" and cooking_type not in {"none", "", None}:
        hood_value = location.get("hood_suppression")
        if hood_value == "no":
            add_driver("Hood / suppression", format_choice(HOOD_OPTIONS, hood_value), "Property: -26 points", "Property", "high", 26)
        elif hood_value == "not sure":
            add_driver("Hood / suppression", format_choice(HOOD_OPTIONS, hood_value), "Property: -16 points", "Property", "medium", 16)
        else:
            add_driver("Hood / suppression", format_choice(HOOD_OPTIONS, hood_value, "Yes"), "Looks acceptable", "Property", "good", 0)

    sprinklers = location.get("sprinklers")
    if sprinklers == "no":
        add_driver("Sprinklers", format_choice(YES_NO_NOT_SURE, sprinklers), "Property: -12 points", "Property", "medium", 12)
    elif sprinklers == "not sure":
        add_driver("Sprinklers", format_choice(YES_NO_NOT_SURE, sprinklers), "Property: -8 points", "Property", "medium", 8)
    else:
        add_driver("Sprinklers", format_choice(YES_NO_NOT_SURE, sprinklers, "Yes"), "No current property penalty", "Property", "good", 0)

    alarms = location.get("alarms")
    if alarms == "no":
        add_driver("Security controls", format_choice(YES_NO_NOT_SURE, alarms), "Property: -8 points", "Property", "medium", 8)
    elif alarms == "not sure":
        add_driver("Security controls", format_choice(YES_NO_NOT_SURE, alarms), "Property: -4 points", "Property", "low", 4)
    else:
        add_driver("Security controls", format_choice(YES_NO_NOT_SURE, alarms, "Yes"), "No current property penalty", "Property", "good", 0)

    alcohol = operations.get("alcohol")
    alcohol_end = parse_hour_label(operations.get("alcohol_hours_end"))
    if alcohol == "yes" and alcohol_end is not None and alcohol_end >= 23:
        add_driver("Alcohol service", f"Yes, until {operations.get('alcohol_hours_end')}", "General liability: -18 points", "General Liability", "high", 18)
    elif alcohol == "yes":
        add_driver("Alcohol service", "Yes", "General liability: -8 points", "General Liability", "medium", 8)
    elif alcohol == "not sure":
        add_driver("Alcohol service", "Not sure", "General liability: -6 points", "General Liability", "low", 6)
    else:
        add_driver("Alcohol service", "No", "No current liability penalty", "General Liability", "good", 0)

    delivery = operations.get("delivery_type")
    if delivery not in {"", None, "none", "not sure"}:
        add_driver("Delivery", format_choice(DELIVERY_OPTIONS, delivery), "General liability: -10 points", "General Liability", "medium", 10)
    else:
        add_driver("Delivery", format_choice(DELIVERY_OPTIONS, delivery, "None"), "No current delivery penalty", "General Liability", "good", 0)

    employee_count = employees.get("employee_count")
    full_time = employees.get("full_time_count")
    part_time = employees.get("part_time_count")
    seasonal = employees.get("seasonal")
    if employee_count is None:
        add_driver("Employees", "Not entered", "Workers comp: -15 points", "Workers Comp", "medium", 15)
    elif employee_count > 0 and (full_time is None or part_time is None):
        add_driver("Employees", f"{employee_count} employees", "Workers comp: -20 points", "Workers Comp", "high", 20)
    elif employee_count > 0 and full_time + part_time != employee_count:
        add_driver("Employees", f"{employee_count} employees", "Workers comp: -10 points", "Workers Comp", "medium", 10)
    elif employee_count > 0 and seasonal in {"", None, "not sure"}:
        add_driver("Employees", f"{employee_count} employees", "Workers comp: -6 points", "Workers Comp", "low", 6)
    else:
        add_driver("Employees", f"{employee_count or 0} employees", "Looks complete", "Workers Comp", "good", 0)

    claims_history = business.get("claims_history_status")
    if claims_history == "not sure":
        add_driver("Claims history", "Not sure", "Affects 3 coverage scores", "Multiple", "medium", 15)
    elif claims_history == "yes":
        add_driver("Claims history", f"{len(claims) or 1} claim(s)", "Adds broker review and score pressure", "Multiple", "medium", 12)
    else:
        add_driver("Claims history", "No", "No current claims penalty", "Multiple", "good", 0)

    lease_docs = [doc for doc in documents if doc.get("doc_type") == "lease"]
    support_docs = [doc for doc in documents if doc.get("doc_type") in {"coi", "policy"}]
    lease_requirement = profile.get("lease_requirement", {})
    if not lease_docs:
        add_driver("Lease on file", "Missing", "Lease score is held at Yellow", "Lease", "medium", 12)
    elif (
        lease_requirement.get("additional_insured") == "yes"
        or lease_requirement.get("waiver_subro") == "yes"
        or lease_requirement.get("primary_noncontrib") == "yes"
    ) and not support_docs:
        add_driver("Policy proof", "Missing", "Lease: -14 points", "Lease", "high", 14)
    else:
        add_driver("Lease on file", "Uploaded", "No current lease document penalty", "Lease", "good", 0)

    drivers.sort(key=lambda item: item["sort_value"], reverse=True)
    return drivers[:8]


render_page(
    "Readiness Dashboard",
    "See the explainable score, top blockers, and the next best actions to make the submission easier for a broker to place.",
)

profile = require_current_business()
if profile is None:
    st.stop()

scoring = run_and_persist_scoring(profile["business"]["id"])
profile = scoring["profile"]

top_left, top_right = st.columns([1, 1.45], gap="medium")

with top_left:
    render_score_gauge(scoring["overall_score"], "Overall readiness", scoring["statuses"]["overall"])

with top_right:
    st.markdown(
        f"""
        <div class="aii-card">
            <h3>{profile['business']['name']}</h3>
            <p class="aii-muted">Completeness: <b>{profile['completeness']['percent']}%</b></p>
            <p class="aii-muted">Missing fields: {', '.join(profile['completeness']['missing_fields'][:4]) if profile['completeness']['missing_fields'] else 'None'}</p>
            <p class="aii-muted">Use the Fix-It Plan page to mark work as done and keep the profile moving.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

status_cols = st.columns(4, gap="medium")
coverage_cards = [
    ("General Liability", scoring["subscores"]["gl_score"], scoring["statuses"]["general_liability"], "Slip-and-fall, alcohol, delivery, and claim exposure."),
    ("Property", scoring["subscores"]["property_score"], scoring["statuses"]["property"], "Fire protection, building details, and cooking controls."),
    ("Workers Comp", scoring["subscores"]["wc_score"], scoring["statuses"]["workers_comp"], "Employee counts and claim signals."),
    ("Lease Compliance", scoring["subscores"]["lease_score"], scoring["statuses"]["lease"], "Lease requirements, limits, and supporting documents."),
]
for col, (title, score, status, helper_text) in zip(status_cols, coverage_cards):
    with col:
        render_status_card(title, score, status, helper_text)

blockers_col, next_steps_col = st.columns(2, gap="medium")

with blockers_col:
    st.markdown("### Top blockers")
    blockers = scoring["blockers"][:5]
    if not blockers:
        st.success("No major blockers detected.")
    else:
        for blocker in blockers:
            blocker_color = severity_color(blocker["severity"])
            st.markdown(
                f"""
                <div class="aii-card" style="margin-bottom:0.8rem;">
                    <div class="status-chip" style="background:{blocker_color};">{blocker['severity'].title()}</div>
                    <h4 style="margin-top:0.8rem;">{blocker['title']}</h4>
                    <div class="aii-inline-kpi" style="margin:0.55rem 0 0.65rem;">{blocker['coverage'].replace('_', ' ').title()}</div>
                    <p class="aii-muted">{blocker['reason']}</p>
                    <p class="aii-muted"><b>How to fix:</b> {blocker['how_to_fix']}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

with next_steps_col:
    st.markdown("### What to do next")
    st.caption("Illustrative premium example below uses a sample $1,000 annual premium. Actual quotes vary.")
    if not scoring["fix_plan"]:
        st.caption("No fix plan actions generated.")
    else:
        for item in scoring["fix_plan"][:5]:
            benefit = estimate_action_benefit(item, scoring["overall_score"])
            st.markdown(
                f"""
                <div class="aii-card" style="margin-bottom:0.8rem;">
                    <div class="status-chip" style="background:#9F1239;">{item['category'].replace('_', ' ').title()}</div>
                    <h4 style="margin-top:0.8rem;">{item['action']}</h4>
                    <p class="aii-muted">Effort: {item['effort']} · Expected impact: {item['expected_impact']}</p>
                    <div class="aii-benefit-row">
                        {render_benefit_donut(benefit)}
                        <div>
                            <div class="aii-driver-value">+{benefit['score_gain']} pts</div>
                            <p class="aii-muted">Estimated readiness score: {scoring['overall_score']} to {benefit['new_score']}</p>
                            <p class="aii-muted">Premium example: ${benefit['premium_before']:,} to ${benefit['premium_after']:,} (-{benefit['savings_pct']}%)</p>
                            <p class="aii-benefit-note">Estimated savings: ${benefit['savings_amount']:,} per year</p>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

st.markdown("### Why we rated this")
key_drivers = build_key_driver_metrics(profile)
driver_cols = st.columns(3, gap="medium")
for index, driver in enumerate(key_drivers):
    with driver_cols[index % 3]:
        tone = severity_color(driver["level"])
        st.markdown(
            f"""
            <div class="aii-card" style="margin-bottom:0.8rem;border-top:4px solid {tone};">
                <div class="aii-inline-kpi">{driver['coverage']}</div>
                <h4 style="margin-top:0.85rem;">{driver['label']}</h4>
                <div class="aii-driver-value">{driver['value']}</div>
                <p class="aii-muted">{driver['effect']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
