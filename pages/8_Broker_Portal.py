from datetime import datetime

import pandas as pd
import streamlit as st

from backend.db import SessionLocal, add_message_log, list_businesses
from backend.pdf_reports import build_broker_submission_packet
from backend.utils import (
    BUSINESS_TYPE_OPTIONS,
    build_acord_export,
    document_type_label,
    json_download_string,
    load_business_profile,
    money,
    render_page,
    run_and_persist_scoring,
)


render_page(
    "Broker Portal",
    "Review submission quality, inspect structured details, add request-for-info notes, and export broker-ready packets.",
)

if not st.session_state.get("broker_mode"):
    st.warning("Broker Mode is required for this page.")
    st.stop()

with SessionLocal() as session:
    businesses = list_businesses(session)

if not businesses:
    st.info("No submissions yet. Create or import a business profile first.")
    st.stop()

rows = []
for business in businesses:
    profile = load_business_profile(business.id)
    latest_scoring = profile.get("latest_scoring")
    rows.append(
        {
            "Business": business.name,
            "Type": BUSINESS_TYPE_OPTIONS.get(business.business_type, "Not set"),
            "Completeness %": profile["completeness"]["percent"],
            "Risk status": latest_scoring["statuses"]["overall"] if latest_scoring else "Pending",
            "Last updated": datetime.fromisoformat(profile["business"]["updated_at"]).strftime("%Y-%m-%d %H:%M"),
            "Business ID": business.id,
        }
    )

summary_df = pd.DataFrame(rows)
st.dataframe(summary_df.drop(columns=["Business ID"]), use_container_width=True, hide_index=True)

selected_id = st.selectbox(
    "Open submission",
    options=[row["Business ID"] for row in rows],
    format_func=lambda item: next(row["Business"] for row in rows if row["Business ID"] == item),
)
if selected_id != st.session_state.get("current_business_id"):
    st.session_state["current_business_id"] = selected_id

scoring = run_and_persist_scoring(selected_id)
profile = scoring["profile"]
acord_export = build_acord_export(profile, scoring)
broker_pdf = build_broker_submission_packet(profile, scoring, acord_export)
json_blob = json_download_string(acord_export)
business_slug = profile["business"]["name"].lower().replace(" ", "_")

metric_col1, metric_col2, metric_col3 = st.columns(3)
with metric_col1:
    st.metric("Completeness", f"{profile['completeness']['percent']}%")
with metric_col2:
    st.metric("Overall status", scoring["statuses"]["overall"])
with metric_col3:
    st.metric("Overall score", scoring["overall_score"])

download_col1, download_col2 = st.columns(2)
with download_col1:
    st.download_button(
        "Download Broker Packet PDF",
        data=broker_pdf,
        file_name=f"{business_slug}_broker_packet.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
with download_col2:
    st.download_button(
        "Download ACORD-compatible JSON",
        data=json_blob,
        file_name=f"{business_slug}_acord_compatible.json",
        mime="application/json",
        use_container_width=True,
    )

profile_col1, profile_col2 = st.columns(2)

with profile_col1:
    with st.expander("Structured profile", expanded=True):
        st.json(
            {
                "business": profile["business"],
                "operations": profile["operations"],
                "location": profile["location"],
                "employees": profile["employees"],
                "claims": profile["claims"],
            },
            expanded=False,
        )
    with st.expander("Documents", expanded=True):
        if not profile["documents"]:
            st.caption("No documents uploaded.")
        else:
            for document in profile["documents"]:
                st.write(f"{document_type_label(document['doc_type'])} · {document['filename']} · {document['file_path']}")

with profile_col2:
    with st.expander("Detected lease requirements", expanded=True):
        lease = profile["lease_requirement"]
        if not any(lease.get(key) for key in ["gl_limit_each_occ", "gl_aggregate", "additional_insured", "waiver_subro", "primary_noncontrib", "cancellation_notice_days"]):
            st.caption("No lease requirements detected yet.")
        else:
            st.write(f"Each occurrence limit: {lease.get('gl_limit_each_occ') or 'Not found'}")
            st.write(f"Aggregate limit: {lease.get('gl_aggregate') or 'Not found'}")
            st.write(f"Additional insured: {lease.get('additional_insured') or 'Not found'}")
            st.write(f"Waiver of subrogation: {lease.get('waiver_subro') or 'Not found'}")
            st.write(f"Primary/noncontributory: {lease.get('primary_noncontrib') or 'Not found'}")
            st.write(f"Cancellation notice days: {lease.get('cancellation_notice_days') or 'Not found'}")
    with st.expander("Claims summary", expanded=False):
        if not profile["claims"]:
            st.caption("No claim rows on file.")
        else:
            for claim in profile["claims"]:
                st.write(
                    f"{claim['claim_type']} · {claim['approx_date'] or 'Date not provided'} · {money(claim['estimated_cost'])}"
                )

st.markdown("### Request info notes")
with st.form("broker_request_info_form", clear_on_submit=True):
    broker_note = st.text_area(
        "Message to store on this submission",
        placeholder="Example: Please upload a current COI and confirm whether the hood suppression system is serviced annually.",
        height=120,
    )
    send_note = st.form_submit_button("Save request-for-info note", type="primary")
    if send_note:
        if not broker_note.strip():
            st.warning("Enter a note before saving.")
        else:
            with SessionLocal() as session:
                add_message_log(session, selected_id, "broker", broker_note.strip())
                session.commit()
            st.toast("Broker note saved.")
            st.rerun()

if not profile["messages"]:
    st.caption("No notes saved yet.")
else:
    for message in profile["messages"]:
        st.markdown(
            f"""
            <div class="message-card">
                <strong>{message['role'].upper()}</strong><br/>
                {message['message']}<br/>
                <span class="aii-muted">{message['created_at']}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
