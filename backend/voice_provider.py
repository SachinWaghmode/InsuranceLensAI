from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from datetime import datetime


class BaseVoiceProvider(ABC):
    @abstractmethod
    def transcribe_audio(self, file_path: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def extract_structured_fields(self, transcript: str) -> dict:
        raise NotImplementedError


def _normalize_time(match: tuple[str, str, str]) -> str:
    hour, minute, meridiem = match
    minute = minute or "00"
    normalized = datetime.strptime(f"{hour}:{minute} {meridiem.upper()}", "%I:%M %p")
    return normalized.strftime("%I:%M %p").lstrip("0")


def _detect_with_keywords(text: str, keyword: str) -> str | None:
    if keyword not in text:
        return None
    window_pattern = rf"(.{{0,30}}{re.escape(keyword)}.{{0,30}})"
    match = re.search(window_pattern, text)
    window = match.group(1) if match else text
    if re.search(r"\b(not sure|unknown|unsure)\b", window):
        return "not sure"
    if re.search(r"\b(no|none|without|don't|do not)\b", window):
        return "no"
    if re.search(r"\b(yes|have|has|with|equipped|installed)\b", window):
        return "yes"
    return None


class DefaultLocalVoiceProvider(BaseVoiceProvider):
    def transcribe_audio(self, file_path: str) -> str:
        return ""

    def extract_structured_fields(self, transcript: str) -> dict:
        text = (transcript or "").strip()
        lower = text.lower()
        result = {
            "business": {},
            "operations": {},
            "location": {},
            "employees": {},
            "claims_history_status": None,
            "claims": [],
            "meta": {"provider": "local", "mode": "rule-based"},
        }
        if not text:
            return result

        name_match = re.search(r"(called|named)\s+([A-Z][A-Za-z0-9 '&-]{2,80})", text)
        if name_match:
            result["business"]["name"] = name_match.group(2).strip()

        business_type_patterns = {
            "restaurants_cafes": r"\brestaurant\b|\bcafe\b|\bcaf\u00e9\b|\bcoffee shop\b|\bbakery\b|\bbistro\b|\bbar\b|\btavern\b|\bpub\b",
            "retail_ecommerce": r"\bretail\b|\be-?commerce\b|\bonline store\b|\bboutique\b|\bstore\b|\bshop\b",
            "offices": r"\boffice\b|\bconsulting\b|\bagency\b|\baccounting\b|\blaw office\b|\bprofessional services\b",
            "salons": r"\bsalon\b|\bspa\b|\bbarber\b|\bbeauty\b|\bnail salon\b",
            "fitness_studio": r"\bfitness\b|\bgym\b|\byoga\b|\bpilates\b|\bworkout\b|\btraining studio\b",
            "other_businesses": r"\bcleaning\b|\bcontractor\b|\brepair\b|\bservice business\b|\bother business\b",
        }
        for business_type, pattern in business_type_patterns.items():
            if re.search(pattern, lower):
                result["business"]["business_type"] = business_type
                break

        cooking_map = {
            "open flame": r"open flame|charbroil|grill|wood fire|gas range",
            "fryer": r"fryer|deep fry|fried food",
            "light": r"light cooking|warming|panini|microwave|reheat",
            "none": r"no cooking|serve only packaged|cold prep only",
        }
        for cooking_type, pattern in cooking_map.items():
            if re.search(pattern, lower):
                result["operations"]["cooking_type"] = cooking_type
                break

        if re.search(r"beer|wine|cocktail|liquor|alcohol", lower):
            result["operations"]["alcohol"] = "yes"
        elif re.search(r"no alcohol|don't serve alcohol|do not serve alcohol", lower):
            result["operations"]["alcohol"] = "no"

        time_matches = re.findall(r"\b(1[0-2]|0?[1-9])(?::([0-5][0-9]))?\s*(am|pm)\b", lower)
        if len(time_matches) >= 2:
            result["operations"]["alcohol_hours_start"] = _normalize_time(time_matches[0])
            result["operations"]["alcohol_hours_end"] = _normalize_time(time_matches[1])

        if "doordash" in lower:
            result["operations"]["delivery_type"] = "doordash"
        elif "uber eats" in lower:
            result["operations"]["delivery_type"] = "uber eats"
        elif "in-house delivery" in lower or "our own drivers" in lower:
            result["operations"]["delivery_type"] = "in-house"
        elif "no delivery" in lower:
            result["operations"]["delivery_type"] = "none"

        city_state_zip = re.search(r"\b([A-Z][A-Za-z.\s'-]+),\s*([A-Z]{2})\s+([0-9]{5})\b", text)
        if city_state_zip:
            result["location"]["city"] = city_state_zip.group(1).strip()
            result["location"]["state"] = city_state_zip.group(2).strip()
            result["location"]["zip"] = city_state_zip.group(3).strip()
        else:
            zip_match = re.search(r"\b([0-9]{5})\b", text)
            if zip_match:
                result["location"]["zip"] = zip_match.group(1)
            state_match = re.search(r"\bCA\b|\bCalifornia\b", text)
            if state_match:
                result["location"]["state"] = "CA"

        address_match = re.search(r"([0-9]{1,6}\s+[A-Za-z0-9.\s]+(?:street|st|avenue|ave|road|rd|boulevard|blvd))", lower)
        if address_match:
            result["location"]["address"] = address_match.group(1).title()

        year_match = re.search(r"(built in|year built|built)\s+(19[0-9]{2}|20[0-2][0-9])", lower)
        if year_match:
            result["location"]["year_built"] = year_match.group(2)

        sprinklers = _detect_with_keywords(lower, "sprinkler")
        if sprinklers:
            result["location"]["sprinklers"] = sprinklers

        hood = _detect_with_keywords(lower, "hood")
        if hood:
            result["location"]["hood_suppression"] = hood
        elif "not applicable" in lower and "hood" in lower:
            result["location"]["hood_suppression"] = "not applicable"

        alarms = _detect_with_keywords(lower, "alarm")
        cameras = _detect_with_keywords(lower, "camera")
        if alarms == "yes" or cameras == "yes":
            result["location"]["alarms"] = "yes"
        elif alarms == "no" and cameras == "no":
            result["location"]["alarms"] = "no"
        elif alarms == "not sure" or cameras == "not sure":
            result["location"]["alarms"] = "not sure"

        if "single tenant" in lower:
            result["location"]["occupancy"] = "single tenant"
        elif "multi-tenant" in lower or "shopping center" in lower or "strip mall" in lower:
            result["location"]["occupancy"] = "multi-tenant"

        employee_match = re.search(r"([0-9]{1,3})\s+(employees|staff)", lower)
        if employee_match:
            result["employees"]["employee_count"] = int(employee_match.group(1))

        full_time_match = re.search(r"([0-9]{1,3})\s+full[- ]time", lower)
        if full_time_match:
            result["employees"]["full_time_count"] = int(full_time_match.group(1))

        part_time_match = re.search(r"([0-9]{1,3})\s+part[- ]time", lower)
        if part_time_match:
            result["employees"]["part_time_count"] = int(part_time_match.group(1))

        if "seasonal staff" in lower or "seasonal workers" in lower:
            result["employees"]["seasonal"] = "yes"
        elif "no seasonal staff" in lower or "not seasonal" in lower:
            result["employees"]["seasonal"] = "no"

        if "claim" in lower or "loss" in lower:
            if re.search(r"no claims|no losses|clean loss history", lower):
                result["claims_history_status"] = "no"
            elif re.search(r"not sure", lower):
                result["claims_history_status"] = "not sure"
            else:
                result["claims_history_status"] = "yes"

        claim_types = {
            "slip/fall": r"slip|fall",
            "theft": r"theft|stolen|burglary",
            "fire": r"\bfire\b|smoke damage",
            "water": r"water|flood|pipe leak|leak",
            "workers injury": r"workers comp|employee injury|burned worker|injured employee",
            "other": r"other claim|other loss",
        }
        detected_claims = []
        for claim_type, pattern in claim_types.items():
            if re.search(pattern, lower):
                detected_claims.append({"claim_type": claim_type, "description": f"Detected from transcript: {claim_type}"})
        if detected_claims:
            result["claims"] = detected_claims
            result["claims_history_status"] = "yes"

        return result


def get_voice_provider() -> BaseVoiceProvider:
    provider_name = os.getenv("VOICE_PROVIDER", "local").strip().lower()
    if provider_name == "local":
        return DefaultLocalVoiceProvider()
    return DefaultLocalVoiceProvider()
