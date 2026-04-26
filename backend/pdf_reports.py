from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .utils import document_type_label


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Heading1"],
            fontSize=20,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=12,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionTitle",
            parent=styles["Heading2"],
            fontSize=13,
            textColor=colors.HexColor("#1D4ED8"),
            spaceBefore=10,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallMuted",
            parent=styles["BodyText"],
            fontSize=9,
            textColor=colors.HexColor("#475569"),
        )
    )
    return styles


def _kv_table(rows: list[list[str]]) -> Table:
    table = Table(rows, colWidths=[2.2 * inch, 4.8 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DBEAFE")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _safe(value) -> str:
    if value is None or value == "":
        return "Not provided"
    return str(value)


def build_smb_readiness_report(profile: dict, scoring: dict) -> bytes:
    styles = _styles()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = []

    business = profile.get("business", {})
    operations = profile.get("operations", {})
    location = profile.get("location", {})
    employees = profile.get("employees", {})
    completeness = profile.get("completeness", {})
    lease = profile.get("lease_requirement", {})

    story.append(Paragraph("Am I Insurable? SMB Readiness Report", styles["ReportTitle"]))
    story.append(Paragraph("Local-first readiness snapshot for a small business insurance submission.", styles["SmallMuted"]))
    story.append(Spacer(1, 0.16 * inch))

    story.append(Paragraph("Business Snapshot", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Business name", _safe(business.get("name"))],
                ["Business type", _safe(business.get("business_type"))],
                ["City / State / ZIP", f"{_safe(location.get('city'))} / {_safe(location.get('state'))} / {_safe(location.get('zip'))}"],
                ["Completeness", f"{completeness.get('percent', 0)}%"],
                ["Claims history", _safe(business.get("claims_history_status"))],
            ]
        )
    )

    story.append(Paragraph("Score Overview", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Coverage", "Score / Status"],
                ["Overall", f"{scoring['overall_score']} / {scoring['statuses']['overall']}"],
                ["General Liability", f"{scoring['subscores']['gl_score']} / {scoring['statuses']['general_liability']}"],
                ["Property", f"{scoring['subscores']['property_score']} / {scoring['statuses']['property']}"],
                ["Workers Comp", f"{scoring['subscores']['wc_score']} / {scoring['statuses']['workers_comp']}"],
                ["Lease Compliance", f"{scoring['subscores']['lease_score']} / {scoring['statuses']['lease']}"],
            ]
        )
    )

    story.append(Paragraph("Operations Summary", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Cooking type", _safe(operations.get("cooking_type"))],
                ["Alcohol", _safe(operations.get("alcohol"))],
                [
                    "Alcohol hours",
                    f"{_safe(operations.get('alcohol_hours_start'))} to {_safe(operations.get('alcohol_hours_end'))}",
                ],
                ["Delivery", _safe(operations.get("delivery_type"))],
                ["Year built", _safe(location.get("year_built"))],
                ["Sprinklers", _safe(location.get("sprinklers"))],
                ["Hood / suppression", _safe(location.get("hood_suppression"))],
                ["Alarms / cameras", _safe(location.get("alarms"))],
                ["Occupancy", _safe(location.get("occupancy"))],
                [
                    "Employees",
                    f"{_safe(employees.get('employee_count'))} total, {_safe(employees.get('full_time_count'))} FT, {_safe(employees.get('part_time_count'))} PT",
                ],
            ]
        )
    )

    story.append(Paragraph("Top Blockers", styles["SectionTitle"]))
    blockers = scoring.get("blockers", [])[:5]
    if blockers:
        for blocker in blockers:
            story.append(
                Paragraph(
                    f"<b>{blocker['title']}</b>: {blocker['reason']} Fix: {blocker['how_to_fix']}",
                    styles["BodyText"],
                )
            )
            story.append(Spacer(1, 0.08 * inch))
    else:
        story.append(Paragraph("No major blockers detected.", styles["BodyText"]))

    story.append(Paragraph("What To Do Next", styles["SectionTitle"]))
    for item in scoring.get("fix_plan", []):
        story.append(
            Paragraph(
                f"- {item['action']} (Effort: {item['effort']}, Impact: {item['expected_impact']})",
                styles["BodyText"],
            )
        )

    story.append(Paragraph("Lease Detection Snapshot", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Each occurrence limit", _safe(lease.get("gl_limit_each_occ"))],
                ["Aggregate limit", _safe(lease.get("gl_aggregate"))],
                ["Additional insured", _safe(lease.get("additional_insured"))],
                ["Waiver of subrogation", _safe(lease.get("waiver_subro"))],
                ["Primary/noncontributory", _safe(lease.get("primary_noncontrib"))],
                ["Cancellation notice", _safe(lease.get("cancellation_notice_days"))],
            ]
        )
    )

    doc.build(story)
    return buffer.getvalue()


def build_broker_submission_packet(profile: dict, scoring: dict, acord_export: dict) -> bytes:
    styles = _styles()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = []

    business = profile.get("business", {})
    operations = profile.get("operations", {})
    location = profile.get("location", {})
    employees = profile.get("employees", {})
    claims = profile.get("claims", [])
    lease = profile.get("lease_requirement", {})
    documents = profile.get("documents", [])
    completeness = profile.get("completeness", {})

    story.append(Paragraph("Am I Insurable? Broker Submission Packet", styles["ReportTitle"]))
    story.append(Paragraph("Structured intake packet for local SMB insurance review.", styles["SmallMuted"]))
    story.append(Spacer(1, 0.16 * inch))

    story.append(Paragraph("Submission Summary", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Business name", _safe(business.get("name"))],
                ["Business type", _safe(business.get("business_type"))],
                ["Overall readiness", f"{scoring['overall_score']} / {scoring['statuses']['overall']}"],
                ["Completeness", f"{completeness.get('percent', 0)}%"],
                ["Latest update", _safe(business.get("updated_at"))],
            ]
        )
    )

    story.append(Paragraph("Core Risk Details", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Address", _safe(location.get("address"))],
                ["City / State / ZIP", f"{_safe(location.get('city'))} / {_safe(location.get('state'))} / {_safe(location.get('zip'))}"],
                ["Cooking type", _safe(operations.get("cooking_type"))],
                ["Alcohol", _safe(operations.get("alcohol"))],
                ["Alcohol hours", f"{_safe(operations.get('alcohol_hours_start'))} to {_safe(operations.get('alcohol_hours_end'))}"],
                ["Delivery", _safe(operations.get("delivery_type"))],
                ["Sprinklers", _safe(location.get("sprinklers"))],
                ["Hood / suppression", _safe(location.get("hood_suppression"))],
                ["Alarms / cameras", _safe(location.get("alarms"))],
                ["Occupancy", _safe(location.get("occupancy"))],
                [
                    "Employees",
                    f"{_safe(employees.get('employee_count'))} total, {_safe(employees.get('full_time_count'))} FT, {_safe(employees.get('part_time_count'))} PT",
                ],
                ["Seasonal", _safe(employees.get("seasonal"))],
            ]
        )
    )

    story.append(Paragraph("Claim History", styles["SectionTitle"]))
    if claims:
        for claim in claims:
            story.append(
                Paragraph(
                    f"- {claim.get('claim_type', 'other')}: {_safe(claim.get('description'))} "
                    f"(Approximate date: {_safe(claim.get('approx_date'))}, Estimated cost: {_safe(claim.get('estimated_cost'))})",
                    styles["BodyText"],
                )
            )
    else:
        story.append(Paragraph("No claim entries on file.", styles["BodyText"]))

    story.append(Paragraph("Lease Requirement Detection", styles["SectionTitle"]))
    story.append(
        _kv_table(
            [
                ["Field", "Value"],
                ["Each occurrence limit", _safe(lease.get("gl_limit_each_occ"))],
                ["Aggregate limit", _safe(lease.get("gl_aggregate"))],
                ["Additional insured", _safe(lease.get("additional_insured"))],
                ["Waiver of subrogation", _safe(lease.get("waiver_subro"))],
                ["Primary/noncontributory", _safe(lease.get("primary_noncontrib"))],
                ["Cancellation notice", _safe(lease.get("cancellation_notice_days"))],
            ]
        )
    )

    story.append(Paragraph("Uploaded Documents", styles["SectionTitle"]))
    if documents:
        for document in documents:
            story.append(
                Paragraph(
                    f"- {document_type_label(document.get('doc_type'))}: {document.get('filename')} ({document.get('file_path')})",
                    styles["BodyText"],
                )
            )
    else:
        story.append(Paragraph("No documents uploaded yet.", styles["BodyText"]))

    story.append(Paragraph("ACORD-Compatible Field Set Included", styles["SectionTitle"]))
    story.append(
        Paragraph(
            ", ".join(acord_export.keys()),
            styles["BodyText"],
        )
    )

    doc.build(story)
    return buffer.getvalue()
