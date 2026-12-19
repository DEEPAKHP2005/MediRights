"""Deterministic, Decimal-based hospital-bill audit rules."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Mapping, Sequence

from pydantic import BaseModel, Field

from bill_extractor import BilledItem
from discharge_reconciler import ClinicalRecord, ReconciledItem, cross_check_bill


_CENT = Decimal("0.01")
_ZERO = Decimal("0")
_VIOLATION_TYPES = (
    "NPPA_VIOLATION",
    "CGHS_BENCHMARK_EXCEEDED",
    "PHANTOM_UNRENDERED_SERVICE",
)


class DisputeItem(BaseModel):
    """A billed item with a deterministic audit dispute."""

    page_num: int = Field(ge=1)
    line_num: int = Field(ge=1)
    raw_citation_text: str
    item_name: str
    quantity: float = Field(ge=0)
    billed_unit_price: float = Field(ge=0)
    billed_total: float = Field(ge=0)
    fair_reference_price: float = Field(ge=0)
    benchmark_source: str
    overcharge_amount: float = Field(ge=0)
    violation_category: str
    math_proof: str


class AuditSummary(BaseModel):
    """Aggregate metrics for a deterministic bill audit."""

    total_billed: float = Field(ge=0)
    total_fair_amount: float = Field(ge=0)
    total_overcharged_amount: float = Field(ge=0)
    overcharge_percentage: float = Field(ge=0)
    violations_count_by_type: dict[str, int]


class AuditResult(BaseModel):
    """Dispute records and summary metrics for one bill audit."""

    dispute_items: list[DisputeItem] = Field(default_factory=list)
    summary: AuditSummary


class AuditRuleEngine:
    """Apply the three audit rules using exact Decimal arithmetic."""

    def audit(
        self,
        billed_items: Sequence[BilledItem],
        matching_results: Sequence[Mapping[str, object] | None],
        clinical_statuses: Sequence[str | ReconciledItem],
    ) -> AuditResult:
        """Audit aligned item, cap-match, and clinical-status sequences."""
        item_count = len(billed_items)
        if len(matching_results) != item_count:
            raise ValueError(
                "matching_results length must equal billed_items length"
            )
        if len(clinical_statuses) != item_count:
            raise ValueError(
                "clinical_statuses length must equal billed_items length"
            )

        disputes: list[DisputeItem] = []
        total_billed = _ZERO
        total_overcharged = _ZERO

        for index, item in enumerate(billed_items):
            billed_total = _decimal(item.total_price)
            total_billed += billed_total

            status = _clinical_status(clinical_statuses[index])
            dispute = self._audit_item(
                item=item,
                match=matching_results[index],
                clinical_status=status,
            )
            if dispute is not None:
                disputes.append(dispute)
                total_overcharged += _decimal(dispute.overcharge_amount)

        total_fair = total_billed - total_overcharged
        if total_fair < _ZERO:
            raise ValueError(
                "Audit arithmetic produced a negative fair amount; "
                "check billed totals and overcharges"
            )

        percentage = (
            (total_overcharged / total_billed * Decimal("100"))
            if total_billed != _ZERO
            else _ZERO
        )
        counts = Counter(
            dispute.violation_category for dispute in disputes
        )
        count_by_type = {
            violation_type: counts.get(violation_type, 0)
            for violation_type in _VIOLATION_TYPES
        }

        return AuditResult(
            dispute_items=disputes,
            summary=AuditSummary(
                total_billed=_float(total_billed),
                total_fair_amount=_float(total_fair),
                total_overcharged_amount=_float(total_overcharged),
                overcharge_percentage=_float(_round(percentage)),
                violations_count_by_type=count_by_type,
            ),
        )

    def _audit_item(
        self,
        item: BilledItem,
        match: Mapping[str, object] | None,
        clinical_status: str,
    ) -> DisputeItem | None:
        if clinical_status in {"NOT_IN_DISCHARGE", "DAYS_MISMATCH"}:
            return self._ghost_dispute(item, clinical_status)

        if clinical_status != "VERIFIED":
            raise ValueError(
                "clinical_status must be VERIFIED, NOT_IN_DISCHARGE, "
                "or DAYS_MISMATCH"
            )

        if match is None:
            return None

        category = item.category.strip().lower()
        if category == "medicine" and "ceiling_price_inr" in match:
            return self._cap_dispute(
                item=item,
                cap=_decimal(match["ceiling_price_inr"]),
                source="NPPA Order 2024",
                violation_category="NPPA_VIOLATION",
            )

        cghs_categories = {
            "procedure",
            "investigation",
            "lab",
            "radiology",
            "room/nursing",
            "bed charge",
        }
        if category in cghs_categories and "cghs_rate_nabh_inr" in match:
            return self._cap_dispute(
                item=item,
                cap=_decimal(match["cghs_rate_nabh_inr"]),
                source="CGHS 2023",
                violation_category="CGHS_BENCHMARK_EXCEEDED",
            )

        return None

    def _cap_dispute(
        self,
        item: BilledItem,
        cap: Decimal,
        source: str,
        violation_category: str,
    ) -> DisputeItem | None:
        billed_unit = _decimal(item.unit_price)
        quantity = _decimal(item.quantity)
        if billed_unit <= cap:
            return None

        unit_overcharge = billed_unit - cap
        overcharge = unit_overcharge * quantity
        if overcharge < _ZERO:
            raise ValueError("Overcharge calculation cannot be negative")

        proof = (
            f"(₹{_money(billed_unit)} billed - ₹{_money(cap)} "
            f"{'NPPA cap' if violation_category == 'NPPA_VIOLATION' else 'CGHS cap'}) "
            f"* {_quantity(quantity)} qty = ₹{_money(overcharge)} overcharge"
        )
        return self._make_dispute(
            item=item,
            fair_reference_price=cap,
            source=source,
            overcharge=overcharge,
            violation_category=violation_category,
            math_proof=proof,
        )

    def _ghost_dispute(
        self, item: BilledItem, clinical_status: str
    ) -> DisputeItem:
        billed_total = _decimal(item.total_price)
        proof = (
            f"₹{_money(billed_total)} billed total "
            f"({clinical_status}) - ₹0.00 fair reference "
            f"= ₹{_money(billed_total)} full disputed amount"
        )
        return self._make_dispute(
            item=item,
            fair_reference_price=_ZERO,
            source="Discharge Mismatch",
            overcharge=billed_total,
            violation_category="PHANTOM_UNRENDERED_SERVICE",
            math_proof=proof,
        )

    @staticmethod
    def _make_dispute(
        item: BilledItem,
        fair_reference_price: Decimal,
        source: str,
        overcharge: Decimal,
        violation_category: str,
        math_proof: str,
    ) -> DisputeItem:
        return DisputeItem(
            page_num=item.page_num,
            line_num=item.line_num,
            raw_citation_text=item.raw_text,
            item_name=item.item_description,
            quantity=_float(_decimal(item.quantity)),
            billed_unit_price=_float(_decimal(item.unit_price)),
            billed_total=_float(_decimal(item.total_price)),
            fair_reference_price=_float(fair_reference_price),
            benchmark_source=source,
            overcharge_amount=_float(overcharge),
            violation_category=violation_category,
            math_proof=math_proof,
        )


def audit_bill(
    billed_items: Sequence[BilledItem],
    matching_results: Sequence[Mapping[str, object] | None],
    clinical_statuses: Sequence[str | ReconciledItem],
) -> AuditResult:
    """Convenience function for a deterministic bill audit."""
    return AuditRuleEngine().audit(
        billed_items=billed_items,
        matching_results=matching_results,
        clinical_statuses=clinical_statuses,
    )


def run_full_audit(
    billed_items: Sequence[BilledItem],
    matcher: object,
    treatments: Mapping[str, object],
) -> AuditResult:
    """Match, clinically reconcile, and deterministically audit bill items."""
    if not isinstance(treatments, Mapping):
        raise TypeError("treatments must be a mapping")

    audit_dict = getattr(matcher, "_audit_dict", None)
    matching_results: list[Mapping[str, object] | None] = []
    if (
        isinstance(audit_dict, list)
        and len(audit_dict) == len(billed_items)
    ):
        for entry in audit_dict:
            matching_results.append(
                entry.get("match") if isinstance(entry, Mapping) else None
            )
    else:
        for item in billed_items:
            match = matcher.match(item.description)
            matching_results.append(match)

    clinical_record = ClinicalRecord(**dict(treatments))
    reconciled_items = cross_check_bill(list(billed_items), clinical_record)
    statuses = [item.status for item in reconciled_items]
    return AuditRuleEngine().audit(
        billed_items=billed_items,
        matching_results=matching_results,
        clinical_statuses=statuses,
    )


def _clinical_status(value: str | ReconciledItem) -> str:
    if isinstance(value, ReconciledItem):
        return value.status
    if isinstance(value, str):
        return value
    raise TypeError("clinical status must be a string or ReconciledItem")


def _decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid numeric audit value: {value!r}") from exc
    if not decimal_value.is_finite():
        raise ValueError(f"Audit value must be finite: {value!r}")
    return decimal_value


def _round(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _float(value: Decimal) -> float:
    return float(_round(value))


def _money(value: Decimal) -> str:
    return f"{_round(value):,.2f}"


def _quantity(value: Decimal) -> str:
    rounded = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral():
        return str(int(rounded))
    return f"{rounded:f}"


__all__ = [
    "AuditResult",
    "AuditRuleEngine",
    "AuditSummary",
    "DisputeItem",
    "audit_bill",
    "run_full_audit",
]
