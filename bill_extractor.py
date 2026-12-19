"""Extract cited line items from digital PDFs and OCR-readable bill images."""

from __future__ import annotations

import os
import re
import shutil
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable, Literal

from PIL import Image
from pydantic import BaseModel, Field


def _find_tesseract_executable() -> str | None:
    """Locate Tesseract from configuration, PATH, or common Windows installs."""
    configured = os.environ.get("TESSERACT_CMD", "").strip().strip('"')
    candidates: list[str] = []
    if configured:
        candidates.append(configured)

    for command in ("tesseract.exe", "tesseract"):
        located = shutil.which(command)
        if located:
            candidates.append(located)

    program_files = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        r"C:\Program Files",
        r"C:\Program Files (x86)",
    ]
    for directory in program_files:
        if directory:
            candidates.append(
                str(Path(directory) / "Tesseract-OCR" / "tesseract.exe")
            )

    candidates.extend([
        r"C:\Tesseract-OCR\tesseract.exe",
        str(
            Path(os.environ.get("LOCALAPPDATA", "")) /
            "Programs" / "Tesseract-OCR" / "tesseract.exe"
        ),
    ])

    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        located = shutil.which(candidate)
        if located:
            return str(Path(located).resolve())
        executable = Path(candidate).expanduser()
        if executable.is_file():
            return str(executable.resolve())
    return None


class BilledItem(BaseModel):
    """One parsed hospital-bill line item with its source citation."""

    page_num: int = Field(ge=1)
    line_num: int = Field(ge=1)
    raw_text: str
    item_description: str
    category: str
    quantity: float = Field(ge=0)
    unit_price: float = Field(ge=0)
    total_price: float = Field(ge=0)

    @property
    def description(self) -> str:
        """Compatibility alias for item_description."""
        return self.item_description


class BillData(BaseModel):
    """Structured bill metadata and all extracted item lines."""

    patient_name: str | None = None
    bill_no: str | None = None
    bill_date: str | None = None
    extracted_items: list[BilledItem] = Field(default_factory=list)
    total_billed_amount: float = Field(ge=0)
    printed_grand_total: float | None = Field(default=None, ge=0)
    tax_amount: float = Field(default=0, ge=0)
    discount_amount: float = Field(default=0, ge=0)
    tax_basis: Literal["exclusive", "inclusive", "unknown"] = "unknown"
    gst_rate_percent: str | None = None

    @property
    def items(self) -> list[BilledItem]:
        """Compatibility alias for extracted_items."""
        return self.extracted_items


class BillExtractor:
    """Extract bill metadata and item lines from PDFs or image files."""

    _NUMBER = r"(?:₹|Rs\.?|INR\s*)?\s*\d[\d,]*(?:\.\d+)?"
    _ITEM_RE = re.compile(
        rf"^(?P<description>.+?)\s+"
        rf"(?P<quantity>{_NUMBER})\s+"
        rf"(?P<unit_price>{_NUMBER})\s+"
        rf"(?P<total_price>{_NUMBER})\s*$",
        re.IGNORECASE,
    )
    _HEADER_RE = re.compile(
        r"(description|particular|item|service).*(qty|quantity|rate|amount)",
        re.IGNORECASE,
    )
    _TOTAL_RE = re.compile(
        r"(?:grand\s+)?(?:total|net\s+amount|billed\s+amount|amount\s+payable)",
        re.IGNORECASE,
    )
    _METADATA_PATTERNS = {
        "patient_name": re.compile(
            r"(?:patient(?:\s+name)?|name\s+of\s+patient)\s*[:\-]\s*(.+)",
            re.IGNORECASE,
        ),
        "bill_no": re.compile(
            r"(?:bill(?:\s*(?:no|number|#))?|invoice(?:\s*(?:no|number|#))?)"
            r"\s*[:\-]\s*(.+)",
            re.IGNORECASE,
        ),
        "bill_date": re.compile(
            r"(?:bill\s+date|invoice\s+date|date\s+of\s+bill|date)"
            r"\s*[:\-]\s*((?:\d{4}-\d{1,2}-\d{1,2})|"
            r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}))",
            re.IGNORECASE,
        ),
    }

    def extract(self, file_path: str | Path) -> BillData:
        """Extract a PDF or image path into a validated BillData object."""
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Bill file does not exist: {path}")

        suffix = path.suffix.lower()
        if suffix == ".pdf":
            pages = self._extract_pdf_pages(path)
        elif suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}:
            pages = [self._ocr_image(path)]
        else:
            raise ValueError(
                "Unsupported bill file type; expected PDF or an image file"
            )

        return self._build_bill(pages)

    def _extract_pdf_pages(self, path: Path) -> list[str]:
        try:
            import pdfplumber
        except ImportError as exc:
            raise ImportError(
                "pdfplumber is required for PDF extraction"
            ) from exc

        pages: list[str] = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                text = page.extract_text(x_tolerance=3, y_tolerance=3)
                if text and text.strip():
                    pages.append(text)
                else:
                    try:
                        image = page.to_image(resolution=300).original
                    except Exception as exc:
                        raise RuntimeError(
                            f"Could not render PDF page {len(pages) + 1} for OCR"
                        ) from exc
                    pages.append(self._ocr_pil_image(image))
        return pages

    def _ocr_image(self, path: Path) -> str:
        try:
            with Image.open(path) as image:
                return self._ocr_pil_image(image)
        except OSError as exc:
            raise ValueError(f"Could not open image file: {path}") from exc

    @staticmethod
    def _ocr_pil_image(image: Image.Image) -> str:
        try:
            import pytesseract
        except ImportError as exc:
            raise ImportError(
                "pytesseract is required for OCR extraction"
            ) from exc

        executable = _find_tesseract_executable()
        if executable is None:
            raise RuntimeError(
                "Tesseract OCR executable was not found. Add it to PATH, "
                "install it in a standard Windows location, or set TESSERACT_CMD."
            )
        pytesseract.pytesseract.tesseract_cmd = executable

        try:
            ocr_text = pytesseract.image_to_string(image.convert("RGB"))
        except pytesseract.TesseractNotFoundError as exc:
            raise RuntimeError(
                f"Tesseract OCR executable could not be started: {executable}"
            ) from exc
        except pytesseract.TesseractError as exc:
            detail = str(exc).strip()
            raise RuntimeError(
                "Tesseract OCR failed" + (f": {detail}" if detail else ".")
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"Tesseract OCR could not access its files: {exc}") from exc

        if not ocr_text or not ocr_text.strip():
            raise RuntimeError(
                "OCR did not detect readable bill text. Use a clearer JPG, JPEG, "
                "PNG, or scanned PDF image."
            )
        return ocr_text

    def _build_bill(self, pages: Iterable[str]) -> BillData:
        all_lines: list[tuple[int, int, str]] = []
        metadata: dict[str, str | None] = {
            "patient_name": None,
            "bill_no": None,
            "bill_date": None,
        }

        for page_num, page_text in enumerate(pages, start=1):
            lines = page_text.splitlines()
            for line_num, raw_line in enumerate(lines, start=1):
                raw_text = raw_line.strip()
                if not raw_text:
                    continue
                all_lines.append((page_num, line_num, raw_text))
                self._update_metadata(raw_text, metadata)

        items = [
            item
            for page_num, line_num, raw_text in all_lines
            if (item := self._parse_item(page_num, line_num, raw_text)) is not None
        ]
        printed_total = self._extract_declared_total(all_lines)
        tax_amount, discount_amount = self._extract_adjustments(all_lines)
        item_total = sum(
            (Decimal(str(item.total_price)) for item in items),
            Decimal("0"),
        )
        calculated_total = (
            item_total + tax_amount - discount_amount
        )
        if calculated_total < Decimal("0"):
            raise ValueError(
                "Discount exceeds the extracted item and tax total"
            )

        total = printed_total if printed_total is not None else calculated_total
        bill_text = "\n".join(raw_text for _, _, raw_text in all_lines)
        tax_basis, gst_rate_percent = self._detect_tax_context(bill_text)

        return BillData(
            patient_name=metadata["patient_name"],
            bill_no=metadata["bill_no"],
            bill_date=metadata["bill_date"],
            extracted_items=items,
            total_billed_amount=float(
                total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            ),
            printed_grand_total=(
                float(printed_total) if printed_total is not None else None
            ),
            tax_amount=float(tax_amount),
            discount_amount=float(discount_amount),
            tax_basis=tax_basis,
            gst_rate_percent=gst_rate_percent,
        )

    @staticmethod
    def _detect_tax_context(text: str) -> tuple[str, str | None]:
        """Read explicit GST basis and rate; leave unclear bills unknown."""
        inclusive = re.search(
            r"\b(?:inclusive\s+of\s+(?:applicable\s+)?(?:gst|goods\s+and\s+services\s+tax)|"
            r"(?:gst|goods\s+and\s+services\s+tax)\s+(?:is\s+)?included|"
            r"(?:incl|inclusive)\.?\s*(?:of\s*)?gst)\b",
            text,
            re.IGNORECASE,
        )
        exclusive = re.search(
            r"\b(?:exclusive\s+of\s+(?:applicable\s+)?(?:gst|goods\s+and\s+services\s+tax)|"
            r"excluding\s+(?:applicable\s+)?(?:gst|goods\s+and\s+services\s+tax)|"
            r"(?:gst|goods\s+and\s+services\s+tax)\s+(?:will\s+be\s+)?(?:charged\s+)?"
            r"(?:extra|additional)|plus\s+(?:applicable\s+)?"
            r"(?:gst|goods\s+and\s+services\s+tax)|gst\s+extra)\b",
            text,
            re.IGNORECASE,
        )
        if inclusive and exclusive:
            tax_basis = "unknown"
        elif inclusive:
            tax_basis = "inclusive"
        elif exclusive:
            tax_basis = "exclusive"
        else:
            tax_basis = "unknown"

        gst_rates = {
            Decimal(value)
            for value in re.findall(
                r"\bGST\s*@?\s*(\d+(?:\.\d+)?)\s*%", text, re.IGNORECASE
            )
        }
        igst_rates = {
            Decimal(value)
            for value in re.findall(
                r"\bIGST\s*@?\s*(\d+(?:\.\d+)?)\s*%", text, re.IGNORECASE
            )
        }
        cgst_rates = {
            Decimal(value)
            for value in re.findall(
                r"\bCGST\s*@?\s*(\d+(?:\.\d+)?)\s*%", text, re.IGNORECASE
            )
        }
        sgst_rates = {
            Decimal(value)
            for value in re.findall(
                r"\bSGST\s*@?\s*(\d+(?:\.\d+)?)\s*%", text, re.IGNORECASE
            )
        }

        rate: Decimal | None = None
        if len(gst_rates) == 1:
            rate = next(iter(gst_rates))
        elif len(igst_rates) == 1:
            rate = next(iter(igst_rates))
        elif len(cgst_rates) == 1 and len(sgst_rates) == 1:
            rate = next(iter(cgst_rates)) + next(iter(sgst_rates))

        return tax_basis, format(rate.normalize(), "f") if rate is not None else None

    def _update_metadata(
        self, raw_text: str, metadata: dict[str, str | None]
    ) -> None:
        for field_name, pattern in self._METADATA_PATTERNS.items():
            if metadata[field_name] is not None:
                continue
            match = pattern.search(raw_text)
            if match:
                value = match.group(1).strip()
                metadata[field_name] = value

    def _parse_item(
        self, page_num: int, line_num: int, raw_text: str
    ) -> BilledItem | None:
        if self._HEADER_RE.search(raw_text) or self._TOTAL_RE.search(raw_text):
            return None

        match = self._ITEM_RE.match(raw_text)
        if match is None:
            return None

        description = match.group("description").strip()
        if not description:
            return None

        quantity = self._parse_number(match.group("quantity"))
        unit_price = self._parse_number(match.group("unit_price"))
        total_price = self._parse_number(match.group("total_price"))
        if quantity is None or unit_price is None or total_price is None:
            return None

        return BilledItem(
            page_num=page_num,
            line_num=line_num,
            raw_text=raw_text,
            item_description=description,
            category=self._classify(description),
            quantity=quantity,
            unit_price=unit_price,
            total_price=total_price,
        )

    @staticmethod
    def _parse_number(value: str) -> float | None:
        cleaned = re.sub(r"(?i)(?:₹|rs\.?|inr)\s*", "", value)
        cleaned = cleaned.replace(",", "").strip()
        try:
            number = float(cleaned)
        except ValueError:
            return None
        return number if number >= 0 else None

    @staticmethod
    def _classify(description: str) -> str:
        text = description.lower()
        category_keywords = (
            ("Medicine", r"\b(?:inj|injection|tab|tablet|syrup|capsule|cap|"
             r"infusion|drops|saline|medicine|drug|paracetamol|ceftriaxone"
             r"|meropenem|pantoprazole)\b"),
            ("Investigation", r"\b(?:lab|test|xray|x-ray|ct|mri|ultrasound|"
             r"ecg|echo|blood|urine|lipid|profile|cbc)\b"),
            ("Room/Nursing", r"\b(?:room|bed|ward|icu|nursing|admission|stay)\b"),
            ("Consumables", r"\b(?:consumable|mask|glove|syringe|catheter|"
             r"dressing|cotton|cannula|iv set)\b"),
            ("Procedure", r"\b(?:procedure|surgery|operation|consultation|"
             r"angioplasty|appendectomy|cataract|cesarean|delivery)\b"),
        )
        for category, pattern in category_keywords:
            if re.search(pattern, text):
                return category
        return "Procedure"

    def _extract_declared_total(
        self, lines: list[tuple[int, int, str]]
    ) -> Decimal | None:
        for _, _, raw_text in reversed(lines):
            if not self._TOTAL_RE.search(raw_text):
                continue
            numbers = re.findall(self._NUMBER, raw_text, flags=re.IGNORECASE)
            if numbers:
                parsed = self._parse_number(numbers[-1])
                if parsed is not None:
                    return Decimal(str(parsed))
        return None

    def _extract_adjustments(
        self, lines: list[tuple[int, int, str]]
    ) -> tuple[Decimal, Decimal]:
        tax_total = Decimal("0")
        discount_total = Decimal("0")
        tax_pattern = re.compile(
            r"\b(?:tax|gst|cgst|sgst|igst|vat|service\s*tax)\b",
            re.IGNORECASE,
        )
        discount_pattern = re.compile(
            r"\b(?:discount|deduction|concession|rebate)\b",
            re.IGNORECASE,
        )

        for _, _, raw_text in lines:
            if tax_pattern.search(raw_text):
                amount = self._extract_adjustment_amount(raw_text)
                if amount is not None:
                    tax_total += amount
            if discount_pattern.search(raw_text):
                amount = self._extract_adjustment_amount(raw_text)
                if amount is not None:
                    discount_total += amount

        return tax_total, discount_total

    def _extract_adjustment_amount(self, raw_text: str) -> Decimal | None:
        if re.search(r"%\s*$", raw_text.strip()):
            return None
        numbers = re.findall(self._NUMBER, raw_text, flags=re.IGNORECASE)
        if not numbers:
            return None
        parsed = self._parse_number(numbers[-1])
        if parsed is None:
            return None
        return Decimal(str(parsed))


def extract_bill(file_path: str | Path) -> BillData:
    """Convenience function to extract a bill PDF or image."""
    return BillExtractor().extract(file_path)


__all__ = ["BilledItem", "BillData", "BillExtractor", "extract_bill"]
