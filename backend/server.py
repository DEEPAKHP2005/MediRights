import sys
import os
import re
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, request, jsonify, send_from_directory
import tempfile
from bill_extractor import BillExtractor

app = Flask(__name__)

frontend_dir = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'frontend'
)

CENT = Decimal("0.01")


def _decimal(value):
    return Decimal(str(value))


def _money(value):
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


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

        amount = sum(
            (_decimal(item.total_price) for item in items),
            Decimal("0"),
        )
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
        }

        return jsonify(result)

    except (ValueError, ImportError, RuntimeError, OSError) as error:
        return jsonify({'error': str(error)}), 400
    except Exception as error:
        return jsonify({'error': f'Extraction failed: {error}'}), 500

    finally:
        if bill_path and os.path.exists(bill_path):
            os.unlink(bill_path)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)