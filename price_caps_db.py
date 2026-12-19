"""SQLite-backed Indian healthcare price-cap data and fuzzy matcher."""

from __future__ import annotations

import sqlite3
import re
from pathlib import Path
from typing import Any, Literal

from rapidfuzz import fuzz


NPPA_MEDICINES = (
    (1, "Dolo (Paracetamol)", "Paracetamol", "Tablet", "650mg", 2.10, "NPPA Ceiling Price Schedule 2024"),
    (2, "Paracetamol", "Paracetamol", "Tablet", "500mg", 1.60, "NPPA Ceiling Price Schedule 2024"),
    (3, "Amoxicillin + Clavulanate", "Amoxicillin + Clavulanic Acid", "Tablet", "625mg", 26.40, "NPPA Ceiling Price Schedule 2024"),
    (4, "Ceftriaxone", "Ceftriaxone", "Injection", "1g", 58.50, "NPPA Ceiling Price Schedule 2024"),
    (5, "Meropenem", "Meropenem", "Injection", "1g", 950.00, "NPPA Ceiling Price Schedule 2024"),
    (6, "Pantoprazole", "Pantoprazole", "Tablet", "40mg", 8.40, "NPPA Ceiling Price Schedule 2024"),
    (7, "Atorvastatin", "Atorvastatin", "Tablet", "10mg", 7.50, "NPPA Ceiling Price Schedule 2024"),
    (8, "Metformin", "Metformin", "Tablet", "500mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
    (9, "Amlodipine", "Amlodipine", "Tablet", "5mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
    (10, "Telmisartan", "Telmisartan", "Tablet", "40mg", 6.80, "NPPA Ceiling Price Schedule 2024"),
    (11, "Losartan", "Losartan", "Tablet", "50mg", 5.50, "NPPA Ceiling Price Schedule 2024"),
    (12, "Azithromycin", "Azithromycin", "Tablet", "500mg", 14.70, "NPPA Ceiling Price Schedule 2024"),
    (13, "Ciprofloxacin", "Ciprofloxacin", "Tablet", "500mg", 5.00, "NPPA Ceiling Price Schedule 2024"),
    (14, "Diclofenac", "Diclofenac Sodium", "Tablet", "50mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
    (15, "Ibuprofen", "Ibuprofen", "Tablet", "400mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
    (16, "Cetirizine", "Cetirizine", "Tablet", "10mg", 1.80, "NPPA Ceiling Price Schedule 2024"),
    (17, "Levocetirizine", "Levocetirizine", "Tablet", "5mg", 2.50, "NPPA Ceiling Price Schedule 2024"),
    (18, "Omeprazole", "Omeprazole", "Capsule", "20mg", 4.50, "NPPA Ceiling Price Schedule 2024"),
    (19, "Ranitidine", "Ranitidine", "Tablet", "150mg", 2.40, "NPPA Ceiling Price Schedule 2024"),
    (20, "Furosemide", "Furosemide", "Tablet", "40mg", 1.50, "NPPA Ceiling Price Schedule 2024"),
    (21, "Spironolactone", "Spironolactone", "Tablet", "25mg", 3.20, "NPPA Ceiling Price Schedule 2024"),
    (22, "Aspirin", "Acetylsalicylic Acid", "Tablet", "75mg", 1.20, "NPPA Ceiling Price Schedule 2024"),
    (23, "Clopidogrel", "Clopidogrel", "Tablet", "75mg", 10.50, "NPPA Ceiling Price Schedule 2024"),
    (24, "Enalapril", "Enalapril", "Tablet", "5mg", 3.10, "NPPA Ceiling Price Schedule 2024"),
    (25, "Glimepiride", "Glimepiride", "Tablet", "1mg", 1.40, "NPPA Ceiling Price Schedule 2024"),
    (26, "Human Mixtard 30/70", "Human Insulin 30/70", "Injection", "100IU/ml", 380.00, "NPPA Ceiling Price Schedule 2024"),
    (27, "Normal Saline", "Sodium Chloride", "Infusion", "500ml", 35.00, "NPPA Ceiling Price Schedule 2024"),
    (28, "Ringer Lactate", "Compound Sodium Lactate", "Infusion", "500ml", 42.00, "NPPA Ceiling Price Schedule 2024"),
    (29, "Heparin", "Heparin Sodium", "Injection", "5000IU/ml", 120.00, "NPPA Ceiling Price Schedule 2024"),
    (30, "Coronary Drug Eluting Stent", "Drug Eluting Coronary Stent", "Medical Device", "1 unit", 34128.00, "NPPA Ceiling Price Schedule 2024"),
)


CGHS_PROCEDURES = (
    (1, "Complete Blood Count", "Lab", 135.00, "CGHS-LAB-001"),
    (2, "Lipid Profile", "Lab", 200.00, "CGHS-LAB-002"),
    (3, "Liver Function Test", "Lab", 300.00, "CGHS-LAB-003"),
    (4, "Kidney Function Test", "Lab", 300.00, "CGHS-LAB-004"),
    (5, "Thyroid Profile", "Lab", 200.00, "CGHS-LAB-005"),
    (6, "Chest X-Ray", "Radiology", 120.00, "CGHS-RAD-001"),
    (7, "X-Ray Abdomen", "Radiology", 150.00, "CGHS-RAD-002"),
    (8, "CT Brain", "Radiology", 1400.00, "CGHS-RAD-003"),
    (9, "CT Chest", "Radiology", 2500.00, "CGHS-RAD-004"),
    (10, "MRI Brain", "Radiology", 2500.00, "CGHS-RAD-005"),
    (11, "MRI Spine", "Radiology", 3500.00, "CGHS-RAD-006"),
    (12, "Ultrasound Abdomen", "Radiology", 500.00, "CGHS-RAD-007"),
    (13, "ECG", "Lab", 100.00, "CGHS-LAB-006"),
    (14, "Echocardiography", "Lab", 800.00, "CGHS-LAB-007"),
    (15, "Consultation Fee", "Lab", 300.00, "CGHS-CON-001"),
    (16, "Normal Ward Bed per day", "Bed Charge", 1000.00, "CGHS-BED-001"),
    (17, "Semi-private Ward Bed per day", "Bed Charge", 1500.00, "CGHS-BED-002"),
    (18, "Private Ward Bed per day", "Bed Charge", 2000.00, "CGHS-BED-003"),
    (19, "ICU Bed per day", "Bed Charge", 2600.00, "CGHS-BED-004"),
    (20, "Appendectomy", "Surgery", 25000.00, "CGHS-SUR-001"),
    (21, "Hernia Repair", "Surgery", 25000.00, "CGHS-SUR-002"),
    (22, "Cataract Surgery", "Surgery", 12000.00, "CGHS-SUR-003"),
    (23, "Cesarean Section", "Surgery", 22000.00, "CGHS-SUR-004"),
    (24, "Knee Replacement", "Surgery", 65000.00, "CGHS-SUR-005"),
    (25, "Coronary Angioplasty", "Surgery", 70000.00, "CGHS-SUR-006"),
)


class PriceCapMatcher:
    """Store NPPA and CGHS records and fuzzy-match bill description text."""

    def __init__(self, db_path: str | Path = ":memory:", *, seed_data: bool = True) -> None:
        self.db_path = str(db_path)
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()
        if seed_data:
            self._seed_tables()

    def _create_tables(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS nppa_medicines (
                id INTEGER PRIMARY KEY,
                medicine_name TEXT NOT NULL,
                generic_name TEXT NOT NULL,
                dosage_form TEXT NOT NULL,
                strength TEXT NOT NULL,
                ceiling_price_inr REAL NOT NULL,
                nppa_order_ref TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cghs_procedures (
                id INTEGER PRIMARY KEY,
                procedure_name TEXT NOT NULL,
                category TEXT NOT NULL,
                cghs_rate_nabh_inr REAL NOT NULL,
                cghs_code TEXT NOT NULL
            );
            """
        )

    def _seed_tables(self) -> None:
        if self.connection.execute("SELECT 1 FROM nppa_medicines LIMIT 1").fetchone() is None:
            self.connection.executemany(
                """
                INSERT INTO nppa_medicines (
                    id, medicine_name, generic_name, dosage_form,
                    strength, ceiling_price_inr, nppa_order_ref
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                NPPA_MEDICINES,
            )
        if self.connection.execute("SELECT 1 FROM cghs_procedures LIMIT 1").fetchone() is None:
            self.connection.executemany(
                """
                INSERT INTO cghs_procedures (
                    id, procedure_name, category, cghs_rate_nabh_inr, cghs_code
                ) VALUES (?, ?, ?, ?, ?)
                """,
                CGHS_PROCEDURES,
            )
        self.connection.commit()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.connection.close()

    def __enter__(self) -> "PriceCapMatcher":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_medicine(self, medicine_id: int) -> dict[str, Any] | None:
        """Return one NPPA medicine by primary key."""
        row = self.connection.execute(
            "SELECT * FROM nppa_medicines WHERE id = ?", (medicine_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def get_procedure(self, procedure_id: int) -> dict[str, Any] | None:
        """Return one CGHS procedure by primary key."""
        row = self.connection.execute(
            "SELECT * FROM cghs_procedures WHERE id = ?", (procedure_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def query_medicines(self, search: str | None = None) -> list[dict[str, Any]]:
        """Return all medicines, optionally filtered by a SQL LIKE search."""
        if search is None:
            rows = self.connection.execute(
                "SELECT * FROM nppa_medicines ORDER BY id"
            ).fetchall()
        else:
            pattern = f"%{search}%"
            rows = self.connection.execute(
                """
                SELECT * FROM nppa_medicines
                WHERE medicine_name LIKE ? OR generic_name LIKE ?
                   OR dosage_form LIKE ? OR strength LIKE ?
                ORDER BY id
                """,
                (pattern, pattern, pattern, pattern),
            ).fetchall()
        return [dict(row) for row in rows]

    def query_procedures(self, search: str | None = None) -> list[dict[str, Any]]:
        """Return all procedures, optionally filtered by a SQL LIKE search."""
        if search is None:
            rows = self.connection.execute(
                "SELECT * FROM cghs_procedures ORDER BY id"
            ).fetchall()
        else:
            pattern = f"%{search}%"
            rows = self.connection.execute(
                """
                SELECT * FROM cghs_procedures
                WHERE procedure_name LIKE ? OR category LIKE ? OR cghs_code LIKE ?
                ORDER BY id
                """,
                (pattern, pattern, pattern),
            ).fetchall()
        return [dict(row) for row in rows]

    def match_medicine(self, bill_text: str) -> dict[str, Any] | None:
        """Match bill text to an NPPA medicine with a score above 75."""
        return self._match(
            bill_text,
            self.query_medicines(),
            ("medicine_name", "generic_name", "dosage_form", "strength"),
        )

    def match_procedure(self, bill_text: str) -> dict[str, Any] | None:
        """Match bill text to a CGHS procedure with a score above 75."""
        return self._match(
            bill_text,
            self.query_procedures(),
            ("procedure_name", "category", "cghs_code"),
        )

    def match(
        self,
        bill_text: str,
        record_type: Literal[
            "auto", "medicine", "nppa", "procedure", "cghs"
        ] = "auto",
    ) -> dict[str, Any] | None:
        """Match text against either NPPA medicines or CGHS procedures."""
        aliases = {
            "auto": "auto",
            "medicine": "medicine",
            "nppa": "medicine",
            "procedure": "procedure",
            "cghs": "procedure",
        }
        try:
            normalized_type = aliases[record_type.lower()]
        except KeyError as exc:
            raise ValueError(
                "record_type must be 'medicine', 'nppa', 'procedure', or 'cghs'"
            ) from exc
        if normalized_type == "medicine":
            return self.match_medicine(bill_text)
        if normalized_type == "auto":
            medicine = self.match_medicine(bill_text)
            procedure = self.match_procedure(bill_text)
            candidates = [
                result
                for result in (medicine, procedure)
                if result is not None
            ]
            if not candidates:
                return None
            best = max(candidates, key=lambda result: result["confidence_score"])
            best["match_type"] = (
                "medicine" if best is medicine else "procedure"
            )
            return best
        return self.match_procedure(bill_text)

    def _match(
        self,
        bill_text: str,
        records: list[dict[str, Any]],
        candidate_fields: tuple[str, ...],
    ) -> dict[str, Any] | None:
        if not isinstance(bill_text, str) or not bill_text.strip():
            raise ValueError("bill_text must be a non-empty string")

        normalized_bill = self._normalize_text(bill_text)
        best_record: dict[str, Any] | None = None
        best_score = 0.0
        for record in records:
            candidates = {
                " ".join(str(record[field]) for field in candidate_fields),
                " ".join(str(record[field]) for field in candidate_fields[:2]),
            }
            for field in candidate_fields:
                candidates.add(str(record[field]))
            for candidate in candidates:
                normalized_candidate = self._normalize_text(candidate)
                bill_tokens = set(normalized_bill.split())
                candidate_tokens = set(normalized_candidate.split())
                meaningful_overlap = bill_tokens & candidate_tokens - {
                    token
                    for token in bill_tokens | candidate_tokens
                    if token.isdigit()
                }
                if not meaningful_overlap:
                    continue
                score = float(
                    fuzz.token_set_ratio(normalized_bill, normalized_candidate)
                )
                if score > best_score:
                    best_score = score
                    best_record = record

        if best_record is None or best_score <= 75:
            return None

        result = dict(best_record)
        result["confidence_score"] = best_score
        if "ceiling_price_inr" in result:
            result["ceiling_price"] = result["ceiling_price_inr"]
        elif "cghs_rate_nabh_inr" in result:
            result["ceiling_price"] = result["cghs_rate_nabh_inr"]
        return result

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize bill abbreviations and units before token-set matching."""
        normalized = text.lower().replace("x-ray", "xray")
        normalized = re.sub(r"(?<=\d)(mg|mcg|ml|g|iu)\b", "", normalized)
        normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
        tokens = normalized.split()
        ignored = {"tab", "tabs", "tablet", "tablets", "inj", "injection"}
        return " ".join(token for token in tokens if token not in ignored)


def load_price_caps() -> "PriceCapMatcher":
    """Load a seeded PriceCapMatcher for one audit run."""
    return PriceCapMatcher()


__all__ = [
    "CGHS_PROCEDURES",
    "NPPA_MEDICINES",
    "PriceCapMatcher",
    "load_price_caps",
]
