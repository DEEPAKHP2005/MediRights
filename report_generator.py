"""Generate formal CSV and complaint-letter dispute deliverables."""

from __future__ import annotations

import csv
import io
from html import escape
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from audit_rule_engine import AuditResult, DisputeItem
from bill_extractor import BillData


CSV_COLUMNS = (
    "Citation (Page & Line)",
    "Item Description",
    "Billed Price",
    "Govt Cap / Fair Rate",
    "Difference",
    "Qty",
    "Total Overcharge",
    "Legal Benchmark / Violation Reason",
)


def generate_dispute_csv(audit_result: AuditResult) -> str:
    """Generate a formal CSV dispute sheet."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)

    for item in audit_result.dispute_items:
        difference = _decimal(item.billed_unit_price) - _decimal(
            item.fair_reference_price
        )
        writer.writerow(
            (
                f"Page {item.page_num}, Line {item.line_num}",
                item.item_name,
                _money(item.billed_unit_price),
                _money(item.fair_reference_price),
                _money(difference),
                _quantity(item.quantity),
                _money(item.overcharge_amount),
                f"{item.benchmark_source} - {item.violation_category}",
            )
        )

    return output.getvalue()


def generate_complaint_letter(
    patient_info: Mapping[str, Any] | BillData,
    audit_result: AuditResult,
    hospital_name_or_output_dir: str | Path,
) -> str:
    """Generate a text letter or write a DOCX for the CLI workflow."""
    if isinstance(patient_info, BillData):
        output_dir = Path(hospital_name_or_output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        patient_mapping = {
            "patient_name": patient_info.patient_name or "Patient",
            "bill_no": patient_info.bill_no or "Not Provided",
            "bill_date": patient_info.bill_date,
        }
        letter_text = _generate_complaint_text(
            patient_mapping, audit_result, "Hospital"
        )
        complaint_path = output_dir / "complaint.docx"
        _write_docx(letter_text, complaint_path)
        return str(complaint_path)

    return _generate_complaint_text(
        patient_info, audit_result, str(hospital_name_or_output_dir)
    )


def _generate_complaint_text(
    patient_info: Mapping[str, Any],
    audit_result: AuditResult,
    hospital_name: str,
) -> str:
    """Generate a formal grievance letter for the supplied audit."""
    patient_name = _required_text(patient_info, "patient_name", "Patient Name")
    bill_no = _required_text(patient_info, "bill_no", "Bill No")
    patient_address = _optional_text(patient_info, "patient_address")
    patient_contact = _optional_text(patient_info, "patient_contact")
    bill_date = _format_bill_date(patient_info.get("bill_date"))
    hospital = _required_text({"hospital_name": hospital_name}, "hospital_name",
                              "Hospital Name")

    nppa_items = [
        item
        for item in audit_result.dispute_items
        if item.violation_category == "NPPA_VIOLATION"
    ]
    phantom_items = [
        item
        for item in audit_result.dispute_items
        if item.violation_category == "PHANTOM_UNRENDERED_SERVICE"
    ]
    cghs_items = [
        item
        for item in audit_result.dispute_items
        if item.violation_category == "CGHS_BENCHMARK_EXCEEDED"
    ]

    lines = [
        f"Date: {_today()}",
        "",
        "To:",
        f"The Medical Superintendent / Grievance Redressal Committee, "
        f"{hospital}",
        "",
        "CC:",
        "National Pharmaceutical Pricing Authority (NPPA)",
        "State Consumer Dispute Redressal Commission",
        "",
        f"Subject: Formal Dispute & Demand for Refund regarding Inflated "
        f"Medical Bill {bill_no} for Patient {patient_name}",
        "",
        f"Dear Sir/Madam,",
        "",
        f"I, {patient_name}, hereby submit this formal grievance concerning "
        f"hospital bill {bill_no}"
        f"{f' dated {bill_date}' if bill_date else ''}.",
        "",
        "The audit identifies the following disputed amounts:",
        "",
        _summary_table(audit_result),
        "",
        "1. Violation of DPCO 2013 / NPPA Ceiling Prices",
        "",
    ]

    if nppa_items:
        lines.append(
            "The billed unit prices for the following scheduled medicines "
            "exceed the applicable NPPA ceiling prices:"
        )
        lines.extend(
            f"- {item.item_name}: billed ₹{_money(item.billed_unit_price)}, "
            f"NPPA ceiling ₹{_money(item.fair_reference_price)}, "
            f"overcharge ₹{_money(item.overcharge_amount)} "
            f"(Page {item.page_num}, Line {item.line_num})."
            for item in nppa_items
        )
        lines.append(
            "This constitutes a violation of the Drug Prices Control Order "
            "2013 and applicable NPPA ceiling-price requirements."
        )
    else:
        lines.append(
            "No NPPA ceiling-price violation was identified by the audit."
        )

    lines.extend(
        [
            "",
            "2. Billing for services not documented in the signed "
            "Discharge Summary",
            "",
        ]
    )
    if phantom_items:
        lines.append(
            "The following services are not evidenced in the signed "
            "Discharge Summary and are disputed as unfair trade practices:"
        )
        lines.extend(
            f"- {item.item_name}: billed ₹{_money(item.billed_total)}, "
            f"overcharge ₹{_money(item.overcharge_amount)} "
            f"(Page {item.page_num}, Line {item.line_num}); "
            f"{item.math_proof}"
            for item in phantom_items
        )
        lines.append(
            "The disputed billing is submitted under Section 2(47) of the "
            "Consumer Protection Act 2019 as a potential unfair trade practice."
        )
    else:
        lines.append(
            "No service absent from the signed Discharge Summary was "
            "identified by the audit."
        )

    if cghs_items:
        lines.extend(
            [
                "",
                "3. CGHS Benchmark Excess",
                "",
                "The following procedure/lab/bed charges exceed the applicable "
                "CGHS benchmark:",
            ]
        )
        lines.extend(
            f"- {item.item_name}: billed ₹{_money(item.billed_unit_price)}, "
            f"CGHS benchmark ₹{_money(item.fair_reference_price)}, "
            f"overcharge ₹{_money(item.overcharge_amount)} "
            f"(Page {item.page_num}, Line {item.line_num})."
            for item in cghs_items
        )

    lines.extend(
        [
            "",
            "Demand",
            "",
            f"I demand a complete recalculation of the bill and a refund of "
            f"the excess amount of ₹{_money(audit_result.summary.total_overcharged_amount)} "
            "within 7 business days.",
            "",
            "If the demand is not satisfactorily resolved within that period, "
            "I reserve the right to file an online complaint at "
            "consumerhelpline.gov.in and the NPPA Pharma Sahi Daam portal.",
            "",
            "Please acknowledge receipt and provide a written explanation and "
            "recalculated bill.",
            "",
            "Yours faithfully,",
            "",
            patient_name,
        ]
    )
    if patient_address:
        lines.append(patient_address)
    if patient_contact:
        lines.append(patient_contact)

    return "\n".join(lines)


def generate_dispute_sheet(
    audit_result: AuditResult, output_dir: str | Path
) -> str:
    """Write dispute.csv to output_dir and return its path."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    csv_path = destination / "dispute.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as csv_file:
        csv_file.write(generate_dispute_csv(audit_result))
    return str(csv_path)


def _complaint_value(details: Mapping[str, Any], key: str) -> str:
    value = details.get(key)
    if value is None or not str(value).strip():
        return "Not provided"
    return str(value).strip()


def _complaint_money(value: object) -> str:
    if value is None or value == "":
        return "Not provided"
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return "Not provided"
    if not amount.is_finite():
        return "Not provided"
    return f"Rs. {amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def _complaint_citations(entry: Mapping[str, Any]) -> str:
    page = entry.get("page_num")
    line = entry.get("line_num")
    if page is not None and line is not None:
        return f"Page {page}, Line {line}"
    citations = entry.get("citations") or []
    if isinstance(citations, list):
        values = [
            f"Page {citation.get('page_num')}, Line {citation.get('line_num')}"
            for citation in citations
            if isinstance(citation, Mapping)
        ]
        if values:
            return "; ".join(values)
    return "Citation unavailable"


def generate_complaint_text(
    details: Mapping[str, Any],
    audit_result: Mapping[str, Any],
) -> str:
    """Build a deterministic complaint letter from verified audit data."""
    patient_name = _complaint_value(details, "patient_name")
    hospital_name = _complaint_value(details, "hospital_name")
    bill_no = _complaint_value(details, "bill_no")
    bill_date = _complaint_value(details, "bill_date")

    lines = [
        f"Date: {date.today().isoformat()}",
        "",
        "To:",
        "The Billing Department",
        hospital_name,
        "",
        f"Subject: Request for investigation and corrected bill - "
        f"Bill {bill_no} for {patient_name}",
        "",
        f"Dear Billing Department,",
        "",
        f"I am writing regarding hospital bill {bill_no} dated {bill_date} "
        f"for patient {patient_name}. Please investigate the following "
        "billing concerns and issue a corrected bill.",
        "",
        "Bill summary",
        f"- Printed hospital bill total: "
        f"{_complaint_money(audit_result.get('hospital_bill_total'))}",
        f"- Calculated item total: "
        f"{_complaint_money(audit_result.get('calculated_total'))}",
        f"- Unexplained billing difference: "
        f"{_complaint_money(audit_result.get('unexplained_difference'))}",
        "",
        "Suspected duplicate charges (pending verification)",
    ]

    duplicates = audit_result.get("duplicate_charges") or []
    if duplicates:
        for duplicate in duplicates:
            if not isinstance(duplicate, Mapping):
                continue
            lines.append(
                f"- {duplicate.get('item_name', 'Charge')}: "
                f"potential duplicate amount "
                f"{_complaint_money(duplicate.get('amount'))}; "
                f"{_complaint_citations(duplicate)}"
            )
    else:
        lines.append("- No suspected duplicate charges were detected.")

    lines.extend(["", "NPPA medicine price discrepancies"])
    medicine_rows = audit_result.get("medicine_price_verification") or []
    confirmed_medicine = []
    suspected_medicine = []
    for row in medicine_rows:
        if not isinstance(row, Mapping):
            continue
        if row.get("difference_confirmed") is True:
            confirmed_medicine.append(row)
        else:
            suspected_medicine.append(row)
    if confirmed_medicine:
        lines.append("Confirmed NPPA discrepancies:")
        for row in confirmed_medicine:
            lines.append(
                f"- {row.get('medicine', 'Medicine')}: hospital "
                f"{_complaint_money(row.get('hospital_rate'))}, NPPA "
                f"{_complaint_money(row.get('nppa_rate'))}, confirmed "
                f"overcharge {_complaint_money(row.get('confirmed_overcharge'))}; "
                f"{_complaint_citations(row)}"
            )
    else:
        lines.append("- No confirmed NPPA medicine overcharge was identified.")
    if suspected_medicine:
        lines.append("Suspected / pending verification:")
        for row in suspected_medicine:
            lines.append(
                f"- {row.get('medicine', 'Medicine')}: hospital "
                f"{_complaint_money(row.get('hospital_rate'))}, NPPA "
                f"{_complaint_money(row.get('nppa_rate'))}; "
                f"{row.get('status', 'Needs verification')}; "
                f"{_complaint_citations(row)}"
            )

    lines.extend(["", "CGHS benchmark comparisons"])
    cghs_rows = audit_result.get("cghs_price_comparison") or []
    if cghs_rows:
        for row in cghs_rows:
            if not isinstance(row, Mapping):
                continue
            lines.append(
                f"- {row.get('test_name', 'Test')}: hospital "
                f"{_complaint_money(row.get('hospital_price'))}, CGHS "
                f"{row.get('cghs_reference_rate', 'Price unavailable')}; "
                f"{row.get('status', 'Needs verification')}; "
                f"{_complaint_citations(row)}"
            )
    else:
        lines.append("- No CGHS benchmark comparison was available.")

    confirmed_refund = Decimal("0")
    for row in confirmed_medicine:
        try:
            confirmed_refund += Decimal(str(row.get("confirmed_overcharge", "0")))
        except (InvalidOperation, ValueError, TypeError):
            continue

    lines.extend([
        "",
        "Request",
        "",
        "Please investigate the suspected items, review the unexplained "
        "billing difference, issue a corrected bill, and refund only any "
        "verified excess charges.",
        "",
        f"Verified excess refund requested: "
        f"{_complaint_money(confirmed_refund)}",
        "",
        "Please provide a written explanation and the corrected bill. "
        "This letter is a request for investigation and does not submit a "
        "complaint automatically.",
        "",
        "Yours faithfully,",
        patient_name,
    ])
    return "\n".join(lines)


def generate_complaint_pdf(
    details: Mapping[str, Any],
    audit_result: Mapping[str, Any],
) -> bytes:
    """Generate a professional complaint PDF from deterministic audit data."""
    try:
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        raise ImportError(
            "reportlab is required to generate the complaint PDF"
        ) from exc

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="MediRights Complaint Letter",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "ComplaintBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        alignment=TA_LEFT,
        spaceAfter=8,
    )
    heading = ParagraphStyle(
        "ComplaintHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        textColor="#0d6337",
        fontSize=14,
        leading=18,
        spaceBefore=10,
        spaceAfter=8,
    )
    story = []
    for line in generate_complaint_text(details, audit_result).splitlines():
        if not line:
            story.append(Spacer(1, 5))
        elif line in {"Bill summary", "Suspected duplicate charges (pending verification)",
                      "NPPA medicine price discrepancies", "CGHS benchmark comparisons",
                      "Request"}:
            story.append(Paragraph(line, heading))
        else:
            story.append(Paragraph(line.replace("&", "&amp;"), body))
    document.build(story)
    return output.getvalue()


def _audit_report_money(value: object) -> str:
    if value is None or value == "":
        return "Not provided"
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return "Not provided"
    if not amount.is_finite():
        return "Not provided"
    return f"Rs. {amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def _audit_report_citation(entry: Mapping[str, Any]) -> str:
    page = entry.get("page_num")
    line = entry.get("line_num")
    if page is not None and line is not None:
        return f"Page {page}, Line {line}"
    citations = entry.get("citations") or []
    if isinstance(citations, list):
        values = [
            f"Page {citation.get('page_num')}, Line {citation.get('line_num')}"
            for citation in citations
            if isinstance(citation, Mapping)
        ]
        if values:
            return "; ".join(values)
    return "Citation unavailable"


def _audit_report_source(entry: Mapping[str, Any]) -> str:
    sources = []
    reference = entry.get("source_reference")
    url = entry.get("source_url")
    if reference:
        sources.append(str(reference))
    if url:
        sources.append(str(url))
    government_sources = entry.get("government_sources") or []
    if isinstance(government_sources, list):
        for source in government_sources:
            if not isinstance(source, Mapping):
                continue
            name = source.get("name")
            source_url = source.get("url")
            if name:
                sources.append(str(name))
            if source_url:
                sources.append(str(source_url))
    return "\n".join(sources) if sources else "No government source returned"


def generate_saved_complaint_pdf(
    complaint_letter: str,
    hospital_name: str,
    bill_number: str,
) -> bytes:
    """Generate a PDF from a saved complaint letter."""
    try:
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        raise ImportError(
            "reportlab is required to generate the saved complaint PDF"
        ) from exc

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"MediRights Complaint - Bill {bill_number}",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "SavedComplaintBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        alignment=TA_LEFT,
        spaceAfter=8,
    )
    story = [
        Paragraph("MediRights Complaint Letter", styles["Title"]),
        Paragraph(
            f"Hospital: {escape(hospital_name)}<br/>"
            f"Bill number: {escape(bill_number)}",
            body,
        ),
        Spacer(1, 10),
    ]
    for line in complaint_letter.splitlines():
        if line:
            story.append(Paragraph(escape(line), body))
        else:
            story.append(Spacer(1, 5))
    document.build(story)
    return output.getvalue()


def generate_audit_report_pdf(
    details: Mapping[str, Any],
    audit_result: Mapping[str, Any],
) -> bytes:
    """Generate a professional A4 audit report from existing audit JSON."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            LongTable,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except ImportError as exc:
        raise ImportError(
            "reportlab is required to generate the audit report PDF"
        ) from exc

    output = io.BytesIO()
    page_size = landscape(A4)
    document = SimpleDocTemplate(
        output,
        pagesize=page_size,
        rightMargin=0.45 * inch,
        leftMargin=0.45 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="MediRights Hospital Bill Audit Report",
        author="MediRights",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "AuditBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        alignment=TA_LEFT,
    )
    heading = ParagraphStyle(
        "AuditHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0d6337"),
        fontSize=13,
        leading=16,
        spaceBefore=10,
        spaceAfter=8,
    )
    title_style = ParagraphStyle(
        "AuditTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0d6337"),
        fontSize=20,
        leading=24,
        alignment=TA_LEFT,
    )

    def paragraph(value: object) -> Paragraph:
        return Paragraph(escape(str(value)), body)

    def draw_page(canvas, doc) -> None:
        canvas.saveState()
        width, height = doc.pagesize
        canvas.setFillColor(colors.HexColor("#0d6337"))
        canvas.rect(0, height - 34, width, 34, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(32, height - 22, "MediRights - Hospital Bill Audit")
        canvas.setFillColor(colors.HexColor("#64766f"))
        canvas.setFont("Helvetica", 8)
        canvas.drawString(32, 18, "Prepared from deterministic extracted audit data")
        canvas.drawRightString(width - 32, 18, f"Page {doc.page}")
        canvas.restoreState()

    patient_name = _complaint_value(details, "patient_name")
    hospital_name = _complaint_value(details, "hospital_name")
    bill_no = _complaint_value(details, "bill_no")
    bill_date = _complaint_value(details, "bill_date")

    story = [
        Spacer(1, 0.12 * inch),
        Paragraph("Hospital Bill Audit Report", title_style),
        Paragraph(
            "Professional review of extracted bill calculations and "
            "government reference comparisons.",
            body,
        ),
        Spacer(1, 0.12 * inch),
    ]

    detail_table = Table(
        [
            ["Patient", patient_name, "Hospital", hospital_name],
            ["Bill number", bill_no, "Bill date", bill_date],
        ],
        colWidths=[1.05 * inch, 3.1 * inch, 1.05 * inch, 3.1 * inch],
    )
    detail_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eaf8f1")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eaf8f1")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dce8e2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([detail_table, Spacer(1, 0.18 * inch)])

    story.append(Paragraph("Audit Summary", heading))
    confirmed_medicine_total = audit_result.get(
        "medicine_price_confirmed_overcharge_total"
    )
    duplicate_amount = audit_result.get("duplicate_amount")
    medicine_rows = audit_result.get("medicine_price_verification") or []
    cghs_rows = audit_result.get("cghs_price_comparison") or []
    confirmed_medicine_rows = [
        row for row in medicine_rows
        if isinstance(row, Mapping) and row.get("difference_confirmed") is True
    ]
    suspected_medicine_rows = [
        row for row in medicine_rows
        if isinstance(row, Mapping) and row.get("difference_confirmed") is not True
    ]
    summary_rows = [
        ["Hospital Bill Total", _audit_report_money(audit_result.get("hospital_bill_total"))],
        ["Calculated Item Total", _audit_report_money(audit_result.get("calculated_total"))],
        ["Unexplained Difference", _audit_report_money(audit_result.get("unexplained_difference"))],
        ["Confirmed NPPA Overcharge", _audit_report_money(confirmed_medicine_total)],
        ["Potential Duplicate Amount", _audit_report_money(duplicate_amount)],
        ["Confirmed Medicine Rows", str(len(confirmed_medicine_rows))],
        ["Suspected Medicine Rows", str(len(suspected_medicine_rows))],
        ["CGHS Comparison Rows", str(len(cghs_rows))],
    ]
    summary_table = Table(
        summary_rows,
        colWidths=[3.2 * inch, 2.3 * inch],
    )
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eaf8f1")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dce8e2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([summary_table, Spacer(1, 0.12 * inch)])
    story.append(Paragraph(
        "Confirmed and suspected amounts are shown separately. "
        "The potential duplicate amount is one repeated charge, not the "
        "sum of both identical entries.",
        body,
    ))

    story.append(Paragraph("Duplicate Charges", heading))
    duplicate_rows = audit_result.get("duplicate_charges") or []
    duplicate_table_rows = [
        ["Item", "Repeated count", "Potential amount", "Citations"]
    ]
    for duplicate in duplicate_rows:
        if not isinstance(duplicate, Mapping):
            continue
        duplicate_table_rows.append([
            duplicate.get("item_name", "Charge"),
            duplicate.get("repeated_count", ""),
            _audit_report_money(duplicate.get("amount")),
            _audit_report_citation(duplicate),
        ])
    if len(duplicate_table_rows) == 1:
        duplicate_table_rows.append(["No duplicate charges detected", "-", "-", "-"])
    duplicate_table = LongTable(
        duplicate_table_rows,
        colWidths=[3.2 * inch, 1.2 * inch, 1.5 * inch, 2.4 * inch],
        repeatRows=1,
    )
    duplicate_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6337")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#dce8e2")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#fff7ed")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([duplicate_table, Spacer(1, 0.12 * inch)])

    story.append(Paragraph("NPPA Medicine Comparisons", heading))
    medicine_table_rows = [
        ["Medicine", "Hospital rate", "NPPA rate", "Difference",
         "Status", "Citation", "Government source"]
    ]
    for row in medicine_rows:
        if not isinstance(row, Mapping):
            continue
        medicine_table_rows.append([
            row.get("medicine", "Medicine"),
            _audit_report_money(row.get("hospital_rate")),
            _audit_report_money(row.get("nppa_rate")),
            _audit_report_money(row.get("price_difference")),
            row.get("status", "Needs verification"),
            _audit_report_citation(row),
            _audit_report_source(row),
        ])
    if len(medicine_table_rows) == 1:
        medicine_table_rows.append([
            "No medicine comparison available", "-", "-", "-", "-", "-", "-"
        ])
    medicine_table = LongTable(
        medicine_table_rows,
        colWidths=[
            1.45 * inch, 0.92 * inch, 0.92 * inch, 0.92 * inch,
            1.15 * inch, 1.12 * inch, 2.15 * inch,
        ],
        repeatRows=1,
    )
    medicine_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6337")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#dce8e2")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f7fbf9")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([medicine_table, Spacer(1, 0.12 * inch)])

    story.append(Paragraph("CGHS Treatment Comparisons", heading))
    cghs_table_rows = [
        ["Treatment", "Hospital price", "CGHS reference",
         "Status", "Citation", "Government sources"]
    ]
    for row in cghs_rows:
        if not isinstance(row, Mapping):
            continue
        cghs_table_rows.append([
            row.get("test_name", "Treatment"),
            _audit_report_money(row.get("hospital_price")),
            row.get("cghs_reference_rate", "Price unavailable"),
            row.get("status", "Needs verification"),
            _audit_report_citation(row),
            _audit_report_source(row),
        ])
    if len(cghs_table_rows) == 1:
        cghs_table_rows.append([
            "No CGHS comparison available", "-", "-", "-", "-", "-"
        ])
    cghs_table = LongTable(
        cghs_table_rows,
        colWidths=[
            1.55 * inch, 1.05 * inch, 1.35 * inch,
            1.25 * inch, 1.1 * inch, 2.35 * inch,
        ],
        repeatRows=1,
    )
    cghs_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6337")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#dce8e2")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f7fbf9")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([cghs_table, Spacer(1, 0.12 * inch)])

    story.append(Paragraph(
        "This report presents extracted facts and deterministic comparisons. "
        "Suspected items remain pending verification and are not presented "
        "as confirmed fraud or a confirmed refund.",
        body,
    ))

    document.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
    )
    return output.getvalue()


def pdf(audit_result: AuditResult) -> bytes:
    """Generate a formal PDF dispute report and return its bytes."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except ImportError as exc:
        raise ImportError(
            "reportlab is required to generate the dispute PDF"
        ) from exc

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=0.35 * inch,
        leftMargin=0.35 * inch,
        topMargin=0.35 * inch,
        bottomMargin=0.35 * inch,
        title="Hospital Bill Dispute Report",
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Hospital Bill Dispute Report", styles["Title"]),
        Spacer(1, 0.12 * inch),
    ]

    summary = audit_result.summary
    summary_table = Table(
        [
            ["Total Billed", "Total Fair Amount", "Total Overcharge", "% Recovery"],
            [
                _money(summary.total_billed),
                _money(summary.total_fair_amount),
                _money(summary.total_overcharged_amount),
                f"{_decimal(summary.overcharge_percentage):.2f}%",
            ],
        ],
        colWidths=[2.1 * inch] * 4,
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.extend([summary_table, Spacer(1, 0.25 * inch)])

    table_rows = [
        ["Citation", "Item", "Billed", "Fair Price", "Overcharge", "Reason"]
    ]
    for item in audit_result.dispute_items:
        table_rows.append(
            [
                f"Page {item.page_num}, Line {item.line_num}",
                item.item_name,
                _money(item.billed_total),
                _money(item.fair_reference_price),
                _money(item.overcharge_amount),
                _violation_label(item.violation_category),
            ]
        )
    if len(table_rows) == 1:
        table_rows.append(["-", "No violations identified", "-", "-", "-", "-"])

    findings_table = Table(
        table_rows,
        colWidths=[
            1.35 * inch,
            2.45 * inch,
            1.15 * inch,
            1.15 * inch,
            1.15 * inch,
            2.45 * inch,
        ],
        repeatRows=1,
    )
    findings_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0369a1")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#94a3b8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white,
                                                      colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(findings_table)
    document.build(story)
    return output.getvalue()


def _write_docx(letter_text: str, destination: Path) -> None:
    try:
        from docx import Document
    except ImportError as exc:
        raise ImportError(
            "python-docx is required to generate complaint.docx"
        ) from exc

    document = Document()
    document.add_heading("Formal Hospital Bill Complaint", level=1)
    for line in letter_text.splitlines():
        if line:
            document.add_paragraph(line)
        else:
            document.add_paragraph()
    document.save(destination)


def _summary_table(audit_result: AuditResult) -> str:
    rows = [
        ("Metric", "Amount"),
        ("Total billed", _money(audit_result.summary.total_billed)),
        ("Fair/reference amount", _money(audit_result.summary.total_fair_amount)),
        ("Total overcharge", _money(audit_result.summary.total_overcharged_amount)),
        (
            "Overcharge percentage",
            f"{_decimal(audit_result.summary.overcharge_percentage):.2f}%"
        ),
    ]
    widths = [max(len(row[0]), len(row[1])) for row in zip(*rows)]
    separator = "+-" + "-+-".join("-" * width for width in widths) + "-+"
    lines = [separator]
    for index, row in enumerate(rows):
        lines.append(
            "| "
            + " | ".join(value.ljust(width) for value, width in zip(row, widths))
            + " |"
        )
        if index == 0:
            lines.append(separator)
    lines.append(separator)
    return "\n".join(lines)


def _required_text(
    patient_info: Mapping[str, Any], key: str, label: str
) -> str:
    value = patient_info.get(key)
    if value is None or not str(value).strip():
        raise ValueError(f"{label} is required")
    return str(value).strip()


def _optional_text(patient_info: Mapping[str, Any], key: str) -> str | None:
    value = patient_info.get(key)
    if value is None or not str(value).strip():
        return None
    return str(value).strip()


def _format_bill_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip() or None


def _today() -> str:
    return date.today().isoformat()


def _decimal(value: object) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid numeric report value: {value!r}") from exc
    if not result.is_finite():
        raise ValueError(f"Report value must be finite: {value!r}")
    return result


def _money(value: object) -> str:
    return f"{_decimal(value):,.2f}"


def _quantity(value: object) -> str:
    quantity = _decimal(value)
    if quantity == quantity.to_integral():
        return str(int(quantity))
    return f"{quantity:f}"


def _violation_label(category: str) -> str:
    labels = {
        "NPPA_VIOLATION": "NPPA Cap Exceeded",
        "CGHS_BENCHMARK_EXCEEDED": "CGHS Benchmark Exceeded",
        "PHANTOM_UNRENDERED_SERVICE": "Phantom Charge",
    }
    return labels.get(category, category)


__all__ = [
    "CSV_COLUMNS",
    "generate_complaint_letter",
    "generate_audit_report_pdf",
    "generate_complaint_pdf",
    "generate_complaint_text",
    "generate_saved_complaint_pdf",
    "generate_dispute_csv",
    "generate_dispute_sheet",
    "pdf",
]
