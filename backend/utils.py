from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from .db import ROOT_DIR, SessionLocal, UPLOADS_DIR
from .db import add_document as db_add_document
from .db import add_message_log, create_business, get_business_with_related, list_businesses
from .db import replace_claims, save_scoring_result, sync_tasks_from_fix_plan
from .db import upsert_employees, upsert_lease_requirement, upsert_location, upsert_operations, update_business_core
from .extraction import detect_lease_requirements
from .scoring import compute_scores, score_to_status


SUCCESS_COLOR = "#22C55E"
WARNING_COLOR = "#F59E0B"
DANGER_COLOR = "#EF4444"
PRIMARY_COLOR = "#9F1239"
PREMIUM_EXAMPLE_BASE = 1000


BUSINESS_TYPE_OPTIONS = {
    "retail_ecommerce": "Retail & E-commerce",
    "restaurants_cafes": "Restaurants & Cafes",
    "offices": "Offices",
    "salons": "Salons",
    "fitness_studio": "Fitness Studio",
    "other_businesses": "Other Businesses",
}

COOKING_OPTIONS = {
    "none": "None",
    "light": "Light",
    "fryer": "Fryer",
    "open flame": "Open flame",
    "not sure": "Not sure",
}

YES_NO_NOT_SURE = {"yes": "Yes", "no": "No", "not sure": "Not sure"}
DELIVERY_OPTIONS = {
    "none": "None",
    "doordash": "DoorDash",
    "uber eats": "Uber Eats",
    "in-house": "In-house",
    "not sure": "Not sure",
}
HOOD_OPTIONS = {
    "yes": "Yes",
    "no": "No",
    "not applicable": "Not applicable",
    "not sure": "Not sure",
}
OCCUPANCY_OPTIONS = {
    "single tenant": "Single tenant",
    "multi-tenant": "Multi-tenant",
    "not sure": "Not sure",
}
CLAIM_TYPES = ["slip/fall", "theft", "fire", "water", "workers injury", "other"]
DOCUMENT_TYPE_LABELS = {
    "lease": "Lease",
    "business_registration": "Business registration",
    "fire_certificate": "Fire certificate",
    "security_cameras": "Security cameras",
    "coi": "COI",
    "policy": "Previous insurance document",
    "photo": "Photo",
    "other": "Other",
    "audio": "Audio",
}
BUSINESS_TYPE_ALIASES = {
    "retail": "retail_ecommerce",
    "restaurant": "restaurants_cafes",
    "cafe": "restaurants_cafes",
    "bar": "restaurants_cafes",
    "office": "offices",
    "office_professional": "offices",
    "professional": "offices",
    "salon": "salons",
    "fitness": "fitness_studio",
    "other": "other_businesses",
    "other_industries": "other_businesses",
    "other_business": "other_businesses",
}
BUSINESS_TYPE_ICONS = {
    "retail_ecommerce": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <circle cx="24" cy="52" r="3.5"></circle>
            <circle cx="45" cy="52" r="3.5"></circle>
            <path d="M12 14h6l5 24h24l6-18H22"></path>
            <path d="M26 24h24"></path>
        </svg>
    """,
    "restaurants_cafes": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <path d="M18 12v21"></path>
            <path d="M12 12v12c0 4 2.5 7 6 7s6-3 6-7V12"></path>
            <path d="M18 31v21"></path>
            <path d="M42 12c-7 0-11 6-11 13v27"></path>
            <path d="M42 12v40"></path>
            <path d="M42 25h8"></path>
        </svg>
    """,
    "offices": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <rect x="12" y="20" width="40" height="28" rx="4"></rect>
            <path d="M24 20v-6h16v6"></path>
            <path d="M12 31h40"></path>
            <path d="M30 31v5h4v-5"></path>
        </svg>
    """,
    "salons": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <circle cx="21" cy="20" r="5"></circle>
            <circle cx="43" cy="20" r="5"></circle>
            <path d="M25 24l14 16"></path>
            <path d="M39 24L25 40"></path>
            <path d="M18 44l10-10"></path>
            <path d="M46 44L36 34"></path>
        </svg>
    """,
    "fitness_studio": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <path d="M12 26h6v12h-6z"></path>
            <path d="M18 22h6v20h-6z"></path>
            <path d="M40 22h6v20h-6z"></path>
            <path d="M46 26h6v12h-6z"></path>
            <path d="M24 32h16"></path>
        </svg>
    """,
    "other_businesses": """
        <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <circle cx="20" cy="20" r="2.8"></circle>
            <circle cx="32" cy="20" r="2.8"></circle>
            <circle cx="44" cy="20" r="2.8"></circle>
            <circle cx="20" cy="32" r="2.8"></circle>
            <circle cx="32" cy="32" r="2.8"></circle>
            <circle cx="44" cy="32" r="2.8"></circle>
            <circle cx="20" cy="44" r="2.8"></circle>
            <circle cx="32" cy="44" r="2.8"></circle>
            <circle cx="44" cy="44" r="2.8"></circle>
        </svg>
    """,
}


def normalize_business_type(value: str | None) -> str | None:
    if not value:
        return value
    return BUSINESS_TYPE_ALIASES.get(value, value)


def ensure_session_state() -> None:
    st.session_state.setdefault("current_business_id", None)
    st.session_state.setdefault("wizard_step", 1)
    st.session_state.setdefault("broker_mode", False)
    st.session_state.setdefault("theme_mode", "light")
    st.session_state.setdefault("voice_parse_result", {})
    st.session_state.setdefault("voice_parse_source_business_id", None)
    st.session_state.setdefault("intake_business_type_prefill", None)


def get_time_options() -> list[str]:
    options = []
    for hour in range(24):
        for minute in (0, 30):
            dt = datetime.strptime(f"{hour:02d}:{minute:02d}", "%H:%M")
            options.append(dt.strftime("%I:%M %p").lstrip("0"))
    return options


def get_year_options() -> list[str]:
    current_year = datetime.utcnow().year
    return ["Unknown"] + [str(year) for year in range(current_year, 1899, -1)]


def normalize_value(value):
    if value == "Unknown":
        return "unknown"
    return value


def display_label(options: dict, value: str | None) -> str:
    if not value:
        return "Not provided"
    return options.get(value, str(value).title())


def document_type_label(doc_type: str | None) -> str:
    if not doc_type:
        return "Document"
    return DOCUMENT_TYPE_LABELS.get(doc_type, doc_type.replace("_", " ").title())


def status_color(status: str) -> str:
    if status == "Green":
        return SUCCESS_COLOR
    if status == "Yellow":
        return WARNING_COLOR
    return DANGER_COLOR


def money(value) -> str:
    if value in (None, ""):
        return "Not provided"
    try:
        return f"${float(value):,.0f}"
    except (TypeError, ValueError):
        return str(value)


def field_present(value) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return True
    return value is not None and str(value).strip() != ""


def estimate_action_benefit(action_item: dict, overall_score: int) -> dict:
    action = action_item.get("action", "").lower()
    expected_impact = action_item.get("expected_impact", "Medium")
    score_gain = {"High": 10, "Medium": 6, "Low": 3}.get(expected_impact, 6)
    savings_pct = {"High": 12, "Medium": 8, "Low": 5}.get(expected_impact, 8)

    if any(keyword in action for keyword in ["camera", "alarm", "security"]):
        score_gain, savings_pct = 8, 20
    elif any(keyword in action for keyword in ["hood", "suppression", "sprinkler", "fire"]):
        score_gain, savings_pct = 12, 15
    elif any(keyword in action for keyword in ["lease", "coi", "policy"]):
        score_gain, savings_pct = 6, 8
    elif any(keyword in action for keyword in ["employee", "workers", "staffing"]):
        score_gain, savings_pct = 10, 6
    elif any(keyword in action for keyword in ["alcohol", "serving"]):
        score_gain, savings_pct = 8, 10
    elif "delivery" in action:
        score_gain, savings_pct = 6, 7
    elif "claim" in action:
        score_gain, savings_pct = 5, 5

    premium_after = int(round(PREMIUM_EXAMPLE_BASE * (1 - (savings_pct / 100))))
    savings_amount = PREMIUM_EXAMPLE_BASE - premium_after
    return {
        "score_gain": score_gain,
        "new_score": min(100, overall_score + score_gain),
        "savings_pct": savings_pct,
        "premium_before": PREMIUM_EXAMPLE_BASE,
        "premium_after": premium_after,
        "savings_amount": savings_amount,
    }


def render_benefit_donut(benefit: dict) -> str:
    sweep = benefit["savings_pct"] * 3.6
    return (
        f'<div class="aii-benefit-donut" style="background: conic-gradient(#22C55E 0deg {sweep}deg, #E5E7EB {sweep}deg 360deg);">'
        f'<div class="aii-benefit-donut-inner">'
        f'<span class="aii-driver-meta">After</span>'
        f'<strong>${benefit["premium_after"]}</strong>'
        f"</div></div>"
    )


def calculate_completeness(profile: dict) -> dict:
    business = profile.get("business", {})
    operations = profile.get("operations", {})
    location = profile.get("location", {})
    employees = profile.get("employees", {})
    claims = profile.get("claims", [])

    requirements = [
        ("Business name", business.get("name")),
        ("Business type", business.get("business_type")),
        ("Cooking type", operations.get("cooking_type")),
        ("Alcohol", operations.get("alcohol")),
        ("Delivery", operations.get("delivery_type")),
        ("City", location.get("city")),
        ("State", location.get("state")),
        ("ZIP", location.get("zip")),
        ("Year built", location.get("year_built")),
        ("Sprinklers", location.get("sprinklers")),
        ("Alarms / cameras", location.get("alarms")),
        ("Occupancy", location.get("occupancy")),
        ("Employee count", employees.get("employee_count")),
        ("Full-time count", employees.get("full_time_count")),
        ("Part-time count", employees.get("part_time_count")),
        ("Seasonal staff", employees.get("seasonal")),
        ("Claims history", business.get("claims_history_status")),
    ]

    if operations.get("alcohol") == "yes":
        requirements.append(("Alcohol hours start", operations.get("alcohol_hours_start")))
        requirements.append(("Alcohol hours end", operations.get("alcohol_hours_end")))

    if business.get("business_type") == "restaurants_cafes":
        requirements.append(("Hood / suppression", location.get("hood_suppression")))

    if business.get("claims_history_status") == "yes":
        claim_types = [claim.get("claim_type") for claim in claims if claim.get("claim_type")]
        requirements.append(("Claim type", claim_types))

    completed = sum(1 for _, value in requirements if field_present(value))
    total = len(requirements) or 1
    missing = [label for label, value in requirements if not field_present(value)]
    return {"percent": round((completed / total) * 100), "missing_fields": missing, "total_fields": total}


def business_to_dict(business) -> dict:
    if business is None:
        return {}
    latest_scoring = None
    if business.scoring_results:
        latest_scoring_row = sorted(business.scoring_results, key=lambda row: row.computed_at, reverse=True)[0]
        latest_scoring = {
            "overall_score": latest_scoring_row.overall_score,
            "subscores": {
                "gl_score": latest_scoring_row.gl_score,
                "property_score": latest_scoring_row.property_score,
                "wc_score": latest_scoring_row.wc_score,
                "lease_score": latest_scoring_row.lease_score,
            },
            "statuses": latest_scoring_row.statuses_json,
            "blockers": latest_scoring_row.blockers_json,
            "fix_plan": latest_scoring_row.fixplan_json,
            "rule_hits": latest_scoring_row.rule_hits_json,
            "computed_at": latest_scoring_row.computed_at.isoformat(),
        }

    profile = {
        "business": {
            "id": business.id,
            "name": business.name,
            "business_type": normalize_business_type(business.business_type),
            "claims_history_status": business.claims_history_status,
            "created_at": business.created_at.isoformat() if business.created_at else None,
            "updated_at": business.updated_at.isoformat() if business.updated_at else None,
        },
        "operations": {
            "cooking_type": business.operations.cooking_type if business.operations else None,
            "alcohol": business.operations.alcohol if business.operations else None,
            "alcohol_hours_start": business.operations.alcohol_hours_start if business.operations else None,
            "alcohol_hours_end": business.operations.alcohol_hours_end if business.operations else None,
            "delivery_type": business.operations.delivery_type if business.operations else None,
        },
        "location": {
            "address": business.location.address if business.location else None,
            "city": business.location.city if business.location else None,
            "state": business.location.state if business.location else None,
            "zip": business.location.zip if business.location else None,
            "year_built": business.location.year_built if business.location else None,
            "sprinklers": business.location.sprinklers if business.location else None,
            "hood_suppression": business.location.hood_suppression if business.location else None,
            "alarms": business.location.alarms if business.location else None,
            "occupancy": business.location.occupancy if business.location else None,
        },
        "employees": {
            "employee_count": business.employees.employee_count if business.employees else None,
            "full_time_count": business.employees.full_time_count if business.employees else None,
            "part_time_count": business.employees.part_time_count if business.employees else None,
            "seasonal": business.employees.seasonal if business.employees else None,
        },
        "claims": [
            {
                "id": claim.id,
                "claim_type": claim.claim_type,
                "description": claim.description,
                "approx_date": claim.approx_date,
                "estimated_cost": claim.estimated_cost,
            }
            for claim in sorted(business.claims, key=lambda item: item.id)
        ],
        "lease_requirement": {
            "gl_limit_each_occ": business.lease_requirement.gl_limit_each_occ if business.lease_requirement else None,
            "gl_aggregate": business.lease_requirement.gl_aggregate if business.lease_requirement else None,
            "additional_insured": business.lease_requirement.additional_insured if business.lease_requirement else None,
            "waiver_subro": business.lease_requirement.waiver_subro if business.lease_requirement else None,
            "primary_noncontrib": business.lease_requirement.primary_noncontrib if business.lease_requirement else None,
            "cancellation_notice_days": business.lease_requirement.cancellation_notice_days if business.lease_requirement else None,
            "confidence_json": business.lease_requirement.confidence_json if business.lease_requirement else {},
        },
        "documents": [
            {
                "id": document.id,
                "doc_type": document.doc_type,
                "filename": document.filename,
                "file_path": document.file_path,
                "uploaded_at": document.uploaded_at.isoformat() if document.uploaded_at else None,
                "extracted_text_optional": document.extracted_text_optional,
            }
            for document in sorted(business.documents, key=lambda item: item.uploaded_at, reverse=True)
        ],
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "category": task.category,
                "status": task.status,
                "created_at": task.created_at.isoformat() if task.created_at else None,
                "updated_at": task.updated_at.isoformat() if task.updated_at else None,
            }
            for task in sorted(business.tasks, key=lambda item: (item.status, item.created_at))
        ],
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "message": message.message,
                "created_at": message.created_at.isoformat() if message.created_at else None,
            }
            for message in sorted(business.message_logs, key=lambda item: item.created_at, reverse=True)
        ],
        "latest_scoring": latest_scoring,
    }
    profile["completeness"] = calculate_completeness(profile)
    return profile


def load_business_profile(business_id: int | None) -> dict | None:
    if not business_id:
        return None
    with SessionLocal() as session:
        business = get_business_with_related(session, business_id)
        if business is None:
            return None
        return business_to_dict(business)


def render_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="aii-hero">
            <div class="eyebrow">InsuranceLens AI</div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def inject_theme_css() -> None:
    mode = st.session_state.get("theme_mode", "light")
    if mode == "light":
        bg = "#FCFAF8"
        text = "#302C34"
        card = "#FFFFFF"
        sidebar = "#FFFBFC"
        muted = "#6C6770"
        border = "#E6DEE3"
        hero_wash = "rgba(159, 18, 57, 0.05)"
        brand_accent = "#C61B46"
        soft_accent = "#F9E8EE"
        shadow = "rgba(71, 39, 50, 0.08)"
    else:
        bg = "#0B1220"
        text = "#E5E7EB"
        card = "#111827"
        sidebar = "#0F172A"
        muted = "#9CA3AF"
        border = "rgba(148, 163, 184, 0.22)"
        hero_wash = "rgba(159, 18, 57, 0.16)"
        brand_accent = "#F9A8C4"
        soft_accent = "rgba(159, 18, 57, 0.18)"
        shadow = "rgba(15, 23, 42, 0.18)"

    st.markdown(
        f"""
        <style>
            html, body, [class*="css"] {{
                font-family: "Inter", "Avenir Next", "Segoe UI", sans-serif;
                font-size: 17px;
            }}
            body {{
                line-height: 1.6;
            }}
            .stApp {{
                background:
                    linear-gradient(180deg, rgba(255,255,255,0.92) 0%, rgba(252,250,248,0.96) 100%),
                    {bg};
                color: {text};
            }}
            [data-testid="stAppViewContainer"] {{
                background: transparent;
            }}
            [data-testid="stSidebar"] {{
                background: linear-gradient(180deg, {sidebar} 0%, {card} 100%);
                border-right: 1px solid {border};
                min-width: 21rem !important;
                width: 21rem !important;
            }}
            [data-testid="stSidebar"] * {{
                color: {text};
            }}
            [data-testid="stMainBlockContainer"],
            .block-container {{
                padding-top: 2.4rem;
                padding-bottom: 2.5rem;
                padding-left: 1.9rem;
                padding-right: 1.9rem;
                max-width: 100% !important;
                width: 100% !important;
            }}
            [data-testid="stSidebarNav"] {{
                margin-top: 0.65rem;
            }}
            [data-testid="stSidebarNav"] ul {{
                gap: 0.3rem;
            }}
            [data-testid="stSidebarNav"] a,
            [data-testid="stSidebarNav"] a span,
            [data-testid="stSidebarNav"] button,
            [data-testid="stSidebarNav"] button span {{
                font-size: 1.16rem !important;
                line-height: 1.45 !important;
                font-weight: 600 !important;
            }}
            [data-testid="stSidebarNav"] [aria-current="page"] {{
                font-weight: 700 !important;
            }}
            [data-testid="stSidebar"] .stMarkdown h3 {{
                font-size: 1.25rem;
            }}
            [data-testid="stSidebar"] .stCaption,
            [data-testid="stSidebar"] label,
            [data-testid="stSidebar"] p {{
                font-size: 1.02rem;
            }}
            .aii-hero {{
                padding: 0.25rem 0 1.45rem;
                margin-bottom: 1.8rem;
                border-radius: 0;
                background: transparent;
                border: none;
                box-shadow: none;
            }}
            .aii-hero h1 {{
                margin: 0.18rem 0 0.5rem;
                font-size: 3.55rem;
                line-height: 1.06;
                letter-spacing: -0.055em;
                color: {text};
                max-width: 920px;
            }}
            .aii-hero p {{
                margin: 0;
                color: {muted};
                max-width: 860px;
                font-size: 1.24rem;
                line-height: 1.72;
            }}
            .eyebrow {{
                letter-spacing: 0.04em;
                font-size: 1.16rem;
                color: {brand_accent};
                font-weight: 700;
                margin-bottom: 0.45rem;
                line-height: 1.2;
            }}
            .aii-card {{
                background: {card};
                border: 1px solid {border};
                border-radius: 26px;
                padding: 1.35rem 1.45rem;
                height: 100%;
                box-shadow: 0 12px 30px {shadow};
            }}
            .aii-card h3, .aii-card h4 {{
                margin: 0 0 0.35rem;
                color: {text};
                letter-spacing: -0.02em;
            }}
            .aii-card h3 {{
                font-size: 1.9rem;
            }}
            .aii-card h4 {{
                font-size: 1.55rem;
                line-height: 1.3;
            }}
            .aii-muted {{
                color: {muted};
                margin: 0;
                font-size: 1.04rem;
                line-height: 1.72;
            }}
            .aii-card-subtle {{
                background: linear-gradient(180deg, rgba(255,255,255,0.96) 0%, {hero_wash} 100%);
            }}
            .aii-choice-card {{
                text-align: center;
                min-height: 244px;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                gap: 1.15rem;
            }}
            .aii-choice-card.selected {{
                border: 2px solid {PRIMARY_COLOR};
                box-shadow: 0 18px 36px rgba(159, 18, 57, 0.12);
            }}
            .aii-choice-icon {{
                width: 102px;
                height: 102px;
                margin: 0 auto;
                display: flex;
                align-items: center;
                justify-content: center;
                color: #3F3B43;
            }}
            .aii-choice-icon svg {{
                width: 82px;
                height: 82px;
                stroke: currentColor;
                stroke-width: 2.6;
                stroke-linecap: round;
                stroke-linejoin: round;
            }}
            .aii-choice-card h4 {{
                font-size: 1.48rem;
                margin: 0;
                min-height: 3.5rem;
                display: flex;
                align-items: center;
                justify-content: center;
                text-align: center;
            }}
            .aii-choice-card.selected h4,
            .aii-choice-card.selected .aii-choice-icon {{
                color: {PRIMARY_COLOR};
            }}
            .aii-mini-stat {{
                padding: 1rem 1.1rem;
                border-radius: 18px;
                border: 1px solid {border};
                background: {card};
                box-shadow: 0 8px 20px {shadow};
            }}
            .aii-mini-stat strong {{
                display: block;
                font-size: 1.86rem;
                color: {text};
                letter-spacing: -0.04em;
            }}
            .aii-section-title {{
                margin: 0 0 1.1rem;
            }}
            .aii-section-title h2 {{
                margin: 0;
                font-size: 2.5rem;
                line-height: 1.08;
                letter-spacing: -0.04em;
            }}
            .aii-section-title p {{
                margin: 0.45rem 0 0;
                color: {muted};
                max-width: 840px;
                font-size: 1.08rem;
            }}
            .status-chip {{
                display: inline-flex;
                align-items: center;
                gap: 0.35rem;
                padding: 0.36rem 0.78rem;
                border-radius: 999px;
                font-size: 0.88rem;
                font-weight: 700;
                color: white;
            }}
            .score-gauge {{
                width: 254px;
                height: 254px;
                border-radius: 999px;
                display: flex;
                align-items: center;
                justify-content: center;
                margin: 0 auto;
            }}
            .score-gauge-inner {{
                width: 176px;
                height: 176px;
                border-radius: 999px;
                background: {card};
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                border: 1px solid {border};
            }}
            .score-value {{
                font-size: 2.85rem;
                font-weight: 800;
                line-height: 1;
                color: {text};
            }}
            .score-label {{
                color: {muted};
                margin-top: 0.35rem;
                font-size: 1.04rem;
            }}
            .aii-driver-value {{
                font-size: 1.88rem;
                font-weight: 800;
                letter-spacing: -0.04em;
                color: {text};
                margin: 0.2rem 0 0.35rem;
            }}
            .aii-driver-meta {{
                color: {muted};
                font-size: 0.98rem;
            }}
            .aii-inline-kpi {{
                display: inline-flex;
                align-items: center;
                gap: 0.35rem;
                border-radius: 999px;
                padding: 0.28rem 0.66rem;
                background: {soft_accent};
                color: {PRIMARY_COLOR};
                font-weight: 700;
                font-size: 0.9rem;
            }}
            .aii-benefit-row {{
                display: flex;
                align-items: center;
                gap: 1.15rem;
                margin-top: 0.95rem;
            }}
            .aii-benefit-donut {{
                width: 112px;
                height: 112px;
                border-radius: 999px;
                display: flex;
                align-items: center;
                justify-content: center;
                flex: 0 0 auto;
            }}
            .aii-benefit-donut-inner {{
                width: 78px;
                height: 78px;
                border-radius: 999px;
                background: {card};
                border: 1px solid {border};
                display: flex;
                align-items: center;
                justify-content: center;
                flex-direction: column;
            }}
            .aii-benefit-donut-inner strong {{
                font-size: 1.14rem;
                color: {text};
                line-height: 1;
            }}
            .aii-benefit-note {{
                color: {muted};
                font-size: 0.95rem;
                margin-top: 0.55rem;
            }}
            .aii-stepper {{
                display: grid;
                grid-template-columns: repeat(5, minmax(0, 1fr));
                gap: 0.4rem;
                align-items: start;
                margin: 0 0 1.25rem;
            }}
            .aii-step {{
                position: relative;
                text-align: center;
                padding-top: 0.2rem;
            }}
            .aii-step::after {{
                content: "";
                position: absolute;
                top: 1rem;
                left: calc(50% + 1.1rem);
                width: calc(100% - 2.2rem);
                height: 2px;
                background: {border};
            }}
            .aii-step:last-child::after {{
                display: none;
            }}
            .aii-step-circle {{
                width: 2.35rem;
                height: 2.35rem;
                margin: 0 auto 0.5rem;
                border-radius: 999px;
                border: 2px solid {border};
                background: {card};
                display: flex;
                align-items: center;
                justify-content: center;
                font-weight: 700;
                color: {muted};
                position: relative;
                z-index: 1;
            }}
            .aii-step.active .aii-step-circle,
            .aii-step.complete .aii-step-circle {{
                border-color: {PRIMARY_COLOR};
                color: {PRIMARY_COLOR};
            }}
            .aii-step.complete::after {{
                background: {PRIMARY_COLOR};
            }}
            .aii-step-label {{
                color: {muted};
                font-size: 0.97rem;
            }}
            .aii-step.active .aii-step-label,
            .aii-step.complete .aii-step-label {{
                color: {text};
                font-weight: 600;
            }}
            .message-card {{
                padding: 1rem 1.1rem;
                border-radius: 14px;
                background: {card};
                border: 1px solid {border};
                margin-bottom: 0.65rem;
            }}
            div[data-testid="stMetric"] {{
                background: {card};
                border: 1px solid {border};
                border-radius: 22px;
                padding: 1rem 1.1rem;
            }}
            .stButton > button,
            .stDownloadButton > button,
            .stFormSubmitButton > button {{
                border-radius: 999px;
                min-height: 3.45rem;
                font-weight: 700;
                font-size: 1.02rem;
                border-width: 1.5px;
                box-shadow: none;
            }}
            .stButton > button[kind="primary"],
            .stDownloadButton > button[kind="primary"],
            .stFormSubmitButton > button[kind="primary"] {{
                background: {PRIMARY_COLOR};
                border-color: {PRIMARY_COLOR};
                color: white;
            }}
            .stButton > button[kind="secondary"],
            .stDownloadButton > button[kind="secondary"],
            .stFormSubmitButton > button[kind="secondary"] {{
                background: white;
                border-color: {PRIMARY_COLOR};
                color: {PRIMARY_COLOR};
            }}
            .stTextInput input,
            .stTextArea textarea,
            div[data-baseweb="select"] > div,
            div[data-baseweb="base-input"] > div,
            .stNumberInput input {{
                border-radius: 18px !important;
                border-color: {border} !important;
                background: {card} !important;
                color: {text} !important;
                font-size: 1.02rem !important;
            }}
            .stTextInput label,
            .stTextArea label,
            .stSelectbox label,
            .stNumberInput label,
            .stMultiSelect label {{
                color: {text} !important;
                font-weight: 600;
                font-size: 1rem !important;
            }}
            [data-testid="stMarkdownContainer"] p,
            [data-testid="stMarkdownContainer"] li,
            .stCaption,
            .stCheckbox label,
            .stRadio label,
            .stToggle label {{
                font-size: 1.02rem;
                line-height: 1.7;
            }}
            .stAlert {{
                border-radius: 18px;
                border: 1px solid {border};
            }}
            details {{
                border: 1px solid {border};
                border-radius: 20px;
                background: {card};
            }}
            details summary {{
                padding: 0.95rem 1.1rem;
                font-size: 1rem;
            }}
            @media (max-width: 980px) {{
                .aii-hero h1 {{
                    font-size: 2.65rem;
                }}
                .aii-stepper {{
                    grid-template-columns: repeat(2, minmax(0, 1fr));
                }}
                .aii-step::after {{
                    display: none;
                }}
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown("### Workspace")
        dark_mode = st.toggle("Dark mode", value=st.session_state.get("theme_mode") == "dark")
        desired_mode = "dark" if dark_mode else "light"
        if desired_mode != st.session_state.get("theme_mode"):
            st.session_state["theme_mode"] = desired_mode
            st.rerun()

        with SessionLocal() as session:
            businesses = list_businesses(session)
            options = [None] + [business.id for business in businesses]
            labels = {None: "None selected"} | {business.id: business.name for business in businesses}
            current = st.session_state.get("current_business_id")
            if current not in labels:
                current = None
            selected = st.selectbox(
                "Current profile",
                options=options,
                index=options.index(current) if current in options else 0,
                format_func=lambda item: labels[item],
                key="sidebar_business_selector",
            )
            if selected != st.session_state.get("current_business_id"):
                st.session_state["current_business_id"] = selected
                st.session_state["wizard_step"] = 1
                st.rerun()

        current_profile = load_business_profile(st.session_state.get("current_business_id"))
        if current_profile:
            st.caption(f"Completeness: {current_profile['completeness']['percent']}%")
        else:
            st.caption("Create a business profile to start the 10-minute guided intake.")

        st.markdown("---")
        st.markdown("### Broker Mode")
        if st.session_state.get("broker_mode"):
            st.success("Broker mode enabled")
            if st.button("Exit Broker Mode", use_container_width=True):
                st.session_state["broker_mode"] = False
                st.rerun()
        else:
            passcode = st.text_input("Passcode", type="password", key="broker_passcode_input")
            if st.button("Unlock Broker Mode", use_container_width=True):
                expected = st.secrets.get("BROKER_PASSCODE", None) if hasattr(st, "secrets") else None
                if not expected:
                    import os

                    expected = os.getenv("BROKER_PASSCODE", "")
                if passcode and passcode == expected:
                    st.session_state["broker_mode"] = True
                    st.toast("Broker mode enabled")
                    st.rerun()
                else:
                    st.error("Incorrect passcode.")


def render_page(title: str, subtitle: str) -> None:
    ensure_session_state()
    inject_theme_css()
    render_sidebar()
    render_header(title, subtitle)


def render_score_gauge(score: int, label: str, status: str) -> None:
    color = status_color(status)
    st.markdown(
        f"""
        <div class="score-gauge" style="background: conic-gradient({color} 0deg {score * 3.6}deg, rgba(148,163,184,0.18) {score * 3.6}deg 360deg);">
            <div class="score-gauge-inner">
                <div class="score-value">{score}</div>
                <div class="score-label">{label}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_card(title: str, score: int, status: str, helper_text: str) -> None:
    color = status_color(status)
    st.markdown(
        f"""
        <div class="aii-card">
            <div class="status-chip" style="background:{color};">{status}</div>
            <h3 style="margin-top:0.8rem;">{title}</h3>
            <p class="aii-muted">Score: <b>{score}</b></p>
            <p class="aii-muted">{helper_text}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_step_indicator(step: int, total_steps: int, labels: list[str]) -> None:
    pills = []
    for index, label in enumerate(labels, start=1):
        if index < step:
            state = "complete"
        elif index == step:
            state = "active"
        else:
            state = ""
        pills.append(
            f'<div class="aii-step {state}">'
            f'<div class="aii-step-circle">{index}</div>'
            f'<div class="aii-step-label">{label}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="aii-stepper">{"".join(pills)}</div>', unsafe_allow_html=True)


def render_section_heading(title: str, subtitle: str | None = None) -> None:
    subtitle_html = f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(
        f"""
        <div class="aii-section-title">
            <h2>{title}</h2>
            {subtitle_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_business_type_picker(selected_value: str | None, key_name: str) -> str:
    normalized_selected_value = normalize_business_type(selected_value)
    normalized_prefill = normalize_business_type(st.session_state.get("intake_business_type_prefill"))
    initial = normalized_selected_value or normalized_prefill or next(iter(BUSINESS_TYPE_OPTIONS))
    st.session_state.setdefault(key_name, initial)
    current = normalize_business_type(st.session_state.get(key_name, initial)) or initial
    st.session_state[key_name] = current
    items = list(BUSINESS_TYPE_OPTIONS.items())
    for row_start in range(0, len(items), 3):
        row_items = items[row_start : row_start + 3]
        cols = st.columns(3)
        for column, (business_type, label) in zip(cols, row_items):
            selected = current == business_type
            with column:
                st.markdown(
                    f"""
                    <div class="aii-card aii-choice-card {'selected' if selected else ''}">
                        <div class="aii-choice-icon">{BUSINESS_TYPE_ICONS[business_type]}</div>
                        <h4>{label}</h4>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    "Selected" if selected else "Select",
                    key=f"{key_name}_{business_type}",
                    use_container_width=True,
                    type="primary" if selected else "secondary",
                ):
                    st.session_state[key_name] = business_type
                    st.session_state["intake_business_type_prefill"] = business_type
                    st.rerun()
    return st.session_state.get(key_name, initial)


def safe_filename(filename: str) -> str:
    path = Path(filename)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem).strip("._") or "upload"
    suffix = re.sub(r"[^A-Za-z0-9.]+", "", path.suffix) or ""
    return f"{stem}{suffix}"


def save_uploaded_file(uploaded_file, business_id: int) -> tuple[str, str]:
    business_dir = UPLOADS_DIR / str(business_id)
    business_dir.mkdir(parents=True, exist_ok=True)
    cleaned_name = safe_filename(uploaded_file.name)
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    final_name = f"{timestamp}_{uuid.uuid4().hex[:8]}_{cleaned_name}"
    final_path = business_dir / final_name
    final_path.write_bytes(uploaded_file.getbuffer())
    relative_path = final_path.relative_to(ROOT_DIR).as_posix()
    return final_name, relative_path


def resolve_local_path(relative_path: str) -> Path:
    return ROOT_DIR / relative_path


def flatten_parsed_fields(parsed: dict) -> list[tuple[str, str]]:
    labels = []
    sections = {
        "business": {"name": "Business name", "business_type": "Business type"},
        "operations": {
            "cooking_type": "Cooking type",
            "alcohol": "Alcohol",
            "alcohol_hours_start": "Alcohol hours start",
            "alcohol_hours_end": "Alcohol hours end",
            "delivery_type": "Delivery",
        },
        "location": {
            "address": "Address",
            "city": "City",
            "state": "State",
            "zip": "ZIP",
            "year_built": "Year built",
            "sprinklers": "Sprinklers",
            "hood_suppression": "Hood / suppression",
            "alarms": "Alarms / cameras",
            "occupancy": "Occupancy",
        },
        "employees": {
            "employee_count": "Employee count",
            "full_time_count": "Full-time count",
            "part_time_count": "Part-time count",
            "seasonal": "Seasonal staff",
        },
    }
    for section, mapping in sections.items():
        values = parsed.get(section, {})
        for key, label in mapping.items():
            value = values.get(key)
            if field_present(value):
                labels.append((label, str(value)))
    if parsed.get("claims_history_status"):
        labels.append(("Claims history", parsed["claims_history_status"]))
    if parsed.get("claims"):
        labels.append(("Detected claims", ", ".join(item["claim_type"] for item in parsed["claims"])))
    return labels


def apply_parsed_fields(business_id: int, parsed: dict) -> None:
    business_payload = {k: v for k, v in parsed.get("business", {}).items() if field_present(v)}
    operations_payload = {k: v for k, v in parsed.get("operations", {}).items() if field_present(v)}
    location_payload = {k: v for k, v in parsed.get("location", {}).items() if field_present(v)}
    employees_payload = {k: v for k, v in parsed.get("employees", {}).items() if field_present(v)}
    claims_history_status = parsed.get("claims_history_status")
    claims = parsed.get("claims", [])

    with SessionLocal() as session:
        if business_payload:
            update_business_core(session, business_id, **business_payload)
        if operations_payload:
            upsert_operations(session, business_id, **operations_payload)
        if location_payload:
            upsert_location(session, business_id, **location_payload)
        if employees_payload:
            upsert_employees(session, business_id, **employees_payload)
        if claims_history_status or claims:
            replace_claims(session, business_id, claims_history_status, claims)
        session.commit()


def run_and_persist_scoring(business_id: int) -> dict | None:
    profile = load_business_profile(business_id)
    if not profile:
        return None
    scoring = compute_scores(profile)
    with SessionLocal() as session:
        save_scoring_result(session, business_id, scoring)
        sync_tasks_from_fix_plan(session, business_id, scoring["fix_plan"])
        session.commit()
    refreshed_profile = load_business_profile(business_id)
    scoring["profile"] = refreshed_profile
    return scoring


def build_acord_export(profile: dict, scoring: dict | None = None) -> dict:
    business = profile.get("business", {})
    operations = profile.get("operations", {})
    location = profile.get("location", {})
    employees = profile.get("employees", {})
    claims = profile.get("claims", [])
    lease = profile.get("lease_requirement", {})
    completeness = profile.get("completeness", {})

    return {
        "commercial_application": {
            "applicant_name": business.get("name"),
            "business_type": business.get("business_type"),
            "address": location.get("address"),
            "city": location.get("city"),
            "state": location.get("state"),
            "zip": location.get("zip"),
            "claims_history": business.get("claims_history_status"),
            "completeness_percent": completeness.get("percent"),
        },
        "general_liability": {
            "alcohol": operations.get("alcohol"),
            "alcohol_hours_start": operations.get("alcohol_hours_start"),
            "alcohol_hours_end": operations.get("alcohol_hours_end"),
            "delivery_type": operations.get("delivery_type"),
            "claims": claims,
            "score": scoring["subscores"]["gl_score"] if scoring else None,
            "status": scoring["statuses"]["general_liability"] if scoring else None,
        },
        "workers_comp": {
            "employee_count": employees.get("employee_count"),
            "full_time_count": employees.get("full_time_count"),
            "part_time_count": employees.get("part_time_count"),
            "seasonal": employees.get("seasonal"),
            "score": scoring["subscores"]["wc_score"] if scoring else None,
            "status": scoring["statuses"]["workers_comp"] if scoring else None,
        },
        "property": {
            "year_built": location.get("year_built"),
            "sprinklers": location.get("sprinklers"),
            "hood_suppression": location.get("hood_suppression"),
            "alarms": location.get("alarms"),
            "occupancy": location.get("occupancy"),
            "lease_requirements_detected": lease,
            "score": scoring["subscores"]["property_score"] if scoring else None,
            "status": scoring["statuses"]["property"] if scoring else None,
        },
    }


def json_download_string(payload: dict) -> str:
    return json.dumps(payload, indent=2)


def require_current_business() -> dict | None:
    profile = load_business_profile(st.session_state.get("current_business_id"))
    if profile is None:
        st.info("Select or create a business profile on the intake page to continue.")
        st.page_link("pages/2_Intake_Wizard.py", label="Start / Resume Intake")
        return None
    return profile


def seed_demo_data() -> int:
    with SessionLocal() as session:
        existing = next((business for business in list_businesses(session) if business.name == "Golden Hour Cafe"), None)
        if existing:
            return existing.id
        business = create_business(session, "Golden Hour Cafe", "restaurants_cafes")
        update_business_core(session, business.id, claims_history_status="yes")
        upsert_operations(
            session,
            business.id,
            cooking_type="fryer",
            alcohol="yes",
            alcohol_hours_start="11:00 AM",
            alcohol_hours_end="11:30 PM",
            delivery_type="doordash",
        )
        upsert_location(
            session,
            business.id,
            address="123 Market Street",
            city="Oakland",
            state="CA",
            zip="94607",
            year_built="1978",
            sprinklers="yes",
            hood_suppression="yes",
            alarms="yes",
            occupancy="multi-tenant",
        )
        upsert_employees(
            session,
            business.id,
            employee_count=8,
            full_time_count=5,
            part_time_count=3,
            seasonal="no",
        )
        replace_claims(
            session,
            business.id,
            "yes",
            [
                {
                    "claim_type": "slip/fall",
                    "description": "Customer slipped near the drink station.",
                    "approx_date": "08/2024",
                    "estimated_cost": 6500,
                }
            ],
        )

        demo_dir = UPLOADS_DIR / str(business.id)
        demo_dir.mkdir(parents=True, exist_ok=True)
        relative_path = f"data/uploads/{business.id}/demo_lease.pdf"
        absolute_path = ROOT_DIR / relative_path
        lease_lines = [
            "Tenant shall maintain Commercial General Liability insurance.",
            "Limits required: $1,000,000 each occurrence and $2,000,000 general aggregate.",
            "Landlord shall be named as additional insured.",
            "A waiver of subrogation is required.",
            "Coverage shall be primary and noncontributory.",
            "Tenant shall provide 30 days notice of cancellation.",
        ]
        pdf = canvas.Canvas(str(absolute_path), pagesize=LETTER)
        y = 760
        for line in lease_lines:
            pdf.drawString(72, y, line)
            y -= 20
        pdf.save()
        extracted_text = "\n".join(lease_lines)
        db_add_document(
            session,
            business.id,
            "lease",
            "demo_lease.pdf",
            relative_path,
            extracted_text_optional=extracted_text,
        )
        upsert_lease_requirement(session, business.id, **detect_lease_requirements(extracted_text))
        add_message_log(session, business.id, "broker", "Please confirm the hood suppression service tag date.")
        session.commit()

    run_and_persist_scoring(business.id)
    return business.id
