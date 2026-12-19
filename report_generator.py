"""Generate formal CSV and complaint-letter dispute deliverables."""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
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
    "generate_dispute_csv",
    "generate_dispute_sheet",
    "pdf",
]
