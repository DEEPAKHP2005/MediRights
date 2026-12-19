import sys
import os
import re
import secrets
import sqlite3
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import (
    Flask,
    g,
    jsonify,
    redirect,
    render_template_string,
    request,
    send_file,
    send_from_directory,
    session,
)
from werkzeug.security import check_password_hash, generate_password_hash
import tempfile
from io import BytesIO
from bill_extractor import BillExtractor
from report_generator import (
    generate_audit_report_pdf,
    generate_complaint_pdf,
    generate_complaint_text,
    generate_saved_complaint_pdf,
)
from price_caps_db import (
    NPPA_2026_NOTIFICATION_REFERENCE,
    NPPA_2026_NOTIFICATION_URL,
    PriceCapMatcher,
    normalize_nppa_form,
    normalize_nppa_strength,
    normalize_nppa_unit,
)

app = Flask(__name__)
app.secret_key = os.environ.get(
    'MEDIRIGHTS_SECRET_KEY',
    secrets.token_hex(32),
)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=86400,
)

frontend_dir = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'frontend'
)
DATABASE_PATH = os.environ.get(
    'MEDIRIGHTS_DB_PATH',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'medirights.db'),
)

CENT = Decimal("0.01")


def _database():
    database = g.get('medirights_database')
    if database is None:
        database = sqlite3.connect(DATABASE_PATH)
        database.row_factory = sqlite3.Row
        g.medirights_database = database
    return database


def _initialize_users_table():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    database = sqlite3.connect(DATABASE_PATH)
    try:
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        database.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email)"
        )
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS complaints (
                complaint_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                hospital_name TEXT NOT NULL,
                bill_number TEXT NOT NULL,
                complaint_letter TEXT NOT NULL,
                letter_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                status TEXT NOT NULL DEFAULT 'Draft',
                destination TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (user_id, letter_hash)
            )
            """
        )
        complaint_columns = {
            row[1] for row in database.execute("PRAGMA table_info(complaints)")
        }
        if 'destination' not in complaint_columns:
            database.execute("ALTER TABLE complaints ADD COLUMN destination TEXT")
        if 'is_demo' not in complaint_columns:
            database.execute(
                "ALTER TABLE complaints ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0"
            )
        database.execute(
            """
            CREATE INDEX IF NOT EXISTS complaints_user_created
            ON complaints(user_id, created_at DESC)
            """
        )
        database.commit()
    finally:
        database.close()


_initialize_users_table()


@app.teardown_appcontext
def _close_medirights_database(_error=None):
    database = g.pop('medirights_database', None)
    if database is not None:
        database.close()


def _csrf_token():
    token = session.get('_csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token


def _validate_csrf():
    submitted = request.form.get('csrf_token', '')
    expected = session.get('_csrf_token', '')
    return bool(submitted and expected and secrets.compare_digest(submitted, expected))


def _validate_json_csrf():
    payload = request.get_json(silent=True)
    submitted = payload.get('csrf_token', '') if isinstance(payload, dict) else ''
    expected = session.get('_csrf_token', '')
    return bool(
        submitted and expected and
        secrets.compare_digest(submitted, expected)
    )


def _normalized_email(value):
    return str(value or '').strip().lower()


def _valid_email(value):
    return re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", value) is not None


def _auth_page(filename, error_message=''):
    path = os.path.join(frontend_dir, filename)
    with open(path, 'r', encoding='utf-8') as page_file:
        template = page_file.read()
    return render_template_string(
        template,
        csrf_token=_csrf_token(),
        error_message=error_message,
    )


def _current_user():
    user_id = session.get('user_id')
    if user_id is None:
        return None
    row = _database().execute(
        "SELECT id, full_name, email FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _complaint_letter_hash(letter_text):
    import hashlib
    return hashlib.sha256(letter_text.encode('utf-8')).hexdigest()


def _nppa_price_catalog():
    """Return this request's SQLite catalog, creating it on first use."""
    catalog = g.get("nppa_price_catalog")
    if catalog is None:
        catalog = PriceCapMatcher()
        g.nppa_price_catalog = catalog
    return catalog


@app.teardown_appcontext
def _close_nppa_price_catalog(_error=None):
    """Close the request-owned SQLite connection when Flask tears down g."""
    catalog = g.pop("nppa_price_catalog", None)
    if catalog is not None:
        catalog.close()


def _decimal(value):
    return Decimal(str(value))


def _money(value):
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def _money_text(value):
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), ".2f")


def _quantity_text(value):
    quantity = Decimal(str(value))
    if quantity == quantity.to_integral_value():
        return str(int(quantity))
    return format(quantity.normalize(), "f")


def _parse_bill_date(value):
    """Parse only unambiguous ISO or numeric dates."""
    if not value:
        return None
    text = str(value).strip()
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    numeric = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if not numeric:
        return None
    first, second, year = (int(part) for part in numeric.groups())
    if first == second:
        month, day = first, second
    elif first > 12 and second <= 12:
        day, month = first, second
    elif second > 12 and first <= 12:
        month, day = first, second
    else:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _medicine_strength(description):
    match = re.search(
        r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*"
        r"(mcg|ug|mg|gm|g|ml|l|iu)"
        r"(?:\s*/\s*(\d+(?:\.\d+)?)\s*(mcg|ug|mg|gm|g|ml|l|iu))?\b",
        description,
        re.IGNORECASE,
    )
    return normalize_nppa_strength(match.group(0)) if match else None


def _medicine_form_and_unit(description):
    text = description.lower()
    if re.search(r"\b(?:tab(?:let)?s?)\b", text):
        return "tablet", "tablet"
    if re.search(r"\b(?:cap(?:sule)?s?)\b", text):
        return "capsule", "capsule"
    if re.search(r"\b(?:inj|injection)\b", text):
        if re.search(r"\b(?:vial)s?\b", text):
            return "injection", "vial"
        if re.search(r"\b(?:ampoule|ampule|amp)s?\b", text):
            return "injection", "ampoule"
        if re.search(r"\b(?:1\s*)?(?:ml|milliliter)s?\b", text):
            return "injection", "ml"
        return "injection", None
    if re.search(r"\b(?:infusion|saline)\b", text):
        return "infusion", None
    if re.search(r"\b(?:syrup|oral\s+liquid)\b", text):
        return "oral liquid", None
    return None, None


def _verified_medicine_match(description, bill_date=None):
    records = _nppa_price_catalog().query_verified_nppa()
    possible = [
        record for record in records
        if record["generic_name"] and re.search(
            rf"(?<![A-Za-z]){re.escape(record['generic_name'])}(?![A-Za-z])",
            description, re.IGNORECASE,
        )
    ]
    generic_names = {record["generic_key"]: record["generic_name"] for record in possible}
    if not generic_names:
        return None, None, "Price unavailable", (
            "No official NPPA reference matches this generic name."
        )
    if len(generic_names) != 1:
        return None, None, "Needs verification", (
            "The bill description does not identify one unambiguous generic name."
        )

    strength = _medicine_strength(description)
    form, unit = _medicine_form_and_unit(description)
    if not strength or not form:
        return None, unit, "Needs verification", (
            "The bill description is missing a verified strength or dosage form."
        )
    generic_key = next(iter(generic_names))
    candidates = [
        record for record in possible
        if record["generic_key"] == generic_key
        and record["strength_key"] == normalize_nppa_strength(strength)
        and record["form_key"] == normalize_nppa_form(form)
    ]
    if not candidates:
        return None, unit, "Price unavailable", (
            "No official NPPA rate matches this exact generic, strength, and dosage form."
        )

    unit_uncertain = not unit
    if unit:
        exact_unit = [
            record for record in candidates
            if record["unit_key"] == normalize_nppa_unit(unit)
        ]
        if not exact_unit:
            return None, unit, "Needs verification", (
                "Generic, strength, and dosage form have a reference, but the bill unit does not match it."
            )
        candidates = exact_unit
    else:
        candidate_units = {record["unit_key"] for record in candidates}
        if len(candidate_units) != 1:
            return None, None, "Needs verification", (
                "The bill omits a unit and multiple NPPA units are possible."
            )
        unit = candidates[0]["unit"]

    dated = [record for record in candidates if record["effective_from"]]
    status = None
    reason = ""
    if bill_date:
        applicable = [
            record for record in candidates
            if (record["effective_from"] is None or record["effective_from"] <= bill_date)
            and (record["effective_to"] is None or record["effective_to"] >= bill_date)
        ]
        if applicable:
            selected = max(
                applicable,
                key=lambda record: record["effective_from"] or date.min,
            )
        else:
            future = [record for record in dated if record["effective_from"] > bill_date]
            if future:
                selected = min(future, key=lambda record: record["effective_from"])
                status = "Not applicable"
                reason = (
                    "The candidate rate starts after the bill date "
                    f"({selected['effective_from'].isoformat()})."
                )
            else:
                selected = max(candidates, key=lambda record: record["effective_from"] or date.min)
                status = "Needs verification"
                reason = "The available rate is expired or has no applicable effective date."
    else:
        selected = max(candidates, key=lambda record: record["effective_from"] or date.min)
        status = "Needs verification"
        reason = "The bill date is missing or ambiguous."

    if unit_uncertain and status != "Not applicable":
        status = "Needs verification"
        reason = "The unit is absent from the bill; this is a candidate based on the unique NPPA unit."
    if not selected["record_verified"] and status != "Not applicable":
        status = "Needs verification"
        reason = "The rate lacks complete effective-date, source, or GST-basis metadata."
    if selected["gst_exclusive"] is not True and status != "Not applicable":
        status = "Needs verification"
        reason = "The NPPA record does not establish that the listed rate excludes GST."
    return selected, unit, status, reason

def _medicine_price_verification(bill_data):
    rows = []
    confirmed_total = Decimal("0")
    bill_date = _parse_bill_date(bill_data.bill_date)
    items = getattr(bill_data, "extracted_items", None) or getattr(bill_data, "items", [])

    for item in items:
        category = str(getattr(item, "category", "") or "").strip().casefold()
        if category != "medicine":
            continue
        description = (
            getattr(item, "item_description", None)
            or getattr(item, "description", None)
            or "Medicine item"
        )
        observed = Decimal(str(item.unit_price))
        quantity = Decimal(str(item.quantity))
        record, unit, status, reason = _verified_medicine_match(description, bill_date)
        row = {
            "medicine": description,
            "quantity": _quantity_text(quantity),
            "hospital_rate": _money_text(observed),
            "unit": unit,
            "nppa_rate": None,
            "price_difference": None,
            "difference_confirmed": False,
            "confirmed_overcharge": "0.00",
            "status": status or "Needs verification",
            "explanation": reason or "",
            "source_reference": None,
            "source_url": None,
            "page_num": item.page_num,
            "line_num": item.line_num,
        }
        if record is None:
            rows.append(row)
            continue

        ceiling = record["ceiling_price_inr"]
        row["nppa_rate"] = _money_text(ceiling)
        row["unit"] = record["unit"]
        row["source_reference"] = record["notification_reference"] or None
        row["source_url"] = record["source_url"] or None
        if status:
            if status != "Not applicable":
                row["price_difference"] = _money_text(observed - ceiling)
            rows.append(row)
            continue

        effective_from = record["effective_from"]
        if bill_date is not None and effective_from and bill_date < effective_from:
            row["status"] = "Not applicable"
            row["explanation"] = (
                f"The bill date predates the rate effective date ({effective_from.isoformat()})."
            )
            rows.append(row)
            continue

        issues = []
        if bill_date is None:
            issues.append("The bill date is missing or ambiguous.")
        comparable = None
        if bill_data.tax_basis == "exclusive":
            comparable = observed
        elif bill_data.tax_basis == "inclusive" and bill_data.gst_rate_percent:
            tax_rate = Decimal(str(bill_data.gst_rate_percent))
            if tax_rate >= 0:
                comparable = observed * Decimal("100") / (Decimal("100") + tax_rate)
            else:
                issues.append("The GST rate is invalid.")
        else:
            issues.append(
                "The bill does not establish whether the hospital rate includes applicable GST."
            )

        if issues or comparable is None:
            row["price_difference"] = _money_text(observed - ceiling)
            row["status"] = "Needs verification"
            row["explanation"] = " ".join(issues) or (
                "The rate cannot be compared on a tax-equivalent basis."
            )
            rows.append(row)
            continue

        difference = comparable - ceiling
        overcharge = (max(difference, Decimal("0")) * quantity).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        row["price_difference"] = _money_text(difference)
        row["difference_confirmed"] = True
        row["confirmed_overcharge"] = _money_text(overcharge)
        if difference > 0:
            row["status"] = "Confirmed over ceiling"
            row["explanation"] = (
                "Exact generic, strength, dosage form, and unit match; "
                "bill date and GST basis are comparable."
            )
            confirmed_total += overcharge
        else:
            row["status"] = "Within NPPA ceiling"
            row["explanation"] = (
                "Exact product match; applicable date and GST basis verified."
            )
        rows.append(row)
    return rows, confirmed_total

def _cghs_price_comparison(bill_data):
    rows = []
    items = getattr(bill_data, "extracted_items", None) or getattr(bill_data, "items", [])
    test_categories = {"investigation", "lab", "laboratory", "radiology", "test"}
    catalog = _nppa_price_catalog()

    for item in items:
        category = str(getattr(item, "category", "") or "").strip().casefold()
        if category not in test_categories:
            continue
        test_name = (
            getattr(item, "item_description", None)
            or getattr(item, "description", None)
            or "Hospital test"
        )
        hospital_price = Decimal(str(item.unit_price))
        match = catalog.match_cghs_test(test_name)
        row = {
            "test_name": test_name,
            "hospital_price": _money_text(hospital_price),
            "unit": None,
            "cghs_reference_min": None,
            "cghs_reference_max": None,
            "cghs_reference_rate": None,
            "price_difference": None,
            "status": "Price unavailable",
            "government_sources": [],
            "explanation": "",
            "page_num": item.page_num,
            "line_num": item.line_num,
        }
        if match is None:
            row["explanation"] = "No matching test name or alias is present in the CGHS reference CSV."
            rows.append(row)
            continue
        if match.get("ambiguous"):
            row["status"] = "Needs verification"
            row["explanation"] = (
                "The test alias matches multiple CGHS reference tests: "
                + ", ".join(match["candidates"])
            )
            rows.append(row)
            continue

        rate_min = match["rate_min"]
        rate_max = match["rate_max"]
        row["unit"] = match["unit"] or None
        row["cghs_reference_min"] = _money_text(rate_min)
        row["cghs_reference_max"] = _money_text(rate_max)
        row["cghs_reference_rate"] = (
            _money_text(rate_min)
            if rate_min == rate_max
            else f"{_money_text(rate_min)} - {_money_text(rate_max)}"
        )
        row["government_sources"] = match["government_sources"]
        review_required = "verify_panel_components" in match["match_rules"]
        if review_required:
            row["status"] = "Needs verification"
            row["explanation"] = " ".join(match["match_notes"])
        else:
            row["status"] = "Benchmark only"
            row["explanation"] = (
                "Hospital city tier and facility category are unknown. "
                "The CGHS reference is shown as a benchmark; no price difference is confirmed."
            )
            if match["match_notes"]:
                row["explanation"] += " " + " ".join(match["match_notes"])
        rows.append(row)
    return rows

def _bill_total_verification(bill_data):
    item_total = sum(
        (_decimal(item.total_price) for item in bill_data.extracted_items),
        Decimal("0"),
    )
    tax_amount = _decimal(bill_data.tax_amount)
    discount_amount = _decimal(bill_data.discount_amount)
    calculated_total = item_total + tax_amount - discount_amount

    printed_total = bill_data.printed_grand_total
    if printed_total is None:
        return {
            'hospital_bill_total': None,
            'calculated_total': _money(calculated_total),
            'unexplained_difference': None,
            'verification_status': 'unable',
        }

    hospital_total = _decimal(printed_total)
    difference = hospital_total - calculated_total
    status = 'match' if difference == Decimal("0") else 'discrepancy'
    return {
        'hospital_bill_total': _money(hospital_total),
        'calculated_total': _money(calculated_total),
        'unexplained_difference': _money(difference),
        'verification_status': status,
    }


def _normalize_item_name(value):
    normalized = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return " ".join(normalized.split())


def _duplicate_charges(bill_data):
    groups = defaultdict(list)
    bill_date = (bill_data.bill_date or "").strip().lower()

    for item in bill_data.extracted_items:
        key = (
            _normalize_item_name(item.item_description),
            _decimal(item.quantity),
            _decimal(item.unit_price),
            _decimal(item.total_price),
            bill_date,
        )
        groups[key].append(item)

    duplicate_charges = []
    duplicate_citations = set()
    duplicate_amount = Decimal("0")

    for items in groups.values():
        if len(items) < 2:
            continue

        amount = _decimal(items[0].total_price)
        duplicate_amount += amount
        citations = [
            {
                'page_num': item.page_num,
                'line_num': item.line_num,
            }
            for item in items
        ]
        duplicate_citations.update(
            (item.page_num, item.line_num) for item in items
        )
        duplicate_charges.append({
            'item_name': items[0].item_description,
            'repeated_count': len(items),
            'amount': _money(amount),
            'citations': citations,
        })

    duplicate_charges.sort(
        key=lambda entry: (
            entry['item_name'].lower(),
            entry['citations'][0]['page_num'],
            entry['citations'][0]['line_num'],
        )
    )
    return duplicate_charges, duplicate_citations, _money(duplicate_amount)


@app.route('/')
def home():
    return send_from_directory(frontend_dir, 'index.html')


@app.route('/login.html', methods=['GET', 'POST'])
def login_page():
    if request.method == 'POST':
        if not _validate_csrf():
            return _auth_page('login.html', 'Invalid security token. Please try again.'), 400
        email = _normalized_email(request.form.get('email'))
        password = request.form.get('password', '')
        if not _valid_email(email) or not password:
            return _auth_page(
                'login.html',
                'Enter a valid email address and password.',
            ), 400
        row = _database().execute(
            "SELECT id, full_name, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if row is None or not check_password_hash(row['password_hash'], password):
            return _auth_page(
                'login.html',
                'Email address or password is incorrect.',
            ), 401
        session.clear()
        session.permanent = True
        session['user_id'] = row['id']
        session['user_name'] = row['full_name']
        next_path = request.form.get('next', '/my-complaints')
        if not next_path.startswith('/') or next_path.startswith('//'):
            next_path = '/my-complaints'
        return redirect(next_path)
    return _auth_page('login.html')


@app.route('/register.html', methods=['GET', 'POST'])
def register_page():
    if request.method == 'POST':
        if not _validate_csrf():
            return _auth_page(
                'register.html',
                'Invalid security token. Please try again.',
            ), 400
        full_name = str(request.form.get('full_name', '')).strip()
        email = _normalized_email(request.form.get('email'))
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        if len(full_name) < 2 or len(full_name) > 100:
            return _auth_page(
                'register.html',
                'Full name must be between 2 and 100 characters.',
            ), 400
        if not _valid_email(email):
            return _auth_page(
                'register.html',
                'Enter a valid email address.',
            ), 400
        if len(password) < 8 or len(password) > 128:
            return _auth_page(
                'register.html',
                'Password must be between 8 and 128 characters.',
            ), 400
        if password != confirm_password:
            return _auth_page(
                'register.html',
                'Password and confirm password must match.',
            ), 400

        try:
            cursor = _database().execute(
                """
                INSERT INTO users (full_name, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (full_name, email, generate_password_hash(password)),
            )
            _database().commit()
        except sqlite3.IntegrityError:
            return _auth_page(
                'register.html',
                'An account with this email address already exists.',
            ), 409

        session.clear()
        session.permanent = True
        session['user_id'] = cursor.lastrowid
        session['user_name'] = full_name
        return redirect('/my-complaints')
    return _auth_page('register.html')


@app.route('/logout', methods=['POST'])
def logout():
    if not _validate_csrf():
        return jsonify({'error': 'Invalid security token.'}), 400
    session.clear()
    return redirect('/')


@app.route('/auth/status')
def auth_status():
    user = _current_user()
    return jsonify({
        'logged_in': user is not None,
        'full_name': user['full_name'] if user else None,
        'csrf_token': _csrf_token(),
    })


@app.route('/my-complaints')
def my_complaints():
    user = _current_user()
    if user is None:
        return redirect('/login.html?next=/my-complaints')
    path = os.path.join(frontend_dir, 'my_complaints.html')
    with open(path, 'r', encoding='utf-8') as page_file:
        template = page_file.read()
    complaints = _database().execute(
        """
        SELECT complaint_id, hospital_name, bill_number, created_at, status,
               destination, is_demo
        FROM complaints
        WHERE user_id = ?
        ORDER BY created_at DESC, complaint_id DESC
        """,
        (user['id'],),
    ).fetchall()
    demo_statuses = ['Submitted', 'Under Review', 'Resolved']
    complaint_rows = []
    for row in complaints:
        complaint = dict(row)
        complaint['demo_step'] = (
            demo_statuses.index(complaint['status'])
            if complaint['is_demo'] and complaint['status'] in demo_statuses
            else 0
        )
        complaint_rows.append(complaint)
    return render_template_string(
        template,
        user_name=user['full_name'],
        csrf_token=_csrf_token(),
        complaints=complaint_rows,
        demo_statuses=demo_statuses,
    )


@app.route('/complaints/save', methods=['POST'])
def save_complaint():
    user = _current_user()
    if user is None:
        return jsonify({'error': 'Please log in to save a complaint.'}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Complaint data is required.'}), 400
    if not _validate_json_csrf():
        return jsonify({'error': 'Invalid security token.'}), 400

    hospital_name = str(payload.get('hospital_name', '')).strip()
    bill_number = str(payload.get('bill_number', '')).strip()
    complaint_letter = str(payload.get('complaint_letter', '')).strip()
    if not hospital_name or not bill_number or not complaint_letter:
        return jsonify({
            'error': 'Hospital name, bill number and complaint letter are required.'
        }), 400
    if len(hospital_name) > 200 or len(bill_number) > 100:
        return jsonify({'error': 'Hospital or bill details are too long.'}), 400

    letter_hash = _complaint_letter_hash(complaint_letter)
    complaint_id = f"MR-{uuid.uuid4().hex[:12].upper()}"
    try:
        _database().execute(
            """
            INSERT INTO complaints (
                complaint_id, user_id, hospital_name, bill_number,
                complaint_letter, letter_hash, status
            ) VALUES (?, ?, ?, ?, ?, ?, 'Draft')
            """,
            (
                complaint_id,
                user['id'],
                hospital_name,
                bill_number,
                complaint_letter,
                letter_hash,
            ),
        )
        _database().commit()
    except sqlite3.IntegrityError:
        return jsonify({
            'error': 'This complaint has already been saved.'
        }), 409

    return jsonify({
        'complaint_id': complaint_id,
        'status': 'Draft',
        'message': 'Complaint saved to My Complaints.',
    }), 201


@app.route('/complaints/submit-demo', methods=['POST'])
def submit_demo_complaint():
    """Persist a local-only demo submission; no external service is contacted."""
    user = _current_user()
    if user is None:
        return jsonify({'error': 'Please log in to submit a demo complaint.'}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Complaint data is required.'}), 400
    if not _validate_json_csrf():
        return jsonify({'error': 'Invalid security token.'}), 400

    hospital_name = str(payload.get('hospital_name', '')).strip()
    bill_number = str(payload.get('bill_number', '')).strip()
    complaint_letter = str(payload.get('complaint_letter', '')).strip()
    destination = str(payload.get('destination', '')).strip()
    allowed_destinations = {
        'Hospital Billing Department',
        'NPPA',
        'National Consumer Helpline',
    }
    if not hospital_name or not bill_number or not complaint_letter:
        return jsonify({
            'error': 'Hospital name, bill number and complaint letter are required.'
        }), 400
    if destination not in allowed_destinations:
        return jsonify({'error': 'Choose a valid demo destination.'}), 400
    if len(hospital_name) > 200 or len(bill_number) > 100:
        return jsonify({'error': 'Hospital or bill details are too long.'}), 400
    if len(complaint_letter) > 100000:
        return jsonify({'error': 'The complaint letter is too long.'}), 400

    database = _database()
    letter_hash = _complaint_letter_hash(complaint_letter)
    existing = database.execute(
        """
        SELECT complaint_id, is_demo, status, destination
        FROM complaints
        WHERE user_id = ? AND letter_hash = ?
        """,
        (user['id'], letter_hash),
    ).fetchone()
    if existing is not None and existing['is_demo']:
        return jsonify({
            'complaint_id': existing['complaint_id'],
            'status': existing['status'],
            'destination': existing['destination'],
            'demo_mode': True,
            'message': 'This complaint is already in Demo Mode.',
        }), 200

    complaint_id = f"MR-DEMO-{uuid.uuid4().hex[:12].upper()}"
    try:
        if existing is not None:
            database.execute(
                """
                UPDATE complaints
                SET complaint_id = ?, hospital_name = ?, bill_number = ?,
                    complaint_letter = ?, destination = ?, is_demo = 1,
                    status = 'Submitted'
                WHERE complaint_id = ? AND user_id = ?
                """,
                (
                    complaint_id, hospital_name, bill_number, complaint_letter,
                    destination, existing['complaint_id'], user['id'],
                ),
            )
        else:
            database.execute(
                """
                INSERT INTO complaints (
                    complaint_id, user_id, hospital_name, bill_number,
                    complaint_letter, letter_hash, status, destination, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, 'Submitted', ?, 1)
                """,
                (
                    complaint_id, user['id'], hospital_name, bill_number,
                    complaint_letter, letter_hash, destination,
                ),
            )
        database.commit()
    except sqlite3.IntegrityError:
        database.rollback()
        return jsonify({
            'error': 'This complaint could not be submitted in Demo Mode. Refresh and try again.'
        }), 409

    return jsonify({
        'complaint_id': complaint_id,
        'status': 'Submitted',
        'destination': destination,
        'demo_mode': True,
        'message': 'Demo complaint submitted locally. No complaint was sent.',
    }), 201


@app.route('/complaints/<complaint_id>/demo-status', methods=['POST'])
def advance_demo_complaint_status(complaint_id):
    user = _current_user()
    if user is None:
        return jsonify({'error': 'Please log in to update demo status.'}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Status request data is required.'}), 400
    if not _validate_json_csrf():
        return jsonify({'error': 'Invalid security token.'}), 400

    database = _database()
    complaint = database.execute(
        """
        SELECT status, is_demo
        FROM complaints
        WHERE complaint_id = ? AND user_id = ?
        """,
        (complaint_id, user['id']),
    ).fetchone()
    if complaint is None:
        return jsonify({'error': 'Complaint not found.'}), 404
    if not complaint['is_demo']:
        return jsonify({'error': 'Status simulation is only available for Demo Mode complaints.'}), 400

    statuses = ['Submitted', 'Under Review', 'Resolved']
    current_status = complaint['status']
    current_step = statuses.index(current_status) if current_status in statuses else 0
    next_status = statuses[min(current_step + 1, len(statuses) - 1)]
    if next_status != current_status:
        database.execute(
            """
            UPDATE complaints
            SET status = ?
            WHERE complaint_id = ? AND user_id = ? AND is_demo = 1
            """,
            (next_status, complaint_id, user['id']),
        )
        database.commit()
    return jsonify({
        'complaint_id': complaint_id,
        'status': next_status,
        'demo_mode': True,
        'message': (
            'Demo status advanced locally.'
            if next_status != current_status
            else 'The demo complaint is already resolved.'
        ),
    }), 200


@app.route('/complaints/<complaint_id>')
def view_complaint(complaint_id):
    user = _current_user()
    if user is None:
        return redirect('/login.html?next=/my-complaints')
    row = _database().execute(
        """
        SELECT complaint_id, hospital_name, bill_number,
               complaint_letter, created_at, status
        FROM complaints
        WHERE complaint_id = ? AND user_id = ?
        """,
        (complaint_id, user['id']),
    ).fetchone()
    if row is None:
        return "Complaint not found.", 404
    path = os.path.join(frontend_dir, 'complaint_view.html')
    with open(path, 'r', encoding='utf-8') as page_file:
        template = page_file.read()
    return render_template_string(
        template,
        complaint=dict(row),
        user_name=user['full_name'],
        csrf_token=_csrf_token(),
    )


@app.route('/complaints/<complaint_id>/pdf')
def complaint_download(complaint_id):
    user = _current_user()
    if user is None:
        return redirect('/login.html?next=/my-complaints')
    row = _database().execute(
        """
        SELECT hospital_name, bill_number, complaint_letter
        FROM complaints
        WHERE complaint_id = ? AND user_id = ?
        """,
        (complaint_id, user['id']),
    ).fetchone()
    if row is None:
        return "Complaint not found.", 404
    pdf_bytes = generate_saved_complaint_pdf(
        row['complaint_letter'],
        row['hospital_name'],
        row['bill_number'],
    )
    return send_file(
        BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"{complaint_id}_Complaint.pdf",
    )


@app.route('/upload.html')
def upload_page():
    return send_from_directory(frontend_dir, 'upload.html')


@app.route('/results.html')
def results_page():
    return send_from_directory(frontend_dir, 'results.html')


@app.route('/style.css')
def style_file():
    return send_from_directory(frontend_dir, 'style.css')


@app.route('/script.js')
def script_file():
    return send_from_directory(frontend_dir, 'script.js')


@app.route('/audit', methods=['POST'])
def audit():
    bill_path = None

    try:
        bill_file = request.files.get('bill')
        if bill_file is None:
            return jsonify({'error': 'Missing required file: bill'}), 400

        if len(request.files) != 1:
            return jsonify({'error': 'Upload only one hospital bill'}), 400

        allowed_extensions = {'.pdf', '.jpg', '.jpeg', '.png'}
        allowed_mime_types = {
            'application/pdf',
            'image/jpeg',
            'image/png',
            'application/octet-stream',
        }
        extension = os.path.splitext(bill_file.filename or '')[1].lower()

        if extension not in allowed_extensions:
            return jsonify({
                'error': 'Unsupported file type. Upload a PDF, JPG, JPEG or PNG.'
            }), 400
        if bill_file.mimetype not in allowed_mime_types:
            return jsonify({
                'error': 'Unsupported file type. Upload a PDF, JPG, JPEG or PNG.'
            }), 400

        max_file_size = 20 * 1024 * 1024
        bill_file.seek(0, os.SEEK_END)
        file_size = bill_file.tell()
        bill_file.seek(0)
        if file_size > max_file_size:
            return jsonify({
                'error': 'Hospital bill exceeds the 20 MB size limit.'
            }), 400
        if file_size == 0:
            return jsonify({'error': 'The uploaded hospital bill is empty.'}), 400

        with tempfile.NamedTemporaryFile(
            suffix=extension, delete=False
        ) as bill_file_obj:
            bill_file.save(bill_file_obj.name)
            bill_path = bill_file_obj.name

        bill_data = BillExtractor().extract(bill_path)
        total_verification = _bill_total_verification(bill_data)
        duplicate_charges, duplicate_citations, duplicate_amount = (
            _duplicate_charges(bill_data)
        )
        medicine_price_rows, confirmed_medicine_overcharge = (
            _medicine_price_verification(bill_data)
        )
        cghs_price_rows = _cghs_price_comparison(bill_data)

        result = {
            'patient_name': bill_data.patient_name,
            'bill_no': bill_data.bill_no,
            'bill_date': bill_data.bill_date,
            'items': [
                {
                    'item_description': item.item_description,
                    'category': item.category,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price,
                    'total_price': item.total_price,
                    'page_num': item.page_num,
                    'line_num': item.line_num,
                    'possible_duplicate': (
                        item.page_num,
                        item.line_num,
                    ) in duplicate_citations,
                }
                for item in bill_data.extracted_items
            ],
            'total_billed_amount': bill_data.total_billed_amount,
            'extracted_items_count': len(bill_data.extracted_items),
            **total_verification,
            'duplicate_charges': duplicate_charges,
            'duplicate_amount': duplicate_amount,
            'medicine_price_verification': medicine_price_rows,
            'cghs_price_comparison': cghs_price_rows,
            'medicine_price_confirmed_overcharge_total': _money_text(confirmed_medicine_overcharge),
            'bill_tax_basis': bill_data.tax_basis,
            'bill_gst_rate_percent': bill_data.gst_rate_percent,
            'nppa_notification_reference': NPPA_2026_NOTIFICATION_REFERENCE,
            'nppa_notification_url': NPPA_2026_NOTIFICATION_URL,
            'nppa_effective_from': '2026-04-01',
            'nppa_price_tax_basis': 'Ceiling prices exclude applicable GST.',
        }

        return jsonify(result)

    except (ValueError, ImportError, RuntimeError, OSError) as error:
        return jsonify({'error': str(error)}), 400
    except Exception as error:
        return jsonify({'error': f'Extraction failed: {error}'}), 500

    finally:
        if bill_path and os.path.exists(bill_path):
            os.unlink(bill_path)


@app.route('/complaint-preview', methods=['POST'])
def complaint_preview():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Complaint details are required.'}), 400

    details = payload.get('details')
    audit_result = payload.get('audit_result')
    if not isinstance(details, dict) or not isinstance(audit_result, dict):
        return jsonify({
            'error': 'Complaint details and audit results are required.'
        }), 400

    try:
        letter_text = generate_complaint_text(details, audit_result)
        return jsonify({'letter_text': letter_text})
    except (ValueError, TypeError) as error:
        return jsonify({'error': str(error)}), 400
    except Exception as error:
        return jsonify({'error': f'Complaint preview failed: {error}'}), 500


@app.route('/complaint/pdf', methods=['POST'])
def complaint_pdf():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Complaint details are required.'}), 400

    details = payload.get('details')
    audit_result = payload.get('audit_result')
    if not isinstance(details, dict) or not isinstance(audit_result, dict):
        return jsonify({
            'error': 'Complaint details and audit results are required.'
        }), 400

    try:
        pdf_bytes = generate_complaint_pdf(details, audit_result)
        return send_file(
            BytesIO(pdf_bytes),
            mimetype='application/pdf',
            as_attachment=True,
            download_name='MediRights_Complaint_Letter.pdf',
        )
    except (ValueError, TypeError) as error:
        return jsonify({'error': str(error)}), 400
    except Exception as error:
        return jsonify({'error': f'Complaint PDF failed: {error}'}), 500


@app.route('/audit-report/pdf', methods=['POST'])
def audit_report_pdf():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Audit report details are required.'}), 400

    details = payload.get('details')
    audit_result = payload.get('audit_result')
    if not isinstance(details, dict) or not isinstance(audit_result, dict):
        return jsonify({
            'error': 'Audit report details and results are required.'
        }), 400

    try:
        pdf_bytes = generate_audit_report_pdf(details, audit_result)
        return send_file(
            BytesIO(pdf_bytes),
            mimetype='application/pdf',
            as_attachment=True,
            download_name='MediRights_Audit_Report.pdf',
        )
    except (ValueError, TypeError) as error:
        return jsonify({'error': str(error)}), 400
    except Exception as error:
        return jsonify({'error': f'Audit report PDF failed: {error}'}), 500


@app.errorhandler(404)
def complaint_not_found(error):
    if request.path.startswith('/complaint'):
        return jsonify({'error': 'Complaint endpoint not found.'}), 404
    return error


@app.errorhandler(405)
def complaint_method_not_allowed(error):
    if request.path.startswith('/complaint'):
        return jsonify({'error': 'Complaint endpoint method not allowed.'}), 405
    return error


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', '5001')), debug=False)