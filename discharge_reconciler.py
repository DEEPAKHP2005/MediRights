"""Cross-check hospital bill lines against a doctor's discharge summary."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from bill_extractor import BilledItem


class ClinicalRecord(BaseModel):
    """Clinical facts extracted from a discharge summary."""

    admitted_date: date | None = None
    discharge_date: date | None = None
    length_of_stay_days: int = Field(default=0, ge=0)
    icu_days_actual: int = Field(default=0, ge=0)
    procedures_performed: list[str] = Field(default_factory=list)
    medications_administered: list[str] = Field(default_factory=list)
    diagnostic_tests_ordered: list[str] = Field(default_factory=list)


class ReconciledItem(BilledItem):
    """A billed item enriched with clinical verification."""

    status: Literal["VERIFIED", "NOT_IN_DISCHARGE", "DAYS_MISMATCH"]
    explanation: str

    @property
    def clinical_status(self) -> str:
        """Compatibility alias for callers that prefer a clinical-status name."""
        return self.status

    @property
    def verification_status(self) -> str:
        """Compatibility alias for the verification status."""
        return self.status


_DATE_TOKEN = (
    r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d{4}-\d{1,2}-\d{1,2}"
    r"|(?:\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4}))"
)
_ADMISSION_RE = re.compile(
    rf"(?:admitted(?:\s+(?:date|on))?|admission(?:\s+date)?|"
    rf"date\s+of\s+admission|date\s+admitted)\s*[:\-]?\s*({_DATE_TOKEN})",
    re.IGNORECASE,
)
_DISCHARGE_RE = re.compile(
    rf"(?:discharged(?:\s+(?:date|on))?|discharge(?:\s+date)?|"
    rf"date\s+of\s+discharge|date\s+discharged)\s*[:\-]?\s*({_DATE_TOKEN})",
    re.IGNORECASE,
)
_ICU_RE = re.compile(
    r"\bICU\s+(?:stay|days?(?:\s+actual)?|duration)"
    r"\s*(?:[:=\-]|was)?\s*(\d+)\s*(?:days?)?",
    re.IGNORECASE,
)
_SECTION_HEADING_RE = re.compile(
    r"^\s*(?:"
    r"admission|discharge|diagnosis|history|examination|course|condition|"
    r"procedures?|surger(?:y|ies)|operative\s+procedure|medications?|treatment|"
    r"inpatient\s+chart|investigations?|diagnostic\s+tests?|labs?|radiology|"
    r"follow[- ]?up|plan"
    r")(?:\s+[A-Za-z /&()-]+)?\s*:\s*(.*)$",
    re.IGNORECASE,
)
_PROCEDURE_HEADING_RE = re.compile(
    r"^\s*(?:procedures?\s+(?:performed|done)|surger(?:y|ies)|"
    r"operative\s+procedure(?:s)?|procedure(?:s)?\s+performed|"
    r"procedures?)\s*:\s*(.*)$",
    re.IGNORECASE,
)
_MEDICATION_HEADING_RE = re.compile(
    r"^\s*(?:medications?(?:\s+administered|\s+given|\s+chart)?|"
    r"treatment(?:\s+given)?|inpatient\s+chart|"
    r"discharge\s+medications?)\s*:\s*(.*)$",
    re.IGNORECASE,
)
_TEST_HEADING_RE = re.compile(
    r"^\s*(?:diagnostic\s+tests?\s+ordered|investigations?(?:\s+ordered)?|"
    r"diagnostic\s+tests?|labs?(?:\s+investigations?)?|radiology)"
    r"\s*:\s*(.*)$",
    re.IGNORECASE,
)


def parse_discharge_summary(text: str) -> ClinicalRecord:
    """Parse clinical facts and dates from a discharge-summary text."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    admitted_date = _parse_date_from_pattern(text, _ADMISSION_RE)
    discharge_date = _parse_date_from_pattern(text, _DISCHARGE_RE)
    length_of_stay = (
        max(0, (discharge_date - admitted_date).days)
        if admitted_date and discharge_date
        else 0
    )

    icu_match = _ICU_RE.search(text)
    icu_days = int(icu_match.group(1)) if icu_match else 0

    return ClinicalRecord(
        admitted_date=admitted_date,
        discharge_date=discharge_date,
        length_of_stay_days=length_of_stay,
        icu_days_actual=icu_days,
        procedures_performed=_extract_section_items(
            text, _PROCEDURE_HEADING_RE, _clean_procedure
        ),
        medications_administered=_extract_section_items(
            text, _MEDICATION_HEADING_RE, _clean_medication
        ),
        diagnostic_tests_ordered=_extract_section_items(
            text, _TEST_HEADING_RE, _clean_test
        ),
    )


def cross_check_bill(
    billed_items: list[BilledItem], clinical_record: ClinicalRecord
) -> list[ReconciledItem]:
    """Enrich bill items with VERIFIED, NOT_IN_DISCHARGE, or DAYS_MISMATCH."""
    reconciled: list[ReconciledItem] = []
    for item in billed_items:
        status, explanation = _reconcile_item(item, clinical_record)
        reconciled.append(
            ReconciledItem(
                **item.model_dump(),
                status=status,
                explanation=explanation,
            )
        )
    return reconciled


def _reconcile_item(
    item: BilledItem, record: ClinicalRecord
) -> tuple[Literal["VERIFIED", "NOT_IN_DISCHARGE", "DAYS_MISMATCH"], str]:
    description = item.item_description
    category = item.category.lower()

    if "icu" in description.lower() and (
        "bed" in description.lower() or "room" in description.lower()
    ):
        billed_days = item.quantity
        if billed_days > record.icu_days_actual:
            return (
                "DAYS_MISMATCH",
                f"Billed ICU stay is {billed_days:g} days, but discharge "
                f"summary records {record.icu_days_actual} ICU days.",
            )
        if record.icu_days_actual > 0:
            return (
                "VERIFIED",
                f"Billed ICU stay of {billed_days:g} days is within the "
                f"{record.icu_days_actual}-day documented ICU stay.",
            )
        return (
            "NOT_IN_DISCHARGE",
            "ICU bed charge billed, but no ICU stay is documented.",
        )

    if category in {"room/nursing", "room", "bed charge"}:
        if item.quantity > record.length_of_stay_days:
            return (
                "DAYS_MISMATCH",
                f"Billed stay is {item.quantity:g} days, exceeding the "
                f"{record.length_of_stay_days}-day admission duration.",
            )
        if record.length_of_stay_days > 0:
            return (
                "VERIFIED",
                f"Billed stay of {item.quantity:g} days is within the "
                f"{record.length_of_stay_days}-day documented admission.",
            )
        return (
            "NOT_IN_DISCHARGE",
            "Bed/room charge billed, but admission duration is not documented.",
        )

    evidence: list[str]
    evidence_label: str
    if category == "medicine":
        evidence = record.medications_administered
        evidence_label = "medication"
    elif category == "investigation":
        evidence = record.diagnostic_tests_ordered
        evidence_label = "diagnostic test"
    elif category == "procedure":
        evidence = record.procedures_performed
        evidence_label = "procedure"
    else:
        evidence = (
            record.procedures_performed
            + record.medications_administered
            + record.diagnostic_tests_ordered
        )
        evidence_label = "clinical item"

    if _matches_evidence(description, evidence):
        return (
            "VERIFIED",
            f"{description} matches a documented {evidence_label}.",
        )

    return (
        "NOT_IN_DISCHARGE",
        f"{description} has no matching evidence in the discharge summary "
        "(potential ghost billing).",
    )


def _parse_date_from_pattern(text: str, pattern: re.Pattern[str]) -> date | None:
    match = pattern.search(text)
    if not match:
        return None
    return _parse_date(match.group(1))


def _parse_date(value: str) -> date | None:
    cleaned = value.strip().replace(",", "")
    cleaned = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", cleaned, flags=re.IGNORECASE)
    formats = (
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%Y-%m-%d",
        "%d %b %Y",
        "%d %B %Y",
        "%d%b%Y",
        "%d%B%Y",
    )
    for date_format in formats:
        try:
            return datetime.strptime(cleaned, date_format).date()
        except ValueError:
            continue
    return None


def _extract_section_items(
    text: str,
    heading_pattern: re.Pattern[str],
    cleaner,
) -> list[str]:
    lines = text.splitlines()
    values: list[str] = []
    in_section = False

    for line in lines:
        heading_match = heading_pattern.match(line)
        if heading_match:
            in_section = True
            values.extend(_split_section_value(heading_match.group(1), cleaner))
            continue

        if in_section:
            if _SECTION_HEADING_RE.match(line):
                in_section = False
                continue
            values.extend(_split_section_value(line, cleaner))

    return _deduplicate(values)


def _split_section_value(value: str, cleaner) -> list[str]:
    value = value.strip()
    if not value:
        return []
    parts = re.split(r"[,;]\s*", value)
    cleaned = [cleaner(part) for part in parts]
    return [part for part in cleaned if part]


def _clean_procedure(value: str) -> str:
    cleaned = re.sub(r"^\s*(?:[-*•]|(?:\d+[.)]))\s*", "", value)
    cleaned = re.sub(
        r"\s+(?:performed|done)\s*$", "", cleaned, flags=re.IGNORECASE
    )
    return re.sub(r"\s+", " ", cleaned).strip(" .")


def _clean_medication(value: str) -> str:
    cleaned = re.sub(r"^\s*(?:[-*•]|(?:\d+[.)]))\s*", "", value)
    cleaned = re.sub(
        r"^(?:tab(?:let)?s?|inj(?:ection)?|cap(?:sule)?s?|"
        r"syp(?:rup)?|iv|im|po)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:\d+(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|iu)|"
        r"\d+-\d+-\d+|(?:od|bd|bid|tid|qid|hs|sos|daily|twice\s+daily))\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:iv|im|po|oral|intravenous|intramuscular)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip(" ,.-")


def _clean_test(value: str) -> str:
    cleaned = re.sub(r"^\s*(?:[-*•]|(?:\d+[.)]))\s*", "", value)
    cleaned = re.sub(
        r"\s+(?:ordered|done|pending|normal|abnormal)\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip(" .")


def _deduplicate(values: list[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = _normalize(value)
        if key and key not in seen:
            seen.add(key)
            unique.append(value)
    return unique


def _matches_evidence(description: str, evidence: list[str]) -> bool:
    item = _normalize(description)
    if not item:
        return False

    aliases = {
        "cbc": "complete blood count",
        "chest xray": "chest x ray",
        "ct brain": "computed tomography brain",
    }
    item = aliases.get(item, item)

    for entry in evidence:
        candidate = aliases.get(_normalize(entry), _normalize(entry))
        if not candidate:
            continue
        if item == candidate or item in candidate or candidate in item:
            return True
        item_tokens = set(item.split())
        candidate_tokens = set(candidate.split())
        overlap = item_tokens & candidate_tokens
        if overlap and len(overlap) / max(len(item_tokens), len(candidate_tokens)) >= 0.75:
            return True
    return False


def _normalize(value: str) -> str:
    normalized = value.lower().replace("x-ray", "xray")
    normalized = re.sub(
        r"\b(?:tab(?:let)?s?|inj(?:ection)?|cap(?:sule)?s?|"
        r"iv|im|po|oral|intravenous|intramuscular)\b",
        " ",
        normalized,
    )
    normalized = re.sub(
        r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|iu)\b",
        " ",
        normalized,
    )
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return " ".join(normalized.split())


__all__ = [
    "ClinicalRecord",
    "ReconciledItem",
    "cross_check_bill",
    "parse_discharge_summary",
]
