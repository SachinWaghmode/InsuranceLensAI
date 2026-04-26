import streamlit as st

from backend.db import SessionLocal, add_document
from backend.utils import (
    apply_parsed_fields,
    flatten_parsed_fields,
    load_business_profile,
    render_page,
    require_current_business,
    resolve_local_path,
    save_uploaded_file,
)
from backend.voice_provider import get_voice_provider


render_page(
    "Voice Intake",
    "Paste a transcript, optionally store an audio file locally, and use the rule-based parser to prefill intake fields before you confirm them.",
)

profile = require_current_business()
if profile is None:
    st.stop()

provider = get_voice_provider()
business_id = profile["business"]["id"]
st.caption(f"Current business: {profile['business']['name']} · Provider: {provider.__class__.__name__}")

with st.form("audio_form", clear_on_submit=True):
    audio_file = st.file_uploader(
        "Optional audio file",
        type=["wav", "m4a"],
        help="Stored locally as document type `audio`. Real transcription is intentionally not enabled in the MVP.",
    )
    save_audio = st.form_submit_button("Store audio file")
    if save_audio:
        if not audio_file:
            st.warning("Choose an audio file first.")
        else:
            filename, relative_path = save_uploaded_file(audio_file, business_id)
            with SessionLocal() as session:
                add_document(session, business_id, "audio", filename, relative_path, extracted_text_optional=None)
                session.commit()
            transcript = provider.transcribe_audio(str(resolve_local_path(relative_path)))
            if transcript:
                st.success("Audio stored and transcript returned by provider.")
            else:
                st.info("Audio stored locally. Transcription not enabled yet.")
            st.rerun()

with st.form("transcript_form"):
    transcript_text = st.text_area(
        "Paste transcript",
        height=260,
        placeholder="Example: We run a café in Oakland, CA 94607. We have a fryer, eight employees, and we serve beer until 11:30 pm...",
    )
    parse_clicked = st.form_submit_button("Parse Transcript", type="primary")
    if parse_clicked:
        parsed = provider.extract_structured_fields(transcript_text)
        st.session_state["voice_parse_result"] = parsed
        st.session_state["voice_parse_source_business_id"] = business_id
        st.toast("Transcript parsed. Review the detected fields below.")
        st.rerun()

parsed = st.session_state.get("voice_parse_result", {})
source_business_id = st.session_state.get("voice_parse_source_business_id")

st.markdown("### Parsed fields to confirm")
if not parsed or source_business_id != business_id:
    st.caption("No parsed transcript yet for this business.")
else:
    flattened = flatten_parsed_fields(parsed)
    if not flattened:
        st.warning("The local parser did not find strong matches in the transcript.")
    else:
        cols = st.columns(2)
        for index, (label, value) in enumerate(flattened):
            with cols[index % 2]:
                st.markdown(
                    f"""
                    <div class="aii-card">
                        <h4>{label}</h4>
                        <p class="aii-muted">{value}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        reviewed = st.checkbox("I reviewed these suggestions and want to apply them to this profile.")
        if st.button("Apply parsed fields", type="primary", disabled=not reviewed):
            apply_parsed_fields(business_id, parsed)
            st.toast("Parsed fields applied. Review them in the intake wizard.")
            st.switch_page("pages/2_Intake_Wizard.py")

st.markdown("### Existing audio uploads")
profile = load_business_profile(business_id)
audio_documents = [doc for doc in profile["documents"] if doc["doc_type"] == "audio"]
if not audio_documents:
    st.caption("No audio files stored for this business yet.")
else:
    for document in audio_documents:
        st.markdown(
            f"""
            <div class="aii-card">
                <h4>{document['filename']}</h4>
                <p class="aii-muted">{document['file_path']}</p>
                <p class="aii-muted">Transcription not enabled yet.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
