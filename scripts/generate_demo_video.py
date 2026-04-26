from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas
from sqlalchemy import select

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import SessionLocal, UPLOADS_DIR, add_document, add_message_log, create_business
from backend.db import replace_claims, upsert_employees, upsert_lease_requirement, upsert_location, upsert_operations
from backend.db import update_business_core
from backend.extraction import detect_lease_requirements
from backend.models import Business
from backend.utils import run_and_persist_scoring


APP_URL = "http://127.0.0.1:8512"
DESKTOP_DIR = Path.home() / "Desktop"
SAMPLE_DIR = DESKTOP_DIR / "sample"
WORK_DIR = Path("/tmp/insurancelens_demo")
TXT_DIR = WORK_DIR / "txt"
PDF_DIR = WORK_DIR / "pdfs"
DOWNLOADS_DIR = WORK_DIR / "downloads"
VIDEO_DIR = WORK_DIR / "video"
OUTPUT_WEBM = DESKTOP_DIR / "InsuranceLens_AI_demo_workflow.webm"
OUTPUT_MP4 = DESKTOP_DIR / "InsuranceLens_AI_demo_workflow.mp4"
DEMO_BUSINESS_NAME = "Plug & Play Cafe LLC Demo"


def extract_docx_to_txt(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["textutil", "-convert", "txt", "-output", str(target), str(source)],
        check=True,
    )


def text_to_pdf(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(target), pagesize=LETTER)
    width, height = LETTER
    x = 54
    y = height - 54
    for raw_line in source.read_text().splitlines():
        line = raw_line.rstrip()
        if not line:
            y -= 12
        else:
            for offset in range(0, len(line), 96):
                pdf.drawString(x, y, line[offset : offset + 96])
                y -= 14
                if y < 54:
                    pdf.showPage()
                    y = height - 54
        if y < 54:
            pdf.showPage()
            y = height - 54
    pdf.save()


def prepare_sample_documents() -> dict[str, dict[str, Path | str]]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    TXT_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)

    source_map = {
        "lease": SAMPLE_DIR / "Plug_and_Play_Cafe_LLC_Commercial_Lease_Sample.docx",
        "business_registration": SAMPLE_DIR / "Plug_and_Play_Cafe_LLC_Business_Registration_Sample.docx",
        "fire_certificate": SAMPLE_DIR / "Plug_and_Play_Cafe_LLC_Fire_and_Safety_Certificate_Sample.docx",
    }
    outputs: dict[str, dict[str, Path | str]] = {}
    for doc_type, source in source_map.items():
        txt_path = TXT_DIR / f"{doc_type}.txt"
        pdf_path = PDF_DIR / f"{doc_type}.pdf"
        extract_docx_to_txt(source, txt_path)
        text_to_pdf(txt_path, pdf_path)
        outputs[doc_type] = {
            "source": source,
            "txt": txt_path,
            "pdf": pdf_path,
            "text": txt_path.read_text(),
        }
    return outputs


def reset_demo_business(session) -> None:
    existing_businesses = session.execute(
        select(Business).where(Business.name == DEMO_BUSINESS_NAME)
    ).scalars().all()
    for business in existing_businesses:
        upload_dir = UPLOADS_DIR / str(business.id)
        if upload_dir.exists():
            shutil.rmtree(upload_dir)
        session.delete(business)
    session.flush()


def build_demo_business(sample_docs: dict[str, dict[str, Path | str]]) -> int:
    with SessionLocal() as session:
        reset_demo_business(session)
        business = create_business(session, DEMO_BUSINESS_NAME, "restaurants_cafes")
        update_business_core(session, business.id, claims_history_status="yes")
        upsert_operations(
            session,
            business.id,
            cooking_type="fryer",
            alcohol="no",
            alcohol_hours_start=None,
            alcohol_hours_end=None,
            delivery_type="doordash",
        )
        upsert_location(
            session,
            business.id,
            address="2948 29th Ave",
            city="Oakland",
            state="CA",
            zip="94601",
            year_built="1968",
            sprinklers="not sure",
            hood_suppression="yes",
            alarms="no",
            occupancy="multi-tenant",
        )
        upsert_employees(
            session,
            business.id,
            employee_count=15,
            full_time_count=9,
            part_time_count=6,
            seasonal="no",
        )
        replace_claims(
            session,
            business.id,
            "yes",
            [
                {
                    "claim_type": "fire",
                    "description": "Small grease-fire incident near the prep area; no serious injuries reported.",
                    "approx_date": "09/2024",
                    "estimated_cost": 12000.0,
                }
            ],
        )

        business_upload_dir = UPLOADS_DIR / str(business.id)
        business_upload_dir.mkdir(parents=True, exist_ok=True)
        filename_map = {
            "lease": "plug_and_play_cafe_lease_demo.pdf",
            "business_registration": "plug_and_play_cafe_business_registration_demo.pdf",
            "fire_certificate": "plug_and_play_cafe_fire_certificate_demo.pdf",
        }
        doc_type_labels = {
            "lease": "lease",
            "business_registration": "business_registration",
            "fire_certificate": "fire_certificate",
        }

        for doc_type, payload in sample_docs.items():
            final_name = filename_map[doc_type]
            final_path = business_upload_dir / final_name
            shutil.copy2(payload["pdf"], final_path)
            relative_path = final_path.relative_to(ROOT_DIR).as_posix()
            add_document(
                session,
                business.id,
                doc_type_labels[doc_type],
                final_name,
                relative_path,
                extracted_text_optional=str(payload["text"]),
            )

        lease_data = detect_lease_requirements(str(sample_docs["lease"]["text"]))
        upsert_lease_requirement(session, business.id, **lease_data)
        add_message_log(
            session,
            business.id,
            "broker",
            "Please confirm whether the current policy includes additional insured wording to match the lease.",
        )
        session.commit()
        business_id = business.id

    run_and_persist_scoring(business_id)
    return business_id


def wait(page, ms: int) -> None:
    page.wait_for_timeout(ms)


def navigate_sidebar(page, label: str) -> None:
    nav = page.locator('[data-testid="stSidebarNav"]')
    nav.get_by_text(label, exact=True).click()


def select_current_profile(page, business_name: str) -> None:
    page.get_by_label("Current profile").click()
    wait(page, 400)
    page.get_by_text(business_name, exact=True).last.click()
    wait(page, 1800)


def slow_scroll(page, total_pixels: int, steps: int = 8, pause_ms: int = 250) -> None:
    increment = max(1, int(total_pixels / max(1, steps)))
    for _ in range(steps):
        page.mouse.wheel(0, increment)
        wait(page, pause_ms)


def maybe_expand_document(page, text: str) -> None:
    try:
        page.get_by_text(text, exact=False).first.click()
        wait(page, 1400)
    except PlaywrightTimeoutError:
        pass


def save_download(page, button_name: str, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    with page.expect_download() as download_info:
        page.get_by_role("button", name=button_name).click()
    download = download_info.value
    download.save_as(str(target_dir / download.suggested_filename))
    wait(page, 1400)


def render_title_card(page) -> None:
    page.set_content(
        """
        <html>
            <body style="margin:0;background:#FCFAF8;font-family:Inter,system-ui,sans-serif;color:#302C34;display:flex;align-items:center;justify-content:center;height:100vh;">
                <div style="width:980px;padding:40px 60px;border-radius:28px;border:1px solid #E6DEE3;background:#fff;box-shadow:0 12px 30px rgba(71,39,50,0.08);">
                    <div style="font-size:26px;font-weight:800;letter-spacing:0.02em;color:#C61B46;margin-bottom:18px;">InsuranceLens AI</div>
                    <div style="font-size:52px;line-height:1.04;font-weight:800;letter-spacing:-0.04em;margin-bottom:18px;">Demo workflow walkthrough</div>
                    <div style="font-size:22px;line-height:1.5;color:#6C6770;margin-bottom:24px;">This demo covers the local-first small-business flow from profile setup to dashboard review and final exports.</div>
                    <ol style="font-size:22px;line-height:1.7;margin:0;padding-left:28px;color:#302C34;">
                        <li>Create and select the business profile</li>
                        <li>Review uploaded sample documents and lease extraction</li>
                        <li>Walk through readiness score, blockers, next steps, and rating drivers</li>
                        <li>Show SMB and broker-facing downloads</li>
                    </ol>
                </div>
            </body>
        </html>
        """,
        wait_until="load",
    )
    wait(page, 3000)


def record_demo_video(business_name: str) -> Path:
    for output_path in [OUTPUT_WEBM, OUTPUT_MP4]:
        if output_path.exists():
            output_path.unlink()

    saved_video_path: Path | None = None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1600, "height": 1020},
            record_video_dir=str(VIDEO_DIR),
            record_video_size={"width": 1600, "height": 1020},
            accept_downloads=True,
        )
        page = context.new_page()
        video = page.video

        render_title_card(page)

        page.goto(APP_URL, wait_until="domcontentloaded")
        page.get_by_text("See how ready your business is for insurance", exact=True).wait_for(timeout=20000)
        wait(page, 2200)

        select_current_profile(page, business_name)
        wait(page, 1400)

        navigate_sidebar(page, "Start / Resume Intake")
        page.get_by_text("Start / Resume Intake", exact=True).last.wait_for(timeout=20000)
        wait(page, 2200)
        slow_scroll(page, 500, steps=4, pause_ms=300)
        wait(page, 2200)

        navigate_sidebar(page, "Upload Documents & Photos")
        page.get_by_text("Detected from lease", exact=True).wait_for(timeout=20000)
        wait(page, 2600)
        slow_scroll(page, 850, steps=5, pause_ms=300)
        wait(page, 1600)
        maybe_expand_document(page, "plug_and_play_cafe_lease_demo.pdf")
        wait(page, 1600)

        navigate_sidebar(page, "Readiness Dashboard")
        page.get_by_text("Readiness Dashboard", exact=True).last.wait_for(timeout=20000)
        wait(page, 3000)
        slow_scroll(page, 450, steps=4, pause_ms=350)
        wait(page, 2600)
        slow_scroll(page, 850, steps=6, pause_ms=300)
        wait(page, 2800)
        slow_scroll(page, 950, steps=6, pause_ms=300)
        wait(page, 2600)

        navigate_sidebar(page, "Reports & Exports")
        page.get_by_text("SMB-facing downloads", exact=True).wait_for(timeout=20000)
        wait(page, 2600)
        save_download(page, "Download SMB Readiness Report PDF", DOWNLOADS_DIR)
        save_download(page, "Download ACORD-compatible JSON", DOWNLOADS_DIR)
        save_download(page, "Download Broker Submission Packet PDF", DOWNLOADS_DIR)
        wait(page, 2200)

        context.close()
        saved_video_path = Path(video.path())
        browser.close()

    if saved_video_path is None:
        raise RuntimeError("Video path was not created.")
    shutil.copy2(saved_video_path, OUTPUT_WEBM)
    return OUTPUT_WEBM


def convert_webm_to_mp4(source: Path, target: Path) -> Path:
    ffmpeg_path = Path.home() / "Library" / "Caches" / "ms-playwright" / "ffmpeg-1011" / "ffmpeg-mac"
    commands = [
        [
            str(ffmpeg_path),
            "-y",
            "-i",
            str(source),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        [
            str(ffmpeg_path),
            "-y",
            "-i",
            str(source),
            "-c:v",
            "h264_videotoolbox",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
    ]
    for command in commands:
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode == 0:
            return target
    return source


def main() -> None:
    sample_docs = prepare_sample_documents()
    business_id = build_demo_business(sample_docs)
    print(f"Prepared demo business {DEMO_BUSINESS_NAME} (id={business_id})")
    webm_path = record_demo_video(DEMO_BUSINESS_NAME)
    final_path = convert_webm_to_mp4(webm_path, OUTPUT_MP4)
    print(f"Video saved to {final_path}")
    print(f"Supporting downloads saved to {DOWNLOADS_DIR}")


if __name__ == "__main__":
    main()
