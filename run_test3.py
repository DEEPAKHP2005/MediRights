from price_caps_db import PriceCapMatcher


items = [
    {"line": 1, "desc": "Paracetamol 650mg Tab", "qty": 10, "rate": 2.10, "total": 21.00},
    {"line": 2, "desc": "Ceftriaxone 1g Inj", "qty": 3, "rate": 58.50, "total": 175.50},
    {"line": 3, "desc": "Pantoprazole 40mg Tab", "qty": 5, "rate": 8.40, "total": 42.00},
    {"line": 4, "desc": "Normal Saline 500ml", "qty": 2, "rate": 35.00, "total": 70.00},
    {"line": 5, "desc": "Blood Test CBC", "qty": 1, "rate": 135.00, "total": 135.00},
    {"line": 6, "desc": "ECG Test", "qty": 1, "rate": 300.00, "total": 300.00},
    {"line": 7, "desc": "Neonatal ICU Bed 1 day", "qty": 1, "rate": 2600.00, "total": 2600.00},
    {"line": 8, "desc": "Normal Ward 1 day", "qty": 1, "rate": 1000.00, "total": 1000.00},
    {"line": 9, "desc": "Consultation Fee", "qty": 1, "rate": 500.00, "total": 500.00},
]

discharge_items = [
    "Paracetamol 650mg Tab",
    "Ceftriaxone 1g Inj",
    "Pantoprazole 40mg Tab",
    "Normal Saline 500ml",
    "CBC",
    "ECG",
]


def normalize(text):
    return " ".join(text.lower().replace("-", " ").split())


def in_discharge(description):
    normalized_description = normalize(description)
    return any(
        normalize(discharge_item) in normalized_description
        or normalized_description in normalize(discharge_item)
        for discharge_item in discharge_items
    )


matcher = PriceCapMatcher()
total_bill = 0
total_over = 0
phantom_over = 0

for it in items:
    match = matcher.match(it["desc"])
    if match:
        diff = it["rate"] - match["ceiling_price"]
        if diff > 0:
            over = diff * it["qty"]
            total_over += over
            print(f"OVERCHARGE: {it['desc']} → ₹{over:.2f}")

    if not in_discharge(it["desc"]):
        phantom_over += it["total"]
        total_over += it["total"]
        print(f"PHANTOM: {it['desc']} → ₹{it['total']:.2f}")

    total_bill += it["total"]

print(f"Phantom charges (not in discharge): ₹{phantom_over:.2f}")
print(f"Total billed: ₹{total_bill}\nTotal recovered amount: ₹{total_over:.2f}")
