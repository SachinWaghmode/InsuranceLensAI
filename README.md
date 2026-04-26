# Am I Insurable?

`Am I Insurable?` is a local-first Streamlit app for Retail & E-commerce, Restaurants & Cafes, Offices, Salons, Fitness Studio, and Other Businesses. It stores all structured data in SQLite, stores uploads on disk, generates local PDFs, and includes an SMB flow plus a broker review portal.

## What It Includes

- Guided SMB intake with save/resume business profiles
- Local document upload storage under `data/uploads/<business_id>/`
- PDF lease text extraction with regex-based lease requirement detection
- Voice intake page with transcript parsing and pluggable provider hooks
- Explainable scoring engine with blockers and fix-it tasks
- SMB Readiness Report PDF and Broker Submission Packet PDF
- ACORD-compatible JSON field-set export for submission workflows
- Broker mode protected by a passcode from `.env`

## Local macOS Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

## Environment Variables on macOS

Create a local `.env` file:

```bash
cp .env.example .env
```

Load the variables into your shell if needed:

```bash
export $(grep -v '^#' .env | xargs)
```

The app also loads `.env` automatically via `python-dotenv`.

Environment variables:

- `BROKER_PASSCODE`: passcode used to unlock Broker Mode in the UI
- `VOICE_PROVIDER`: currently supports `local`

## Running the App

```bash
streamlit run app.py
```

The SQLite database is created at `data/app.db`. Uploaded files are stored in `data/uploads/<business_id>/`.

## Demo Data

Use the `Create Demo Data` button on the Home page to generate:

- A sample café business profile
- A sample lease PDF stored locally
- Detected lease requirements
- Example scoring, tasks, and a broker note

## App Structure

```text
app.py
pages/
backend/
.streamlit/config.toml
data/
```

## Notes

- No external APIs are required for the MVP.
- Audio transcription is stubbed by design. Audio files are stored locally and the provider interface is ready for a future cloud integration.
- Lease extraction is intentionally lightweight for the MVP. If text extraction fails, the file is still stored and visible in the broker workflow.
