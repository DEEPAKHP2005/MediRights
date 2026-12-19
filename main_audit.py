"""Command-line entry point for the hospital bill forensic audit."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from bill_extractor import BillData, extract_bill
from price_caps_db import PriceCapMatcher, load_price_caps
from audit_rule_engine import AuditResult, DisputeItem, run_full_audit
from report_generator import (
    generate_complaint_letter,
    generate_dispute_sheet,
)
from discharge_parser import extract_treatments


def _read_discharge_text(discharge_path: str | Path) -> str:
    path = Path(discharge_path)
    if not path.is_file():
        raise FileNotFoundError(f"Discharge file does not exist: {path}")

    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() != ".pdf":
        raise ValueError("Discharge Summary must be a PDF or TXT file")

    try:
        import pdfplumber
    except ImportError as exc:
        raise ImportError(
            "pdfplumber is required to read the discharge PDF"
        ) from exc

    pages: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=3, y_tolerance=3)
            if text and text.strip():
                pages.append(text)
    if not pages:
        raise ValueError("The discharge PDF contains no extractable text")
    return "\n".join(pages)


def _build_audit_dict(
    bill_data: BillData,
    matcher: PriceCapMatcher,
) -> list[dict[str, Any]]:
    audit_dict: list[dict[str, Any]] = []
    for item in bill_data.items:
        match = matcher.match(item.description)
        entry: dict[str, Any] = {"match": match}
        if match is not None:
            if "ceiling_price_inr" in match:
                entry["fair_price"] = match["ceiling_price_inr"]
                entry["cap_source"] = "NPPA Order 2024"
            elif "cghs_rate_nabh_inr" in match:
                entry["fair_price"] = match["cghs_rate_nabh_inr"]
                entry["cap_source"] = "CGHS 2023"
        audit_dict.append(entry)
    return audit_dict


def main_audit(
    bill_path: str,
    discharge_path: str,
    output_dir: str = "./output",
) -> AuditResult:
    """Run the complete audit and save the two official deliverables."""
    bill_data = extract_bill(bill_path)
    raw_text = _read_discharge_text(discharge_path)
    treatments = extract_treatments(raw_text)

    matcher = load_price_caps()
    audit_dict = _build_audit_dict(bill_data, matcher)
    matcher._audit_dict = audit_dict

    audit_result = run_full_audit(
        bill_data.items,
        matcher,
        treatments,
    )

    generate_dispute_sheet(audit_result, output_dir)
    generate_complaint_letter(bill_data, audit_result, output_dir)

    summary = audit_result.summary
    print(f"Total billed: ₹{summary.total_billed:,.2f}")
    print(
        f"Overcharged: ₹{summary.total_overcharged_amount:,.2f} "
        f"({summary.overcharge_percentage:.2f}%)"
    )
    print("Files saved: dispute.csv, complaint.docx")
    return audit_result


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python main_audit.py bill.pdf discharge.pdf")
        sys.exit(1)
    main_audit(sys.argv[1], sys.argv[2])
