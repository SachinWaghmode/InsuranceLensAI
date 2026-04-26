from __future__ import annotations

from datetime import datetime


SEVERITY_WEIGHT = {"high": 3, "medium": 2, "low": 1}


def _clamp_score(value: int) -> int:
    return max(0, min(100, int(round(value))))


def score_to_status(score: int) -> str:
    if score >= 85:
        return "Green"
    if score >= 70:
        return "Yellow"
    return "Red"


def _parse_hour_label(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip().upper()
    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
        try:
            parsed = datetime.strptime(value, fmt)
            hour = parsed.hour + (parsed.minute / 60)
            if "AM" in value and hour < 5:
                hour += 24
            return hour
        except ValueError:
            continue
    return None


def compute_scores(business_profile: dict) -> dict:
    business = business_profile.get("business", {})
    operations = business_profile.get("operations", {})
    location = business_profile.get("location", {})
    employees = business_profile.get("employees", {})
    claims = business_profile.get("claims", [])
    lease_requirement = business_profile.get("lease_requirement", {})
    documents = business_profile.get("documents", [])
    completeness = business_profile.get("completeness", {}).get("percent", 0)

    scores = {
        "gl_score": 100,
        "property_score": 100,
        "wc_score": 100,
        "lease_score": 100,
    }
    rule_hits = {
        "general_liability": [],
        "property": [],
        "workers_comp": [],
        "lease": [],
    }
    blockers = []
    fix_plan_map = {}

    def add_fix(action: str, effort: str, expected_impact: str, category: str) -> None:
        existing = fix_plan_map.get(action)
        if existing is None:
            fix_plan_map[action] = {
                "action": action,
                "effort": effort,
                "expected_impact": expected_impact,
                "category": category,
            }
            return
        if expected_impact == "High":
            existing["expected_impact"] = "High"
        elif expected_impact == "Medium" and existing["expected_impact"] == "Low":
            existing["expected_impact"] = "Medium"

    def hit(
        coverage_key: str,
        points: int,
        title: str,
        reason: str,
        severity: str,
        how_to_fix: str,
        action: str,
        effort: str,
        expected_impact: str,
        category: str,
    ) -> None:
        score_key_map = {
            "general_liability": "gl_score",
            "property": "property_score",
            "workers_comp": "wc_score",
            "lease": "lease_score",
        }
        score_key = score_key_map[coverage_key]
        scores[score_key] = _clamp_score(scores[score_key] - points)
        rule_hits[coverage_key].append(
            {
                "title": title,
                "impact": f"-{points}",
                "reason": reason,
            }
        )
        blockers.append(
            {
                "title": title,
                "reason": reason,
                "severity": severity,
                "how_to_fix": how_to_fix,
                "coverage": coverage_key,
                "impact": points,
            }
        )
        add_fix(action, effort, expected_impact, category)

    business_type = (business.get("business_type") or "").lower()
    cooking_type = (operations.get("cooking_type") or "").lower()
    hood_value = (location.get("hood_suppression") or "").lower()
    sprinkler_value = (location.get("sprinklers") or "").lower()
    alarms_value = (location.get("alarms") or "").lower()
    delivery_type = (operations.get("delivery_type") or "").lower()
    alcohol_value = (operations.get("alcohol") or "").lower()
    claims_history_status = (business.get("claims_history_status") or "").lower()

    if cooking_type in {"fryer", "open flame"}:
        hit(
            "property",
            24,
            "Higher fire exposure from cooking",
            "Fryers and open-flame cooking raise fire severity and carrier scrutiny.",
            "high",
            "Upload hood and suppression photos, confirm service records, and document kitchen controls.",
            "Confirm hood and suppression controls for cooking equipment.",
            "Medium",
            "High",
            "property",
        )
    elif cooking_type == "light":
        hit(
            "property",
            8,
            "Light cooking still adds heat exposure",
            "Even light cooking can trigger extra property underwriting questions.",
            "low",
            "Note the exact equipment used and whether any suppression is installed.",
            "Describe your cooking setup and any protective controls.",
            "Low",
            "Medium",
            "property",
        )

    if business_type == "restaurants_cafes" and cooking_type not in {"none", ""}:
        if hood_value == "no":
            hit(
                "property",
                26,
                "Missing hood or suppression",
                "Cooking operations without hood/suppression protection are a major property concern.",
                "high",
                "Install or document hood and suppression coverage, then upload evidence.",
                "Add hood/suppression details and upload supporting photos.",
                "High",
                "High",
                "property",
            )
        elif hood_value == "not sure":
            hit(
                "property",
                16,
                "Hood or suppression details are unclear",
                "Unclear kitchen fire controls make the property exposure harder to submit.",
                "medium",
                "Confirm whether a hood and suppression system exists and upload a hood tag photo.",
                "Confirm hood/suppression status.",
                "Low",
                "High",
                "property",
            )

    if sprinkler_value == "not sure":
        hit(
            "property",
            8,
            "Sprinkler information is unknown",
            "Unknown sprinkler status adds avoidable property uncertainty.",
            "low",
            "Confirm whether the building has sprinklers and update the profile.",
            "Confirm sprinkler status.",
            "Low",
            "Medium",
            "property",
        )
    elif sprinkler_value == "no":
        hit(
            "property",
            12,
            "No sprinklers listed",
            "Unsprinklered buildings can narrow carrier appetite for property coverage.",
            "medium",
            "Document other fire controls and be ready for higher property scrutiny.",
            "Document building fire protections.",
            "Medium",
            "Medium",
            "property",
        )

    if alarms_value == "no":
        hit(
            "property",
            8,
            "No alarm or camera controls noted",
            "Missing alarms or cameras can increase theft and fire concern.",
            "medium",
            "Add alarm or camera details and upload panel photos if available.",
            "Confirm alarm or camera protection.",
            "Low",
            "Medium",
            "property",
        )
    elif alarms_value == "not sure":
        hit(
            "property",
            4,
            "Alarm/camera details are unclear",
            "Property underwriting is smoother when basic security controls are confirmed.",
            "low",
            "Confirm whether alarms or cameras are installed.",
            "Confirm alarm/camera status.",
            "Low",
            "Low",
            "property",
        )

    year_built = location.get("year_built")
    if isinstance(year_built, str) and year_built.isdigit() and int(year_built) < 1970:
        hit(
            "property",
            8,
            "Older building",
            "Older construction can raise electrical and building-system questions.",
            "low",
            "Be ready with any recent updates to wiring, plumbing, or fire protection.",
            "Add notes on recent building upgrades.",
            "Low",
            "Low",
            "property",
        )

    alcohol_end = _parse_hour_label(operations.get("alcohol_hours_end"))
    if alcohol_value == "yes" and alcohol_end is not None and alcohol_end >= 23:
        hit(
            "general_liability",
            18,
            "Alcohol service runs late",
            "Serving alcohol at or after 11:00 PM increases general liability exposure.",
            "high",
            "Document door controls, incident prevention steps, and serving cutoff practices.",
            "Explain late-hour alcohol controls.",
            "Medium",
            "High",
            "general_liability",
        )
    elif alcohol_value == "yes":
        hit(
            "general_liability",
            8,
            "Alcohol service adds liability exposure",
            "Alcohol sales usually increase liability review even with standard hours.",
            "medium",
            "Document staff training and serving controls in the submission packet.",
            "Add alcohol service controls.",
            "Low",
            "Medium",
            "general_liability",
        )
    elif alcohol_value == "not sure":
        hit(
            "general_liability",
            6,
            "Alcohol details are unclear",
            "Unclear alcohol exposure slows liability review.",
            "low",
            "Confirm whether alcohol is served and update hours if applicable.",
            "Confirm alcohol operations.",
            "Low",
            "Medium",
            "general_liability",
        )

    if delivery_type not in {"", "none", "not sure"}:
        hit(
            "general_liability",
            10,
            "Delivery exposure present",
            "Delivery activity can add premises and product-related liability questions.",
            "medium",
            "Clarify whether delivery is third-party or in-house and how it is managed.",
            "Document delivery setup.",
            "Low",
            "Medium",
            "general_liability",
        )

    employee_count = employees.get("employee_count")
    full_time = employees.get("full_time_count")
    part_time = employees.get("part_time_count")
    seasonal = (employees.get("seasonal") or "").lower()
    if employee_count is None:
        hit(
            "workers_comp",
            15,
            "Employee count missing",
            "Workers comp review needs a clear employee count.",
            "medium",
            "Enter employee counts so workers comp need and exposure can be reviewed accurately.",
            "Complete employee counts.",
            "Low",
            "High",
            "workers_comp",
        )
    elif employee_count > 0:
        if full_time is None or part_time is None:
            hit(
                "workers_comp",
                20,
                "Employee mix is incomplete",
                "Workers comp submission quality drops when full-time and part-time counts are missing.",
                "high",
                "Add full-time and part-time counts.",
                "Finish employee breakdown.",
                "Low",
                "High",
                "workers_comp",
            )
        elif full_time + part_time != employee_count:
            hit(
                "workers_comp",
                10,
                "Employee counts do not reconcile",
                "The total employee count does not match the full-time plus part-time count.",
                "medium",
                "Adjust the employee counts so they reconcile cleanly.",
                "Reconcile employee counts.",
                "Low",
                "Medium",
                "workers_comp",
            )
        if seasonal in {"", "not sure"}:
            hit(
                "workers_comp",
                6,
                "Seasonal staffing is unclear",
                "Seasonal labor changes workers comp exposure and payroll expectations.",
                "low",
                "Confirm whether seasonal staff are used.",
                "Confirm seasonal staffing.",
                "Low",
                "Low",
                "workers_comp",
            )

    if claims_history_status == "not sure":
        hit(
            "general_liability",
            5,
            "Claims history is unclear",
            "Unknown prior losses reduce submission confidence.",
            "low",
            "Confirm whether there were any losses in the last 3 to 5 years.",
            "Confirm claims history.",
            "Low",
            "Medium",
            "general_liability",
        )
        hit(
            "property",
            5,
            "Claims history is unclear",
            "Unknown prior losses reduce property submission confidence.",
            "low",
            "Confirm whether there were any property-related losses in the last 3 to 5 years.",
            "Confirm claims history.",
            "Low",
            "Medium",
            "property",
        )
        hit(
            "workers_comp",
            5,
            "Claims history is unclear",
            "Unknown prior losses reduce workers comp submission confidence.",
            "low",
            "Confirm whether there were any workers injury losses in the last 3 to 5 years.",
            "Confirm claims history.",
            "Low",
            "Medium",
            "workers_comp",
        )
    elif claims_history_status == "yes":
        if not claims:
            hit(
                "general_liability",
                8,
                "Claims reported without detail",
                "Claim history is marked yes, but no claim details were provided.",
                "medium",
                "Add a short claim summary and approximate timing.",
                "Add claim details.",
                "Low",
                "High",
                "general_liability",
            )
        for claim in claims:
            claim_type = (claim.get("claim_type") or "").lower()
            if claim_type == "slip/fall":
                hit(
                    "general_liability",
                    14,
                    "Slip-and-fall claim history",
                    "Prior slip-and-fall losses increase liability review.",
                    "high",
                    "Document remediation steps such as flooring, cleaning, and signage controls.",
                    "Add notes on slip-and-fall prevention.",
                    "Low",
                    "Medium",
                    "general_liability",
                )
            elif claim_type == "theft":
                hit(
                    "property",
                    10,
                    "Theft claim history",
                    "Prior theft losses can increase security scrutiny.",
                    "medium",
                    "Upload storefront, alarm, and camera details to show improved controls.",
                    "Document theft prevention controls.",
                    "Low",
                    "Medium",
                    "property",
                )
            elif claim_type == "fire":
                hit(
                    "property",
                    18,
                    "Fire claim history",
                    "Prior fire losses materially increase property review.",
                    "high",
                    "Provide updates on fire controls and any completed remediation.",
                    "Explain fire-loss remediation.",
                    "Medium",
                    "High",
                    "property",
                )
            elif claim_type == "water":
                hit(
                    "property",
                    12,
                    "Water damage claim history",
                    "Water losses can raise maintenance and building-condition questions.",
                    "medium",
                    "Add notes on plumbing or leak prevention improvements.",
                    "Explain water-loss remediation.",
                    "Low",
                    "Medium",
                    "property",
                )
            elif claim_type == "workers injury":
                hit(
                    "workers_comp",
                    18,
                    "Worker injury claim history",
                    "Prior worker injuries increase workers comp scrutiny.",
                    "high",
                    "Summarize safety training and any process changes since the loss.",
                    "Add worker safety improvements.",
                    "Medium",
                    "High",
                    "workers_comp",
                )
            elif claim_type == "other":
                hit(
                    "general_liability",
                    6,
                    "Other claim history",
                    "Prior losses outside standard categories still affect underwriting review.",
                    "low",
                    "Add a short note describing what happened and what changed afterward.",
                    "Add detail for other claims.",
                    "Low",
                    "Medium",
                    "general_liability",
                )

    lease_docs = [doc for doc in documents if doc.get("doc_type") == "lease"]
    support_docs = [doc for doc in documents if doc.get("doc_type") in {"coi", "policy"}]
    if not lease_docs:
        scores["lease_score"] = min(scores["lease_score"], 75)
        rule_hits["lease"].append(
            {
                "title": "Lease not uploaded",
                "impact": "Set to Yellow",
                "reason": "Lease review is needed to confirm landlord insurance requirements.",
            }
        )
        blockers.append(
            {
                "title": "Upload lease for compliance",
                "reason": "No lease is on file, so landlord requirements cannot be checked yet.",
                "severity": "medium",
                "how_to_fix": "Upload the lease PDF or images on the Upload Documents & Photos page.",
                "coverage": "lease",
                "impact": 0,
            }
        )
        add_fix(
            "Upload your lease so the system can detect required limits and endorsements.",
            "Low",
            "High",
            "lease",
        )
    else:
        has_any_requirement = any(
            lease_requirement.get(key)
            for key in [
                "gl_limit_each_occ",
                "gl_aggregate",
                "additional_insured",
                "waiver_subro",
                "primary_noncontrib",
                "cancellation_notice_days",
            ]
        )
        if not has_any_requirement:
            hit(
                "lease",
                15,
                "Lease requirements need manual confirmation",
                "A lease is uploaded, but no clear insurance requirements were detected.",
                "medium",
                "Review the lease and confirm the required limits or endorsements.",
                "Review lease requirements manually.",
                "Medium",
                "High",
                "lease",
            )
        if not lease_requirement.get("gl_limit_each_occ"):
            hit(
                "lease",
                8,
                "Per-occurrence liability limit not confirmed",
                "The lease does not clearly show the required each-occurrence liability limit.",
                "low",
                "Confirm the per-occurrence liability limit from the lease.",
                "Confirm lease liability limits.",
                "Low",
                "Medium",
                "lease",
            )
        if not lease_requirement.get("gl_aggregate"):
            hit(
                "lease",
                8,
                "Aggregate liability limit not confirmed",
                "The lease does not clearly show the required aggregate liability limit.",
                "low",
                "Confirm the aggregate liability limit from the lease.",
                "Confirm lease liability limits.",
                "Low",
                "Medium",
                "lease",
            )
        if lease_requirement.get("confidence_json"):
            uncertain_fields = [
                key
                for key, value in lease_requirement["confidence_json"].items()
                if value == "Needs confirmation"
            ]
            if uncertain_fields:
                hit(
                    "lease",
                    6,
                    "Some lease detections need confirmation",
                    "A few lease items were found with partial confidence and should be checked manually.",
                    "low",
                    "Review the detected lease panel and confirm the uncertain items.",
                    "Confirm uncertain lease detections.",
                    "Low",
                    "Medium",
                    "lease",
                )
        if (
            lease_requirement.get("additional_insured") == "yes"
            or lease_requirement.get("waiver_subro") == "yes"
            or lease_requirement.get("primary_noncontrib") == "yes"
        ) and not support_docs:
            hit(
                "lease",
                14,
                "Lease endorsements detected but no policy proof uploaded",
                "The lease appears to require endorsements or limits, but no COI/policy document is on file.",
                "high",
                "Upload a COI or policy document so the broker packet is more complete.",
                "Upload COI or policy proof.",
                "Low",
                "High",
                "lease",
            )
        elif support_docs:
            hit(
                "lease",
                4,
                "Supporting policy documents still need confirmation",
                "A COI/policy is uploaded, but the MVP does not auto-verify endorsements yet.",
                "low",
                "Have a broker confirm that the uploaded policy documents satisfy the lease requirements.",
                "Ask broker to confirm lease endorsements.",
                "Low",
                "Low",
                "lease",
            )

    if completeness < 70:
        add_fix(
            "Finish the missing intake fields so the submission packet is complete.",
            "Low",
            "High",
            "general",
        )
    elif completeness < 90:
        add_fix(
            "Review the remaining unanswered intake items to improve completeness.",
            "Low",
            "Medium",
            "general",
        )

    blockers.sort(key=lambda item: (SEVERITY_WEIGHT.get(item["severity"], 0), item.get("impact", 0)), reverse=True)
    fix_plan = sorted(
        fix_plan_map.values(),
        key=lambda item: {"High": 3, "Medium": 2, "Low": 1}.get(item["expected_impact"], 0),
        reverse=True,
    )

    overall_score = _clamp_score(
        (
            scores["gl_score"] * 0.30
            + scores["property_score"] * 0.30
            + scores["wc_score"] * 0.20
            + scores["lease_score"] * 0.20
        )
    )
    statuses = {
        "general_liability": score_to_status(scores["gl_score"]),
        "property": score_to_status(scores["property_score"]),
        "workers_comp": score_to_status(scores["wc_score"]),
        "lease": score_to_status(scores["lease_score"]),
        "overall": score_to_status(overall_score),
    }

    return {
        "overall_score": overall_score,
        "subscores": scores,
        "statuses": statuses,
        "blockers": blockers,
        "fix_plan": fix_plan,
        "rule_hits": rule_hits,
    }
