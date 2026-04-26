from __future__ import annotations

import contextlib
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright
from sqlalchemy import select

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import SessionLocal, UPLOADS_DIR
from backend.models import Business


APP_PORT = 8512
APP_URL = f"http://127.0.0.1:{APP_PORT}"
DESKTOP_DIR = Path.home() / "Desktop"
SAMPLE_DIR = DESKTOP_DIR / "sample"
WORK_DIR = Path("/tmp/insurancelens_restaurant_camera_demo")
VIDEO_DIR = WORK_DIR / "video"
DOWNLOADS_DIR = DESKTOP_DIR / "InsuranceLens_restaurant_camera_downloads"
OUTPUT_WEBM = DESKTOP_DIR / "InsuranceLens_restaurants_camera_demo.webm"
OUTPUT_MP4 = DESKTOP_DIR / "InsuranceLens_restaurants_camera_demo.mp4"

DEMO_BUSINESS_NAME = "Plug & Play Cafe LLC"
LEASE_PATH = SAMPLE_DIR / "lease.pdf"
REGISTRATION_PATH = SAMPLE_DIR / "Registration.pdf"
FIRE_CERT_PATH = SAMPLE_DIR / "fire certificate.pdf"
SECURITY_CAMERA_PATH = ROOT_DIR / "cctv.png"


def wait(page, ms: int) -> None:
    page.wait_for_timeout(ms)


def wait_for_app_ready(timeout_seconds: int = 45) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        with contextlib.suppress(Exception):
            with urllib.request.urlopen(APP_URL, timeout=2) as response:
                if response.status == 200:
                    return
        time.sleep(1)
    raise RuntimeError(f"Streamlit app did not become ready at {APP_URL}")


def ensure_streamlit_server() -> subprocess.Popen[str] | None:
    with contextlib.suppress(Exception):
        with urllib.request.urlopen(APP_URL, timeout=2) as response:
            if response.status == 200:
                return None

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "app.py",
        "--server.port",
        str(APP_PORT),
        "--server.headless",
        "true",
    ]
    process = subprocess.Popen(
        command,
        cwd=ROOT_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    wait_for_app_ready()
    return process


def stop_streamlit_server(process: subprocess.Popen[str] | None) -> None:
    if process is None:
        return
    with contextlib.suppress(Exception):
        process.terminate()
        process.wait(timeout=8)
    with contextlib.suppress(Exception):
        if process.poll() is None:
            process.kill()


def ensure_assets_exist() -> None:
    required_paths = [
        LEASE_PATH,
        REGISTRATION_PATH,
        FIRE_CERT_PATH,
        SECURITY_CAMERA_PATH,
    ]
    missing = [str(path) for path in required_paths if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing demo asset(s): {', '.join(missing)}")


def reset_demo_business() -> None:
    with SessionLocal() as session:
        businesses = session.execute(
            select(Business).where(Business.name == DEMO_BUSINESS_NAME)
        ).scalars().all()
        for business in businesses:
            upload_dir = UPLOADS_DIR / str(business.id)
            if upload_dir.exists():
                shutil.rmtree(upload_dir)
            session.delete(business)
        session.commit()


def prepare_output_dirs() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    if DOWNLOADS_DIR.exists():
        shutil.rmtree(DOWNLOADS_DIR)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    for path in (OUTPUT_WEBM, OUTPUT_MP4):
        if path.exists():
            path.unlink()


def open_dropdown_and_pick(page, label: str, value: str, search: bool = False) -> None:
    locator = page.locator(f'input[aria-label*="{label}"]').last
    locator.click()
    wait(page, 350)
    if search:
        locator.press("Meta+A")
        wait(page, 80)
        locator.press("Backspace")
        wait(page, 80)
        locator.press_sequentially(value, delay=24)
        wait(page, 280)
        page.keyboard.press("Enter")
        wait(page, 220)
        page.keyboard.press("Escape")
        wait(page, 420)
        return
    page.get_by_role("option", name=value, exact=True).last.click()
    wait(page, 550)


def select_current_profile(page, business_name: str) -> None:
    page.locator('input[aria-label*="Current profile"]').click()
    wait(page, 400)
    page.get_by_role("option", name=business_name, exact=True).last.click()
    wait(page, 1800)


def navigate_sidebar(page, label: str, wait_text: str | None = None) -> None:
    nav = page.locator('[data-testid="stSidebarNav"]')
    nav.get_by_text(label, exact=True).click()
    wait(page, 1400)
    if wait_text:
        page.get_by_text(wait_text, exact=False).first.wait_for(timeout=20000)
        wait(page, 800)


def slow_scroll(page, total_pixels: int, steps: int = 7, pause_ms: int = 260) -> None:
    increment = max(1, int(total_pixels / max(1, steps)))
    for _ in range(steps):
        page.mouse.wheel(0, increment)
        wait(page, pause_ms)


def scroll_to_top(page) -> None:
    page.evaluate("window.scrollTo(0, 0)")
    wait(page, 700)


def clear_and_type_input(page, locator, value: str, delay: int = 38) -> None:
    locator.click()
    wait(page, 120)
    locator.press("Meta+A")
    locator.press("Backspace")
    wait(page, 100)
    locator.type(value, delay=delay)


def read_overall_score(page) -> int:
    return int(page.locator(".score-value").first.inner_text().strip())


def upload_document(page, document_label: str, file_path: Path) -> None:
    open_dropdown_and_pick(page, "Upload type", document_label)
    page.locator('input[type="file"]').set_input_files(str(file_path))
    wait(page, 650)
    page.get_by_role("button", name="Save uploads", exact=True).click()
    wait(page, 3800)


def save_download(page, button_name: str, target_dir: Path) -> Path:
    with page.expect_download() as download_info:
        page.get_by_role("button", name=button_name, exact=True).click()
    download = download_info.value
    target_path = target_dir / download.suggested_filename
    download.save_as(str(target_path))
    wait(page, 1200)
    return target_path


def maybe_expand_document(page, filename: str) -> None:
    with contextlib.suppress(Exception):
        page.get_by_text(filename, exact=False).first.click()
        wait(page, 1200)


def maybe_expand_json_preview(page) -> None:
    with contextlib.suppress(Exception):
        page.get_by_text("Preview JSON export", exact=False).first.click()
        wait(page, 800)


def record_demo_video() -> tuple[Path, list[Path], int, int]:
    downloads: list[Path] = []
    initial_score = 0
    final_score = 0
    recorded_video_path: Path | None = None

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1600, "height": 900},
            record_video_dir=str(VIDEO_DIR),
            record_video_size={"width": 1600, "height": 900},
            accept_downloads=True,
        )
        page = context.new_page()
        page.goto(APP_URL, wait_until="domcontentloaded")
        page.get_by_text("Choose your business type", exact=True).wait_for(timeout=20000)
        wait(page, 2200)

        slow_scroll(page, 260, steps=4, pause_ms=260)
        wait(page, 700)
        page.get_by_role("button", name="Select", exact=True).nth(0).click()
        wait(page, 900)
        page.get_by_role(
            "button",
            name="Start Restaurants & Cafes Intake",
            exact=True,
        ).click()
        page.get_by_text("Create a new profile", exact=True).wait_for(timeout=20000)
        wait(page, 1700)

        clear_and_type_input(
            page,
            page.locator('input[aria-label="Business name"]').last,
            DEMO_BUSINESS_NAME,
            delay=60,
        )
        wait(page, 500)
        open_dropdown_and_pick(page, "Business type", "Restaurants & Cafes", search=True)
        wait(page, 500)
        page.get_by_role("button", name="Create profile", exact=True).click()
        wait(page, 1900)

        select_current_profile(page, DEMO_BUSINESS_NAME)
        wait(page, 1800)
        slow_scroll(page, 200, steps=4, pause_ms=220)
        wait(page, 800)

        page.get_by_role("button", name="Save & Continue", exact=True).click()
        page.get_by_text("Step 2: Operations", exact=False).wait_for(timeout=20000)
        wait(page, 1200)

        open_dropdown_and_pick(page, "Cooking type", "Fryer")
        open_dropdown_and_pick(page, "Does the business serve alcohol?", "No")
        open_dropdown_and_pick(page, "Delivery", "DoorDash")
        slow_scroll(page, 180, steps=3, pause_ms=240)
        wait(page, 500)
        page.get_by_role("button", name="Save & Continue", exact=True).click()
        page.get_by_text("Step 3: Location & Building", exact=False).wait_for(timeout=20000)
        wait(page, 1300)

        clear_and_type_input(page, page.locator('input[aria-label="Address (optional)"]').last, "2948 29th Ave", delay=32)
        clear_and_type_input(page, page.locator('input[aria-label="City"]').last, "Oakland", delay=32)
        clear_and_type_input(page, page.locator('input[aria-label="State"]').last, "CA", delay=45)
        clear_and_type_input(page, page.locator('input[aria-label="ZIP"]').last, "94601", delay=38)
        open_dropdown_and_pick(page, "Year built", "1968", search=True)
        open_dropdown_and_pick(page, "Sprinklers", "Not sure")
        open_dropdown_and_pick(page, "Hood / suppression", "Yes")
        open_dropdown_and_pick(page, "Alarms / cameras", "No")
        open_dropdown_and_pick(page, "Occupancy", "Multi-tenant")
        slow_scroll(page, 280, steps=5, pause_ms=240)
        wait(page, 700)
        page.get_by_role("button", name="Save & Continue", exact=True).click()
        page.get_by_text("Step 4: Employees", exact=False).wait_for(timeout=20000)
        wait(page, 1300)

        clear_and_type_input(page, page.locator('input[aria-label="Employee count"]').last, "15", delay=50)
        clear_and_type_input(page, page.locator('input[aria-label="Full-time count"]').last, "9", delay=50)
        clear_and_type_input(page, page.locator('input[aria-label="Part-time count"]').last, "6", delay=50)
        open_dropdown_and_pick(page, "Seasonal staff", "No")
        slow_scroll(page, 160, steps=3, pause_ms=240)
        wait(page, 600)
        page.get_by_role("button", name="Save & Continue", exact=True).click()
        page.get_by_text("Step 5: Claims History", exact=False).wait_for(timeout=20000)
        wait(page, 1300)

        open_dropdown_and_pick(page, "Any claims in the last 3 to 5 years?", "Yes")
        page.locator('input[aria-label="Claim type"]').last.click()
        wait(page, 350)
        page.get_by_role("option", name="theft", exact=True).last.click()
        wait(page, 500)
        page.keyboard.press("Escape")
        wait(page, 450)
        page.locator('textarea[aria-label="Short description"]').last.fill(
            "After-hours break-in with stolen POS tablets and minor front-door damage."
        )
        wait(page, 400)
        clear_and_type_input(
            page,
            page.locator('input[aria-label="Approximate date (optional MM/YYYY)"]').last,
            "09/2024",
            delay=34,
        )
        clear_and_type_input(
            page,
            page.locator('input[aria-label="Estimated cost (optional)"]').last,
            "12000",
            delay=36,
        )
        slow_scroll(page, 260, steps=4, pause_ms=240)
        wait(page, 700)
        page.get_by_role("button", name="Save & Finish", exact=True).click()
        page.get_by_text("Readiness Dashboard", exact=False).last.wait_for(timeout=25000)
        wait(page, 1200)

        navigate_sidebar(page, "Upload Documents & Photos", "Detected from lease")
        wait(page, 1200)
        upload_document(page, "Lease", LEASE_PATH)
        upload_document(page, "Business registration", REGISTRATION_PATH)
        upload_document(page, "Fire certificate", FIRE_CERT_PATH)
        slow_scroll(page, 520, steps=6, pause_ms=270)
        maybe_expand_document(page, "lease.pdf")
        slow_scroll(page, 560, steps=6, pause_ms=270)
        wait(page, 1200)

        navigate_sidebar(page, "Readiness Dashboard", "Overall readiness")
        initial_score = read_overall_score(page)
        wait(page, 3200)
        slow_scroll(page, 620, steps=6, pause_ms=320)
        wait(page, 2500)
        slow_scroll(page, 780, steps=7, pause_ms=300)
        wait(page, 2600)

        navigate_sidebar(page, "Upload Documents & Photos", "Detected from lease")
        upload_document(page, "Security cameras", SECURITY_CAMERA_PATH)
        slow_scroll(page, 620, steps=6, pause_ms=270)
        maybe_expand_document(page, "cctv.png")
        wait(page, 1600)

        navigate_sidebar(page, "Start / Resume Intake", "Step 5: Claims History")
        page.get_by_role("button", name="Back", exact=True).click()
        wait(page, 1000)
        page.get_by_role("button", name="Back", exact=True).click()
        page.get_by_text("Step 3: Location & Building", exact=False).wait_for(timeout=20000)
        wait(page, 1200)
        open_dropdown_and_pick(page, "Alarms / cameras", "Yes")
        slow_scroll(page, 180, steps=3, pause_ms=240)
        wait(page, 500)
        page.get_by_role("button", name="Save & Continue", exact=True).click()
        page.get_by_text("Step 4: Employees", exact=False).wait_for(timeout=20000)
        wait(page, 900)

        navigate_sidebar(page, "Readiness Dashboard", "Overall readiness")
        final_score = read_overall_score(page)
        wait(page, 3200)
        slow_scroll(page, 620, steps=6, pause_ms=320)
        wait(page, 2400)
        slow_scroll(page, 760, steps=7, pause_ms=300)
        wait(page, 2200)

        navigate_sidebar(page, "Reports & Exports", "SMB-facing downloads")
        wait(page, 2400)
        downloads.append(save_download(page, "Download SMB Readiness Report PDF", DOWNLOADS_DIR))
        downloads.append(save_download(page, "Download ACORD-compatible JSON", DOWNLOADS_DIR))
        downloads.append(save_download(page, "Download Broker Submission Packet PDF", DOWNLOADS_DIR))
        maybe_expand_json_preview(page)
        slow_scroll(page, 320, steps=4, pause_ms=260)
        wait(page, 1800)

        video = page.video
        context.close()
        browser.close()
        recorded_video_path = Path(video.path())

    if recorded_video_path is None:
        raise RuntimeError("Playwright did not produce a video file.")
    shutil.copy2(recorded_video_path, OUTPUT_WEBM)
    if final_score <= initial_score:
        raise RuntimeError(
            f"Expected the final readiness score to increase. Initial={initial_score}, final={final_score}"
        )
    return OUTPUT_WEBM, downloads, initial_score, final_score


def convert_webm_to_mp4(source: Path, target: Path) -> Path:
    ffmpeg_candidates = [
        Path.home() / "Library" / "Caches" / "ms-playwright" / "ffmpeg-1011" / "ffmpeg-mac",
        Path.home() / "Library" / "Caches" / "ms-playwright" / "ffmpeg-1012" / "ffmpeg-mac",
        Path("/opt/homebrew/bin/ffmpeg"),
        Path("/usr/local/bin/ffmpeg"),
    ]
    ffmpeg_path = next((candidate for candidate in ffmpeg_candidates if candidate.exists()), None)
    if ffmpeg_path is None:
        return source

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
    ensure_assets_exist()
    prepare_output_dirs()
    reset_demo_business()
    server_process = ensure_streamlit_server()
    try:
        webm_path, downloads, initial_score, final_score = record_demo_video()
        final_video_path = convert_webm_to_mp4(webm_path, OUTPUT_MP4)
    finally:
        stop_streamlit_server(server_process)

    print(f"Video saved to {final_video_path}")
    print(f"Initial readiness score after core docs: {initial_score}")
    print(f"Final readiness score after camera proof + confirmation: {final_score}")
    print("Downloads saved to:")
    for path in downloads:
        print(f" - {path}")


if __name__ == "__main__":
    main()
