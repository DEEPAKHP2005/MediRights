"""Interactive Hospital Bill Forensic Auditor."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from typing import Any

import streamlit as st
from PIL import Image

from audit_rule_engine import AuditResult, AuditRuleEngine
from bill_extractor import BillData, BillExtractor
from discharge_reconciler import (
    ClinicalRecord,
    cross_check_bill,
    parse_discharge_summary,
)
from price_caps_db import PriceCapMatcher
import report_generator


st.set_page_config(
    page_title="Hospital Bill Forensic Auditor",
    page_icon="🏥",
    layout="wide",
)


def _inject_css() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 2rem; padding-bottom: 2rem;}
        [data-testid="stMetric"] {
            background: #ffffff;
            border: 1px solid #e8edf3;
            border-radius: 14px;
            padding: 18px;
            box-shadow: 0 4px 16px rgba(31, 41, 55, 0.06);
        }
        .audit-banner {
            background: linear-gradient(120deg, #0f172a, #12395b);
            color: white;
            border-radius: 16px;
            padding: 28px 32px;
            margin-bottom: 20px;
        }
        .audit-banner h1 {color: white; margin: 0 0 8px 0;}
        .audit-banner p {color: #dbeafe; margin: 0;}
        .citation {
            background: #eef6ff;
            color: #075985;
            border-radius: 999px;
            padding: 5px 10px;
            font-weight: 700;
            font-size: 0.82rem;
        }
        .violation {
            background: #fee2e2;
            color: #991b1b;
            border-radius: 8px;
            padding: 5px 8px;
            font-size: 0.78rem;
            font-weight: 700;
        }
        .proof-box {
            background: #f8fafc;
            border-left: 4px solid #0ea5e9;
            padding: 12px;
            border-radius: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _save_upload(uploaded_file: Any, suffix: str) -> Path:
    temp_dir = tempfile.TemporaryDirectory()
    st.session_state.setdefault("_temp_dirs", []).append(temp_dir)
    path = Path(temp_dir.name) / f"upload{suffix}"
    path.write_bytes(uploaded_file.getvalue())
    return path


def _extract_discharge_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8", errors="replace")
    if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}:
        with Image.open(path) as image:
            return BillExtractor._ocr_pil_image(image)
    if suffix != ".pdf":
        raise ValueError(
            "Discharge Summary must be a PDF, text, or image file"
        )

    try:
        import pdfplumber
    except ImportError as exc:
        raise ImportError("pdfplumber is required for discharge PDF extraction") from exc

    pages: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=3, y_tolerance=3)
            if text and text.strip():
                pages.append(text)
            else:
                image = page.to_image(resolution=300).original
                pages.append(BillExtractor._ocr_pil_image(image))
    return "\n".join(pages)


def _match_bill_items(
    billed_items: list[Any],
    matcher: PriceCapMatcher,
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
    bill_upload: Any,
    discharge_upload: Any,
) -> tuple[BillData, ClinicalRecord, AuditResult]:
    bill_suffix = Path(bill_upload.name).suffix.lower()
    discharge_suffix = Path(discharge_upload.name).suffix.lower()
    bill_path = _save_upload(bill_upload, bill_suffix)
    discharge_path = _save_upload(discharge_upload, discharge_suffix)

    with st.status("Running forensic audit...", expanded=True) as status:
        st.write("✅ 1. Extracting hospital bill tables")
        bill_data = BillExtractor().extract(bill_path)

        st.write("✅ 2. Matching NPPA / CGHS reference rates")
        with PriceCapMatcher() as matcher:
            matching_results = _match_bill_items(
                bill_data.extracted_items, matcher
            )

        st.write("✅ 3. Cross-referencing Discharge Summary")
        discharge_text = _extract_discharge_text(discharge_path)
        clinical_record = parse_discharge_summary(discharge_text)
        reconciled = cross_check_bill(
            bill_data.extracted_items, clinical_record
        )
        clinical_statuses = [item.status for item in reconciled]

        st.write("✅ 4. Applying deterministic rule calculations")
        audit_result = AuditRuleEngine().audit(
            bill_data.extracted_items,
            matching_results,
            clinical_statuses,
        )
        status.update(
            label="Forensic audit complete",
            state="complete",
            expanded=False,
        )

    return bill_data, clinical_record, audit_result


def _format_inr(value: float) -> str:
    return f"₹{value:,.2f}"


def _violation_label(category: str) -> str:
    labels = {
        "NPPA_VIOLATION": "NPPA Cap Exceeded",
        "CGHS_BENCHMARK_EXCEEDED": "CGHS Benchmark Exceeded",
        "PHANTOM_UNRENDERED_SERVICE": "Phantom Charge - Not in Discharge",
    }
    return labels.get(category, category)


def _render_findings(audit_result: AuditResult) -> None:
    st.subheader("Audit Findings")
    if not audit_result.dispute_items:
        st.success("No violations were identified by the deterministic audit.")
    else:
        rows = [
            {
                "Item": item.item_name,
                "Billed": _format_inr(item.billed_total),
                "Fair Price": _format_inr(item.fair_reference_price),
                "Overcharge": _format_inr(item.overcharge_amount),
                "Reason": _violation_label(item.violation_category),
            }
            for item in audit_result.dispute_items
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

    summary = audit_result.summary
    st.markdown("### Audit Totals")
    metric_columns = st.columns(3)
    metric_columns[0].metric("Total Billed", _format_inr(summary.total_billed))
    metric_columns[1].metric(
        "Total Overcharge",
        _format_inr(summary.total_overcharged_amount),
    )
    metric_columns[2].metric(
        "% Recovery",
        f"{summary.overcharge_percentage:.2f}%",
    )


def _render_action_center(audit_result: AuditResult) -> None:
    st.subheader("Export")
    st.download_button(
        "Download Dispute PDF",
        data=report_generator.pdf(audit_result),
        file_name="hospital_bill_dispute.pdf",
        mime="application/pdf",
        use_container_width=True,
    )


def main() -> None:
    _inject_css()
    st.markdown(
        '<div class="audit-banner"><h1>Hospital Bill Forensic Auditor</h1>'
        '<p>Deterministic NPPA/CGHS cap checks and discharge-summary '
        'cross-reference for disputed hospital bills.</p></div>',
        unsafe_allow_html=True,
    )

    st.subheader("Upload Evidence")
    bill_upload = st.file_uploader(
        "Hospital Bill (PDF or image)",
        type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
        key="bill_uploader",
    )
    discharge_upload = st.file_uploader(
        "Discharge Summary (PDF or image)",
        type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
        key="discharge_uploader",
    )

    if bill_upload is not None and discharge_upload is not None:
        bill_bytes = bill_upload.getvalue()
        discharge_bytes = discharge_upload.getvalue()
        signature = hashlib.sha256(
            bill_bytes + b"\0" + discharge_bytes
        ).hexdigest()
        if st.session_state.get("audit_signature") != signature:
            try:
                bill_data, _, audit_result = _run_audit(
                    bill_upload, discharge_upload
                )
                st.session_state["audit_result"] = audit_result
                st.session_state["bill_data"] = bill_data
                st.session_state["audit_signature"] = signature
                st.success(
                    f"Audit complete: {len(bill_data.extracted_items)} "
                    "bill lines processed."
                )
            except Exception as exc:
                st.error(f"Audit failed: {exc}")
                return

    audit_result = st.session_state.get("audit_result")
    if audit_result is not None:
        _render_findings(audit_result)
        _render_action_center(audit_result)


if __name__ == "__main__":
    main()
