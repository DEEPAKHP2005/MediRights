"""Streamlit demo using a bill upload and a discharge date range."""

from __future__ import annotations

import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

from audit_rule_engine import AuditResult, AuditRuleEngine
from bill_extractor import BillData, BillExtractor
from discharge_reconciler import ClinicalRecord, cross_check_bill
from price_caps_db import PriceCapMatcher
from report_generator import pdf


st.set_page_config(
    page_title="Hospital Bill Audit V2",
    page_icon="🏥",
    layout="wide",
)


def _save_upload(uploaded_file: Any) -> Path:
    suffix = Path(uploaded_file.name).suffix.lower()
    temp_dir = tempfile.TemporaryDirectory()
    st.session_state.setdefault("_temp_dirs", []).append(temp_dir)
    path = Path(temp_dir.name) / f"bill{suffix}"
    path.write_bytes(uploaded_file.getvalue())
    return path


def _parse_date_range(value: str) -> tuple[datetime, datetime]:
    parts = [part.strip() for part in value.split("to", 1)]
    if len(parts) != 2:
        raise ValueError(
            "Enter a date range like: 10-12-2026 to 12-12-2026"
        )
    try:
        admitted = datetime.strptime(parts[0], "%d-%m-%Y")
        discharge = datetime.strptime(parts[1], "%d-%m-%Y")
    except ValueError as exc:
        raise ValueError(
            "Use DD-MM-YYYY dates, for example 10-12-2026 to 12-12-2026"
        ) from exc
    if discharge < admitted:
        raise ValueError("Discharge date cannot be before admission date")
    return admitted, discharge


def _calculate_stay_days(
    admitted: datetime, discharge: datetime
) -> tuple[int, int]:
    """Calculate total stay, ICU days, and ward days from the date range."""
    total_days = (discharge - admitted).days
    if total_days <= 0:
        return 0, 0

    # This demo assumes the first day is ICU and the remaining days are ward.
    icu_days = 1
    ward_days = max(0, total_days - icu_days)
    return icu_days, ward_days


def _match_bill_items(
    billed_items: list[Any], matcher: PriceCapMatcher
) -> list[dict[str, Any] | None]:
    matches: list[dict[str, Any] | None] = []
    for item in billed_items:
        category = item.category.strip().lower()
        if category == "medicine":
            matches.append(matcher.match_medicine(item.item_description))
        elif category in {
            "procedure",
            "investigation",
            "lab",
            "radiology",
            "room/nursing",
            "bed charge",
        }:
            matches.append(matcher.match_procedure(item.item_description))
        else:
            matches.append(None)
    return matches


def _run_audit(
    bill_upload: Any, date_range: str
) -> tuple[BillData, AuditResult, int, int]:
    admitted, discharge = _parse_date_range(date_range)
    icu_days, ward_days = _calculate_stay_days(admitted, discharge)
    bill_path = _save_upload(bill_upload)

    with st.status("Running full audit...", expanded=True) as status:
        st.write("✅ Extracting bill tables")
        bill_data = BillExtractor().extract(bill_path)

        st.write("✅ Matching NPPA / CGHS caps")
        with PriceCapMatcher() as matcher:
            matching_results = _match_bill_items(
                bill_data.extracted_items, matcher
            )

        st.write("✅ Applying discharge date-range facts")
        clinical_record = ClinicalRecord(
            admitted_date=admitted.date(),
            discharge_date=discharge.date(),
            length_of_stay_days=(discharge - admitted).days,
            icu_days_actual=icu_days,
        )
        reconciled = cross_check_bill(
            bill_data.extracted_items, clinical_record
        )
        statuses = [item.status for item in reconciled]

        st.write("✅ Calculating audit results")
        audit_result = AuditRuleEngine().audit(
            bill_data.extracted_items,
            matching_results,
            statuses,
        )
        status.update(
            label="Audit complete",
            state="complete",
            expanded=False,
        )

    return bill_data, audit_result, icu_days, ward_days


def _format_inr(value: float) -> str:
    return f"₹{value:,.2f}"


def _reason(category: str) -> str:
    reasons = {
        "NPPA_VIOLATION": "NPPA Cap Exceeded",
        "CGHS_BENCHMARK_EXCEEDED": "CGHS Benchmark Exceeded",
        "PHANTOM_UNRENDERED_SERVICE": "Phantom Charge",
    }
    return reasons.get(category, category)


def _render_results(audit_result: AuditResult) -> None:
    rows = [
        {
            "Item": item.item_name,
            "Billed": _format_inr(item.billed_total),
            "Fair Price": _format_inr(item.fair_reference_price),
            "Overcharge": _format_inr(item.overcharge_amount),
            "Reason": _reason(item.violation_category),
        }
        for item in audit_result.dispute_items
    ]
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.success("No violations found.")

    summary = audit_result.summary
    st.markdown("### Audit Summary")
    total, overcharge, recovery = st.columns(3)
    total.metric("Total Billed", _format_inr(summary.total_billed))
    overcharge.metric(
        "Total Overcharge",
        _format_inr(summary.total_overcharged_amount),
    )
    recovery.metric(
        "% Recovery",
        f"{summary.overcharge_percentage:.2f}%",
    )

    st.download_button(
        "Download Dispute PDF",
        data=pdf(audit_result),
        file_name="hospital_bill_dispute.pdf",
        mime="application/pdf",
        use_container_width=True,
    )


def main() -> None:
    st.title("Hospital Bill Audit V2")
    bill_upload = st.file_uploader(
        "Bill file (PDF or image)",
        type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
        key="bill_uploader",
    )
    date_range = st.text_input(
        "Discharge date range",
        placeholder="10-12-2026 to 12-12-2026",
        key="discharge_date_range",
    )

    if bill_upload is not None and date_range.strip():
        signature = hashlib.sha256(
            bill_upload.getvalue() + date_range.strip().encode("utf-8")
        ).hexdigest()
        if st.session_state.get("audit_signature") != signature:
            try:
                _, audit_result, icu_days, ward_days = _run_audit(
                    bill_upload, date_range
                )
                st.session_state["audit_result"] = audit_result
                st.session_state["icu_days"] = icu_days
                st.session_state["ward_days"] = ward_days
                st.session_state["audit_signature"] = signature
            except Exception as exc:
                st.error(f"Audit failed: {exc}")
                return

        icu_days = st.session_state.get("icu_days", 0)
        ward_days = st.session_state.get("ward_days", 0)
        st.info(
            f"Calculated stay: {icu_days} ICU day(s), "
            f"{ward_days} ward day(s)."
        )

    audit_result = st.session_state.get("audit_result")
    if audit_result is not None:
        _render_results(audit_result)


if __name__ == "__main__":
    main()
