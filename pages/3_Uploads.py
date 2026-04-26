import streamlit as st

from backend.db import SessionLocal, add_document, upsert_lease_requirement
from backend.extraction import detect_lease_requirements, extract_text_if_supported
from backend.utils import (
    document_type_label,
    load_business_profile,
    render_page,
    require_current_business,
    resolve_local_path,
    save_uploaded_file,
)


UPLOAD_DOCUMENT_TYPE_OPTIONS = [
    "lease",
    "business_registration",
    "fire_certificate",
    "security_cameras",
    "coi",
    "policy",
    "photo",
    "other",
]


def confidence_color(label: str) -> str:
    if label == "High":
        return "#22C55E"
    if label == "Needs confirmation":
        return "#F59E0B"
    return "#64748B"


render_page(
    "Upload Documents & Photos",
    "Store files locally, extract lease text when possible, and review the detected landlord requirements in one place.",
)

profile = require_current_business()
if profile is None:
    st.stop()

business_id = profile["business"]["id"]
st.caption(f"Current business: {profile['business']['name']}")

with st.form("upload_documents_form", clear_on_submit=True):
    doc_type = st.selectbox(
        "Upload type",
        options=UPLOAD_DOCUMENT_TYPE_OPTIONS,
        format_func=document_type_label,
    )
    files = st.file_uploader(
        "Upload files",
        type=["pdf", "png", "jpg", "jpeg"],
        accept_multiple_files=True,
        help="Upload lease, business registration, fire certificate, security cameras, previous insurance documents, and other supporting files.",
    )
    submit_upload = st.form_submit_button("Save uploads", type="primary")

if submit_upload:
    if not files:
        st.warning("Select at least one file to upload.")
    else:
        with st.status("Saving files locally...", expanded=True) as status:
            with SessionLocal() as session:
                for uploaded_file in files:
                    stored_name, relative_path = save_uploaded_file(uploaded_file, business_id)
                    extracted_text = extract_text_if_supported(resolve_local_path(relative_path))
                    add_document(
                        session,
                        business_id,
                        doc_type,
                        stored_name,
                        relative_path,
                        extracted_text_optional=extracted_text or None,
                    )
                    st.write(f"Saved `{stored_name}`")
                    if doc_type == "lease":
                        detected = detect_lease_requirements(extracted_text or "")
                        upsert_lease_requirement(session, business_id, **detected)
                        st.write("Updated lease detection fields.")
                session.commit()
            status.update(label="Uploads saved", state="complete")
        st.toast("Files stored locally.")
        st.rerun()

profile = load_business_profile(business_id)

st.markdown("### Detected from lease")
lease = profile["lease_requirement"]
if not lease or not any(lease.get(key) for key in ["gl_limit_each_occ", "gl_aggregate", "additional_insured", "waiver_subro", "primary_noncontrib", "cancellation_notice_days"]):
    st.info("Upload a lease PDF to populate this panel. If extraction fails, the file is still stored for review.")
else:
    confidence = lease.get("confidence_json", {})
    fields = [
        ("Each occurrence limit", lease.get("gl_limit_each_occ"), confidence.get("gl_limit_each_occ", "Not found")),
        ("Aggregate limit", lease.get("gl_aggregate"), confidence.get("gl_aggregate", "Not found")),
        ("Additional insured", lease.get("additional_insured"), confidence.get("additional_insured", "Not found")),
        ("Waiver of subrogation", lease.get("waiver_subro"), confidence.get("waiver_subro", "Not found")),
        ("Primary/noncontributory", lease.get("primary_noncontrib"), confidence.get("primary_noncontrib", "Not found")),
        (
            "Cancellation notice days",
            lease.get("cancellation_notice_days"),
            confidence.get("cancellation_notice_days", "Not found"),
        ),
    ]
    cols = st.columns(3)
    for index, (label, value, confidence_label) in enumerate(fields):
        with cols[index % 3]:
            st.markdown(
                f"""
                <div class="aii-card">
                    <h4>{label}</h4>
                    <p class="aii-muted">Value: <b>{value if value not in (None, '') else 'Not found'}</b></p>
                    <div class="status-chip" style="background:{confidence_color(confidence_label)};">{confidence_label}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

st.markdown("### Uploaded files")
documents = profile["documents"]
if not documents:
    st.caption("No files uploaded yet.")
else:
    for document in documents:
        with st.expander(f"{document['filename']} · {document_type_label(document['doc_type'])}"):
            st.write(f"Stored at `{document['file_path']}`")
            st.write(f"Uploaded: {document['uploaded_at']}")
            if document["extracted_text_optional"]:
                st.text_area(
                    "Extracted text preview",
                    value=document["extracted_text_optional"][:1500],
                    height=180,
                    disabled=True,
                    key=f"extracted_{document['id']}",
                )
