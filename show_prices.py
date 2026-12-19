"""Display uploaded-bill medicine rates against NPPA ceiling prices."""

from price_caps_db import PriceCapMatcher


bill_medicines = [
    ("Paracetamol 650mg Tab", 2.10),
    ("Ceftriaxone 1g Inj", 58.50),
    ("Pantoprazole 40mg Tab", 8.40),
    ("Normal Saline 500ml", 35.00),
]


def unit_label(dosage_form):
    labels = {
        "Tablet": "tab",
        "Capsule": "cap",
        "Injection": "inj",
        "Infusion": "unit",
    }
    return labels.get(dosage_form, "unit")


matcher = PriceCapMatcher()

# Query the full NPPA medicine table once, as requested.
all_medicines = matcher.query_medicines()

for bill_description, bill_rate in bill_medicines:
    match = matcher.match(bill_description)
    if match is None:
        print(f"Medicine: {bill_description}")
        print("NPPA Price: Not found")
        print(f"Your bill showed: ₹{bill_rate:.2f} per unit")
        print("Overcharge: Not available")
        print()
        continue

    ceiling_price = match["ceiling_price_inr"]
    overcharge = max(0.0, bill_rate - ceiling_price)
    label = unit_label(match["dosage_form"])

    print(f"Medicine: {bill_description}")
    print(f"NPPA Price: ₹{ceiling_price:.2f} per {label}")
    print(f"Your bill showed: ₹{bill_rate:.2f} per {label}")
    print(f"Overcharge: ₹{overcharge:.2f} per {label}")
    print()

matcher.close()
