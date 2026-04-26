import streamlit as st

from backend.pdf_reports import build_broker_submission_packet, build_smb_readiness_report
from backend.utils import build_acord_export, json_download_string, render_page, require_current_business, run_and_persist_scoring


render_page(
    "Reports & Exports",
    "Download the SMB-facing report, structured JSON exports, and broker-ready submission materials generated entirely on your machine.",
)

profile = require_current_business()
if profile is None:
    st.stop()

scoring = run_and_persist_scoring(profile["business"]["id"])
profile = scoring["profile"]
acord_export = build_acord_export(profile, scoring)
smb_pdf = build_smb_readiness_report(profile, scoring)
broker_pdf = build_broker_submission_packet(profile, scoring, acord_export)
json_blob = json_download_string(acord_export)
business_slug = profile["business"]["name"].lower().replace(" ", "_")

download_col1, download_col2 = st.columns(2)
with download_col1:
    st.markdown("### SMB-facing downloads")
    st.download_button(
        "Download SMB Readiness Report PDF",
        data=smb_pdf,
        file_name=f"{business_slug}_readiness_report.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
    st.download_button(
        "Download ACORD-compatible JSON",
        data=json_blob,
        file_name=f"{business_slug}_acord_compatible.json",
        mime="application/json",
        use_container_width=True,
    )

with download_col2:
    st.markdown("### Broker-facing downloads")
    st.download_button(
        "Download Broker Submission Packet PDF",
        data=broker_pdf,
        file_name=f"{business_slug}_broker_packet.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
    st.caption("Broker packet download is available here and inside Broker Portal.")

with st.expander("Preview JSON export", expanded=False):
    st.code(json_blob, language="json")
