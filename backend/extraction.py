from __future__ import annotations

import re
from pathlib import Path

from PyPDF2 import PdfReader


HIGH = "High"
NEEDS_CONFIRMATION = "Needs confirmation"
NOT_FOUND = "Not found"


AMOUNT_CAPTURE = r"\$?\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.\d{2})?)"


def extract_text_from_pdf(file_path: str | Path) -> str:
    try:
        reader = PdfReader(str(file_path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return text.strip()
    except Exception:
        return ""


def extract_text_if_supported(file_path: str | Path) -> str:
    path = Path(file_path)
    if path.suffix.lower() == ".pdf":
        return extract_text_from_pdf(path)
    return ""


def _normalize_amount(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.replace(" ", "")
    if not cleaned.startswith("$"):
        cleaned = f"${cleaned}"
    return cleaned


def _search_amount(text: str, patterns: list[str]) -> tuple[str | None, str]:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            return _normalize_amount(match.group(1)), HIGH
    fallback_amounts = re.findall(AMOUNT_CAPTURE, text, flags=re.IGNORECASE)
    if fallback_amounts:
        return _normalize_amount(fallback_amounts[0]), NEEDS_CONFIRMATION
    return None, NOT_FOUND


def _flag_keyword(text: str, pattern: str) -> tuple[str | None, str]:
    if re.search(pattern, text, flags=re.IGNORECASE):
        return "yes", HIGH
    return None, NOT_FOUND


def _find_notice_days(text: str) -> tuple[int | None, str]:
    patterns = [
        r"notice of cancellation[^0-9]{0,20}([0-9]{1,3})\s+days?",
        r"([0-9]{1,3})\s+days?[^a-zA-Z]{0,10}notice of cancellation",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            return int(match.group(1)), HIGH
    return None, NOT_FOUND


def detect_lease_requirements(text: str) -> dict:
    raw_text = text or ""
    each_occurrence, each_occ_conf = _search_amount(
        raw_text,
        [
            rf"each occurrence[^$0-9]{{0,25}}{AMOUNT_CAPTURE}",
            rf"{AMOUNT_CAPTURE}[^a-zA-Z]{{0,15}}each occurrence",
            rf"per occurrence[^$0-9]{{0,25}}{AMOUNT_CAPTURE}",
            rf"general liability[^$0-9]{{0,80}}each occurrence[^$0-9]{{0,25}}{AMOUNT_CAPTURE}",
        ],
    )
    aggregate, aggregate_conf = _search_amount(
        raw_text,
        [
            rf"general aggregate[^$0-9]{{0,25}}{AMOUNT_CAPTURE}",
            rf"{AMOUNT_CAPTURE}[^a-zA-Z]{{0,15}}general aggregate",
            rf"aggregate[^$0-9]{{0,25}}{AMOUNT_CAPTURE}",
        ],
    )
    additional_insured, ai_conf = _flag_keyword(raw_text, r"additional insured")
    waiver_subro, waiver_conf = _flag_keyword(raw_text, r"waiver of subrogation")
    primary_noncontrib, pnc_conf = _flag_keyword(raw_text, r"primary and noncontributory|primary noncontributory")
    cancellation_notice_days, cancellation_conf = _find_notice_days(raw_text)

    confidence = {
        "gl_limit_each_occ": each_occ_conf,
        "gl_aggregate": aggregate_conf,
        "additional_insured": ai_conf,
        "waiver_subro": waiver_conf,
        "primary_noncontrib": pnc_conf,
        "cancellation_notice_days": cancellation_conf,
    }

    return {
        "gl_limit_each_occ": each_occurrence,
        "gl_aggregate": aggregate,
        "additional_insured": additional_insured,
        "waiver_subro": waiver_subro,
        "primary_noncontrib": primary_noncontrib,
        "cancellation_notice_days": cancellation_notice_days,
        "confidence_json": confidence,
    }
