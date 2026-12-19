"""Compatibility parser for treatment facts in a discharge summary."""

from __future__ import annotations

from discharge_reconciler import parse_discharge_summary


def extract_treatments(raw_text: str) -> dict[str, object]:
    """Return discharge-summary facts in a run_full_audit-compatible dict."""
    if not isinstance(raw_text, str):
        raise TypeError("raw_text must be a string")
    return parse_discharge_summary(raw_text).model_dump()


__all__ = ["extract_treatments"]
