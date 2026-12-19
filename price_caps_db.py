"""SQLite-backed Indian healthcare price-cap data and fuzzy matcher."""

from __future__ import annotations

import sqlite3
import re
import csv
import json
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from rapidfuzz import fuzz


# NPPA_MEDICINES = (
#     (1, "Dolo (Paracetamol)", "Paracetamol", "Tablet", "650mg", 2.10, "NPPA Ceiling Price Schedule 2024"),
#     (2, "Paracetamol", "Paracetamol", "Tablet", "500mg", 1.60, "NPPA Ceiling Price Schedule 2024"),
#     (3, "Amoxicillin + Clavulanate", "Amoxicillin + Clavulanic Acid", "Tablet", "625mg", 26.40, "NPPA Ceiling Price Schedule 2024"),
#     (4, "Ceftriaxone", "Ceftriaxone", "Injection", "1g", 58.50, "NPPA Ceiling Price Schedule 2024"),
#     (5, "Meropenem", "Meropenem", "Injection", "1g", 950.00, "NPPA Ceiling Price Schedule 2024"),
#     (6, "Pantoprazole", "Pantoprazole", "Tablet", "40mg", 8.40, "NPPA Ceiling Price Schedule 2024"),
#     (7, "Atorvastatin", "Atorvastatin", "Tablet", "10mg", 7.50, "NPPA Ceiling Price Schedule 2024"),
#     (8, "Metformin", "Metformin", "Tablet", "500mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
#     (9, "Amlodipine", "Amlodipine", "Tablet", "5mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
#     (10, "Telmisartan", "Telmisartan", "Tablet", "40mg", 6.80, "NPPA Ceiling Price Schedule 2024"),
#     (11, "Losartan", "Losartan", "Tablet", "50mg", 5.50, "NPPA Ceiling Price Schedule 2024"),
#     (12, "Azithromycin", "Azithromycin", "Tablet", "500mg", 14.70, "NPPA Ceiling Price Schedule 2024"),
#     (13, "Ciprofloxacin", "Ciprofloxacin", "Tablet", "500mg", 5.00, "NPPA Ceiling Price Schedule 2024"),
#     (14, "Diclofenac", "Diclofenac Sodium", "Tablet", "50mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
#     (15, "Ibuprofen", "Ibuprofen", "Tablet", "400mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
#     (16, "Cetirizine", "Cetirizine", "Tablet", "10mg", 1.80, "NPPA Ceiling Price Schedule 2024"),
#     (17, "Levocetirizine", "Levocetirizine", "Tablet", "5mg", 2.50, "NPPA Ceiling Price Schedule 2024"),
#     (18, "Omeprazole", "Omeprazole", "Capsule", "20mg", 4.50, "NPPA Ceiling Price Schedule 2024"),
#     (19, "Ranitidine", "Ranitidine", "Tablet", "150mg", 2.40, "NPPA Ceiling Price Schedule 2024"),
#     (20, "Furosemide", "Furosemide", "Tablet", "40mg", 1.50, "NPPA Ceiling Price Schedule 2024"),
#     (21, "Spironolactone", "Spironolactone", "Tablet", "25mg", 3.20, "NPPA Ceiling Price Schedule 2024"),
#     (22, "Aspirin", "Acetylsalicylic Acid", "Tablet", "75mg", 1.20, "NPPA Ceiling Price Schedule 2024"),
#     (23, "Clopidogrel", "Clopidogrel", "Tablet", "75mg", 10.50, "NPPA Ceiling Price Schedule 2024"),
#     (24, "Enalapril", "Enalapril", "Tablet", "5mg", 3.10, "NPPA Ceiling Price Schedule 2024"),
#     (25, "Glimepiride", "Glimepiride", "Tablet", "1mg", 1.40, "NPPA Ceiling Price Schedule 2024"),
#     (26, "Human Mixtard 30/70", "Human Insulin 30/70", "Injection", "100IU/ml", 380.00, "NPPA Ceiling Price Schedule 2024"),
#     (27, "Normal Saline", "Sodium Chloride", "Infusion", "500ml", 35.00, "NPPA Ceiling Price Schedule 2024"),
#     (28, "Ringer Lactate", "Compound Sodium Lactate", "Infusion", "500ml", 42.00, "NPPA Ceiling Price Schedule 2024"),
#     (29, "Heparin", "Heparin Sodium", "Injection", "5000IU/ml", 120.00, "NPPA Ceiling Price Schedule 2024"),
#     (30, "Coronary Drug Eluting Stent", "Drug Eluting Coronary Stent", "Medical Device", "1 unit", 34128.00, "NPPA Ceiling Price Schedule 2024"),
# )
# MediRights medicine reference data. This block uses the existing seven-column SQLite layout.
# The first 30 sample rows are kept for compatibility checks only. Never use them to confirm a charge.
# LEGACY_NPPA_MEDICINES = (
#     (1, "Dolo (Paracetamol)", "Paracetamol", "Tablet", "650mg", 2.10, "NPPA Ceiling Price Schedule 2024"),
#     (2, "Paracetamol", "Paracetamol", "Tablet", "500mg", 1.60, "NPPA Ceiling Price Schedule 2024"),
#     (3, "Amoxicillin + Clavulanate", "Amoxicillin + Clavulanic Acid", "Tablet", "625mg", 26.40, "NPPA Ceiling Price Schedule 2024"),
#     (4, "Ceftriaxone", "Ceftriaxone", "Injection", "1g", 58.50, "NPPA Ceiling Price Schedule 2024"),
#     (5, "Meropenem", "Meropenem", "Injection", "1g", 950.00, "NPPA Ceiling Price Schedule 2024"),
#     (6, "Pantoprazole", "Pantoprazole", "Tablet", "40mg", 8.40, "NPPA Ceiling Price Schedule 2024"),
#     (7, "Atorvastatin", "Atorvastatin", "Tablet", "10mg", 7.50, "NPPA Ceiling Price Schedule 2024"),
#     (8, "Metformin", "Metformin", "Tablet", "500mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
#     (9, "Amlodipine", "Amlodipine", "Tablet", "5mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
#     (10, "Telmisartan", "Telmisartan", "Tablet", "40mg", 6.80, "NPPA Ceiling Price Schedule 2024"),
#     (11, "Losartan", "Losartan", "Tablet", "50mg", 5.50, "NPPA Ceiling Price Schedule 2024"),
#     (12, "Azithromycin", "Azithromycin", "Tablet", "500mg", 14.70, "NPPA Ceiling Price Schedule 2024"),
#     (13, "Ciprofloxacin", "Ciprofloxacin", "Tablet", "500mg", 5.00, "NPPA Ceiling Price Schedule 2024"),
#     (14, "Diclofenac", "Diclofenac Sodium", "Tablet", "50mg", 2.20, "NPPA Ceiling Price Schedule 2024"),
#     (15, "Ibuprofen", "Ibuprofen", "Tablet", "400mg", 2.00, "NPPA Ceiling Price Schedule 2024"),
#     (16, "Cetirizine", "Cetirizine", "Tablet", "10mg", 1.80, "NPPA Ceiling Price Schedule 2024"),
#     (17, "Levocetirizine", "Levocetirizine", "Tablet", "5mg", 2.50, "NPPA Ceiling Price Schedule 2024"),
#     (18, "Omeprazole", "Omeprazole", "Capsule", "20mg", 4.50, "NPPA Ceiling Price Schedule 2024"),
#     (19, "Ranitidine", "Ranitidine", "Tablet", "150mg", 2.40, "NPPA Ceiling Price Schedule 2024"),
#     (20, "Furosemide", "Furosemide", "Tablet", "40mg", 1.50, "NPPA Ceiling Price Schedule 2024"),
#     (21, "Spironolactone", "Spironolactone", "Tablet", "25mg", 3.20, "NPPA Ceiling Price Schedule 2024"),
#     (22, "Aspirin", "Acetylsalicylic Acid", "Tablet", "75mg", 1.20, "NPPA Ceiling Price Schedule 2024"),
#     (23, "Clopidogrel", "Clopidogrel", "Tablet", "75mg", 10.50, "NPPA Ceiling Price Schedule 2024"),
#     (24, "Enalapril", "Enalapril", "Tablet", "5mg", 3.10, "NPPA Ceiling Price Schedule 2024"),
#     (25, "Glimepiride", "Glimepiride", "Tablet", "1mg", 1.40, "NPPA Ceiling Price Schedule 2024"),
#     (26, "Human Mixtard 30/70", "Human Insulin 30/70", "Injection", "100IU/ml", 380.00, "NPPA Ceiling Price Schedule 2024"),
#     (27, "Normal Saline", "Sodium Chloride", "Infusion", "500ml", 35.00, "NPPA Ceiling Price Schedule 2024"),
#     (28, "Ringer Lactate", "Compound Sodium Lactate", "Infusion", "500ml", 42.00, "NPPA Ceiling Price Schedule 2024"),
#     (29, "Heparin", "Heparin Sodium", "Injection", "5000IU/ml", 120.00, "NPPA Ceiling Price Schedule 2024"),
#     (30, "Coronary Drug Eluting Stent", "Drug Eluting Coronary Stent", "Medical Device", "1 unit", 34128.00, "NPPA Ceiling Price Schedule 2024"),
# )

# Selected prices in the April 2026 order. Recheck later revisions, tax and units before use.
# Source: https://nppa.gov.in/storage/uploads/tender/0fd8be342c35d5a46a13b281cadc5e4f.pdf
# Fields: id, display name, generic name, form, strength, ceiling (INR), order and unit.
# The order reference identifies the Gazette row. Local IDs 31 through 430 are separate.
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
    (31, "Abacavir", "Abacavir", "Tablet", "300mg", 49.76, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 7, p. 31 | per tablet | excl. GST"),
    (32, "Acetazolamide", "Acetazolamide", "Capsule", "250mg", 5.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 10, p. 31 | per capsule | excl. GST"),
    (33, "Acetazolamide", "Acetazolamide", "Tablet", "250mg", 4.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 9, p. 31 | per tablet | excl. GST"),
    (34, "Acetylsalicylic acid", "Acetylsalicylic acid", "Enteric Coated Tablet", "75mg", 0.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 11, p. 31 | per tablet | excl. GST"),
    (35, "Actinomycin D", "Actinomycin D", "Powder For Injection", "0.5mg", 338.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 14, p. 31 | per vial | excl. GST"),
    (36, "Acyclovir", "Acyclovir", "Powder For Injection", "250mg", 436.64, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 17, p. 31 | per vial | excl. GST"),
    (37, "Acyclovir", "Acyclovir", "Powder For Injection", "500mg", 541.14, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 18, p. 31 | per vial | excl. GST"),
    (38, "Acyclovir", "Acyclovir", "Tablet", "200mg", 7.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 16, p. 31 | per tablet | excl. GST"),
    (39, "Acyclovir", "Acyclovir", "Tablet", "400mg", 13.99, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 15, p. 31 | per tablet | excl. GST"),
    (40, "Acyclovir", "Acyclovir", "Tablet", "800mg", 38.57, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 19, p. 31 | per tablet | excl. GST"),
    (41, "Albendazole", "Albendazole", "Chewable Tablet", "400mg", 8.32, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 26, p. 31 | per tablet | excl. GST"),
    (42, "Albendazole", "Albendazole", "Tablet", "400mg", 7.21, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 25, p. 31 | per tablet | excl. GST"),
    (43, "Allopurinol", "Allopurinol", "Tablet", "100mg", 1.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 28, p. 31 | per tablet | excl. GST"),
    (44, "Allopurinol", "Allopurinol", "Tablet", "300mg", 5.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 27, p. 31 | per tablet | excl. GST"),
    (45, "Amiodarone", "Amiodarone", "Tablet", "100mg", 6.29, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 32, p. 31 | per tablet | excl. GST"),
    (46, "Amiodarone", "Amiodarone", "Tablet", "200mg", 11.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 31, p. 31 | per tablet | excl. GST"),
    (47, "Amitriptyline", "Amitriptyline", "Tablet", "10mg", 2.45, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 37, p. 32 | per tablet | excl. GST"),
    (48, "Amitriptyline", "Amitriptyline", "Tablet", "25mg", 2.55, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 36, p. 32 | per tablet | excl. GST"),
    (49, "Amitriptyline", "Amitriptyline", "Tablet", "50mg", 6.13, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 34, p. 32 | per tablet | excl. GST"),
    (50, "Amitriptyline", "Amitriptyline", "Tablet", "75mg", 5.58, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 35, p. 32 | per tablet | excl. GST"),
    (51, "Amlodipine", "Amlodipine", "Tablet", "2.5mg", 1.83, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 38, p. 32 | per tablet | excl. GST"),
    (52, "Amlodipine", "Amlodipine", "Tablet", "5mg", 2.56, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 39, p. 32 | per tablet | excl. GST"),
    (53, "Amlodipine", "Amlodipine", "Tablet", "10mg", 5.58, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 40, p. 32 | per tablet | excl. GST"),
    (54, "Amoxicillin", "Amoxicillin", "Capsule", "250mg", 2.50, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 41, p. 32 | per capsule | excl. GST"),
    (55, "Amoxicillin", "Amoxicillin", "Capsule", "500mg", 7.54, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 42, p. 32 | per capsule | excl. GST"),
    (56, "Amoxicillin", "Amoxicillin", "Powder For Injection", "250mg", 25.38, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 44, p. 32 | per vial | excl. GST"),
    (57, "Amoxicillin", "Amoxicillin", "Powder For Injection", "500mg", 55.96, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 45, p. 32 | per vial | excl. GST"),
    (58, "Ampicillin", "Ampicillin", "Powder For Injection", "1g", 25.51, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 56, p. 32 | per vial | excl. GST"),
    (59, "Ampicillin", "Ampicillin", "Powder For Injection", "500mg", 14.59, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 55, p. 32 | per vial | excl. GST"),
    (60, "Artesunate", "Artesunate", "Powder For Injection", "60mg", 250.61, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 66, p. 32 | per vial | excl. GST"),
    (61, "Artesunate", "Artesunate", "Powder For Injection", "120mg", 465.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 67, p. 32 | per vial | excl. GST"),
    (62, "Atorvastatin", "Atorvastatin", "Tablet", "10mg", 5.09, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 75, p. 33 | per tablet | excl. GST"),
    (63, "Atorvastatin", "Atorvastatin", "Tablet", "20mg", 12.86, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 73, p. 33 | per tablet | excl. GST"),
    (64, "Atorvastatin", "Atorvastatin", "Tablet", "40mg", 19.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 72, p. 33 | per tablet | excl. GST"),
    (65, "Atorvastatin", "Atorvastatin", "Tablet", "80mg", 41.56, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 74, p. 33 | per tablet | excl. GST"),
    (66, "Azathioprine", "Azathioprine", "Tablet", "50mg", 11.53, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 80, p. 33 | per tablet | excl. GST"),
    (67, "Azithromycin", "Azithromycin", "Capsule", "250mg", 10.87, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 85, p. 33 | per capsule | excl. GST"),
    (68, "Azithromycin", "Azithromycin", "Capsule", "500mg", 19.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 87, p. 33 | per capsule | excl. GST"),
    (69, "Azithromycin", "Azithromycin", "Powder For Injection", "500mg", 209.63, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 82, p. 33 | per vial | excl. GST"),
    (70, "Azithromycin", "Azithromycin", "Tablet", "250mg", 11.95, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 88, p. 33 | per tablet | excl. GST"),
    (71, "Azithromycin", "Azithromycin", "Tablet", "500mg", 24.14, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 83, p. 33 | per tablet | excl. GST"),
    (72, "Azithromycin", "Azithromycin", "Tablet", "1000mg", 59.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 86, p. 33 | per tablet | excl. GST"),
    (73, "Baclofen", "Baclofen", "Tablet", "5mg", 6.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 91, p. 33 | per tablet | excl. GST"),
    (74, "Baclofen", "Baclofen", "Tablet", "10mg", 12.19, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 90, p. 33 | per tablet | excl. GST"),
    (75, "Baclofen", "Baclofen", "Tablet", "20mg", 16.67, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 89, p. 33 | per tablet | excl. GST"),
    (76, "Bicalutamide", "Bicalutamide", "Tablet", "50mg", 44.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 104, p. 33 | per tablet | excl. GST"),
    (77, "Bisacodyl", "Bisacodyl", "Tablet", "5mg", 1.20, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 105, p. 33 | per tablet | excl. GST"),
    (78, "Bortezomib", "Bortezomib", "Powder For Injection", "2mg", 5386.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 108, p. 33 | per vial | excl. GST"),
    (79, "Calcium folinate", "Calcium folinate", "Tablet", "15mg", 48.68, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 130, p. 34 | per tablet | excl. GST"),
    (80, "Capecitabine", "Capecitabine", "Tablet", "500mg", 115.43, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 131, p. 34 | per tablet | excl. GST"),
    (81, "Carbamazepine", "Carbamazepine", "Modified Release Tablet", "200mg", 2.46, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 132, p. 34 | per tablet | excl. GST"),
    (82, "Carbamazepine", "Carbamazepine", "Modified Release Tablet", "400mg", 4.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 133, p. 34 | per tablet | excl. GST"),
    (83, "Carbamazepine", "Carbamazepine", "Tablet", "100mg", 1.10, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 137, p. 34 | per tablet | excl. GST"),
    (84, "Carbamazepine", "Carbamazepine", "Tablet", "200mg", 1.61, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 135, p. 34 | per tablet | excl. GST"),
    (85, "Carbamazepine", "Carbamazepine", "Tablet", "400mg", 3.63, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 134, p. 34 | per tablet | excl. GST"),
    (86, "Carbimazole", "Carbimazole", "Tablet", "5mg", 2.24, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 139, p. 34 | per tablet | excl. GST"),
    (87, "Carbimazole", "Carbimazole", "Tablet", "10mg", 4.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 138, p. 34 | per tablet | excl. GST"),
    (88, "Carbimazole", "Carbimazole", "Tablet", "20mg", 14.20, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 140, p. 34 | per tablet | excl. GST"),
    (89, "Cefadroxil", "Cefadroxil", "Tablet", "500mg", 6.87, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 144, p. 34 | per tablet | excl. GST"),
    (90, "Cefixime", "Cefixime", "Capsule", "200mg", 15.04, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 150, p. 35 | per capsule | excl. GST"),
    (91, "Cefixime", "Cefixime", "Tablet", "200mg", 10.01, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 147, p. 34 | per tablet | excl. GST"),
    (92, "Cefixime", "Cefixime", "Tablet", "400mg", 22.63, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 146, p. 34 | per tablet | excl. GST"),
    (93, "Cefotaxime", "Cefotaxime", "Powder For Injection", "250mg", 18.15, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 151, p. 35 | per vial | excl. GST"),
    (94, "Cefotaxime", "Cefotaxime", "Powder For Injection", "500mg", 24.96, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 152, p. 35 | per vial | excl. GST"),
    (95, "Cefotaxime", "Cefotaxime", "Powder For Injection", "1000mg", 40.92, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 153, p. 35 | per vial | excl. GST"),
    (96, "Ceftazidime", "Ceftazidime", "Powder For Injection", "250mg", 80.97, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 155, p. 35 | per vial | excl. GST"),
    (97, "Ceftazidime", "Ceftazidime", "Powder For Injection", "1000mg", 232.47, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 154, p. 35 | per vial | excl. GST"),
    (98, "Ceftriaxone", "Ceftriaxone", "Powder For Injection", "250mg", 29.02, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 157, p. 35 | per vial | excl. GST"),
    (99, "Ceftriaxone", "Ceftriaxone", "Powder For Injection", "500mg", 51.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 156, p. 35 | per vial | excl. GST"),
    (100, "Ceftriaxone", "Ceftriaxone", "Powder For Injection", "1000mg", 63.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 158, p. 35 | per vial | excl. GST"),
    (101, "Ceftriaxone", "Ceftriaxone", "Powder For Injection", "2000mg", 141.43, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 159, p. 35 | per vial | excl. GST"),
    (102, "Cefuroxime", "Cefuroxime", "Injection", "1500mg", 346.90, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 162, p. 35 | per vial | excl. GST"),
    (103, "Cefuroxime", "Cefuroxime", "Tablet", "500mg", 52.67, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 161, p. 35 | per tablet | excl. GST"),
    (104, "Cetirizine", "Cetirizine", "Tablet", "10mg", 1.92, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 163, p. 35 | per tablet | excl. GST"),
    (105, "Chlorambucil", "Chlorambucil", "Tablet", "2mg", 31.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 165, p. 35 | per tablet | excl. GST"),
    (106, "Chlorambucil", "Chlorambucil", "Tablet", "5mg", 79.06, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 166, p. 35 | per tablet | excl. GST"),
    (107, "Chloroquine", "Chloroquine", "Tablet", "150mg", 1.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 167, p. 35 | per tablet | excl. GST"),
    (108, "Cholecalciferol", "Cholecalciferol", "Capsule", "1000IU", 5.01, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 173, p. 35 | per capsule | excl. GST"),
    (109, "Cholecalciferol", "Cholecalciferol", "Capsule", "60000IU", 31.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 172, p. 35 | per capsule | excl. GST"),
    (110, "Cholecalciferol", "Cholecalciferol", "Tablet", "1000IU", 4.42, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 169, p. 35 | per tablet | excl. GST"),
    (111, "Cholecalciferol", "Cholecalciferol", "Tablet", "60000IU", 23.04, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 171, p. 35 | per tablet | excl. GST"),
    (112, "Ciprofloxacin", "Ciprofloxacin", "Tablet", "250mg", 2.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 176, p. 35 | per tablet | excl. GST"),
    (113, "Ciprofloxacin", "Ciprofloxacin", "Tablet", "500mg", 4.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 177, p. 35 | per tablet | excl. GST"),
    (114, "Clarithromycin", "Clarithromycin", "Tablet", "250mg", 24.64, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 184, p. 35 | per tablet | excl. GST"),
    (115, "Clarithromycin", "Clarithromycin", "Tablet", "500mg", 40.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 183, p. 35 | per tablet | excl. GST"),
    (116, "Clindamycin", "Clindamycin", "Capsule", "150mg", 16.75, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 186, p. 35 | per capsule | excl. GST"),
    (117, "Clindamycin", "Clindamycin", "Capsule", "300mg", 29.05, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 187, p. 35 | per capsule | excl. GST"),
    (118, "Clindamycin", "Clindamycin", "Tablet", "300mg", 19.43, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 188, p. 35 | per tablet | excl. GST"),
    (119, "Clobazam", "Clobazam", "Tablet", "5mg", 5.87, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 190, p. 35 | per tablet | excl. GST"),
    (120, "Clobazam", "Clobazam", "Tablet", "10mg", 10.08, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 191, p. 36 | per tablet | excl. GST"),
    (121, "Clofazimine", "Clofazimine", "Capsule", "50mg", 2.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 193, p. 36 | per capsule | excl. GST"),
    (122, "Clofazimine", "Clofazimine", "Capsule", "100mg", 4.08, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 192, p. 36 | per capsule | excl. GST"),
    (123, "Clomiphene citrate", "Clomiphene citrate", "Capsule", "50mg", 28.03, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 194, p. 36 | per capsule | excl. GST"),
    (124, "Clomiphene citrate", "Clomiphene citrate", "Capsule", "100mg", 52.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 195, p. 36 | per capsule | excl. GST"),
    (125, "Clomiphene citrate", "Clomiphene citrate", "Tablet", "50mg", 9.05, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 197, p. 36 | per tablet | excl. GST"),
    (126, "Clomiphene citrate", "Clomiphene citrate", "Tablet", "100mg", 14.28, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 196, p. 36 | per tablet | excl. GST"),
    (127, "Clomipramine", "Clomipramine", "Tablet", "10mg", 2.92, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 198, p. 36 | per tablet | excl. GST"),
    (128, "Clomipramine", "Clomipramine", "Tablet", "25mg", 6.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 199, p. 36 | per tablet | excl. GST"),
    (129, "Clomipramine", "Clomipramine", "Tablet", "75mg", 16.86, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 200, p. 36 | per tablet | excl. GST"),
    (130, "Clonazepam", "Clonazepam", "Tablet", "0.25mg", 2.07, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 201, p. 36 | per tablet | excl. GST"),
    (131, "Clonazepam", "Clonazepam", "Tablet", "0.5mg", 3.53, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 202, p. 36 | per tablet | excl. GST"),
    (132, "Clonazepam", "Clonazepam", "Tablet", "1mg", 4.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 203, p. 36 | per tablet | excl. GST"),
    (133, "Clopidogrel", "Clopidogrel", "Tablet", "75mg", 6.82, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 204, p. 36 | per tablet | excl. GST"),
    (134, "Clopidogrel", "Clopidogrel", "Tablet", "150mg", 20.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 205, p. 36 | per tablet | excl. GST"),
    (135, "Cloxacillin", "Cloxacillin", "Capsule", "250mg", 1.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 211, p. 36 | per capsule | excl. GST"),
    (136, "Cloxacillin", "Cloxacillin", "Capsule", "500mg", 2.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 210, p. 36 | per capsule | excl. GST"),
    (137, "Clozapine", "Clozapine", "Tablet", "25mg", 2.85, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 212, p. 36 | per tablet | excl. GST"),
    (138, "Clozapine", "Clozapine", "Tablet", "50mg", 5.31, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 213, p. 36 | per tablet | excl. GST"),
    (139, "Clozapine", "Clozapine", "Tablet", "100mg", 8.66, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 214, p. 36 | per tablet | excl. GST"),
    (140, "Colchicine", "Colchicine", "Tablet", "0.5mg", 3.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 215, p. 36 | per tablet | excl. GST"),
    (141, "Cyclophosphamide", "Cyclophosphamide", "Powder For Injection", "500mg", 75.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 219, p. 36 | per vial | excl. GST"),
    (142, "Cyclophosphamide", "Cyclophosphamide", "Tablet", "50mg", 3.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 220, p. 36 | per tablet | excl. GST"),
    (143, "Cycloserine", "Cycloserine", "Capsule", "250mg", 60.61, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 221, p. 36 | per capsule | excl. GST"),
    (144, "Cycloserine", "Cycloserine", "Tablet", "250mg", 47.11, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 222, p. 36 | per tablet | excl. GST"),
    (145, "Cyclosporine", "Cyclosporine", "Capsule", "25mg", 28.72, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 223, p. 36 | per capsule | excl. GST"),
    (146, "Cyclosporine", "Cyclosporine", "Capsule", "50mg", 56.43, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 225, p. 36 | per capsule | excl. GST"),
    (147, "Cyclosporine", "Cyclosporine", "Capsule", "100mg", 105.59, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 226, p. 36 | per capsule | excl. GST"),
    (148, "D-Penicillamine", "D-Penicillamine", "Capsule", "250mg", 16.02, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 279, p. 38 | per capsule | excl. GST"),
    (149, "Dabigatran", "Dabigatran", "Capsule", "110mg", 32.57, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 230, p. 36 | per capsule | excl. GST"),
    (150, "Dabigatran", "Dabigatran", "Capsule", "150mg", 36.45, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 231, p. 36 | per capsule | excl. GST"),
    (151, "Dacarbazine", "Dacarbazine", "Powder For Injection", "200mg", 390.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 232, p. 36 | per vial | excl. GST"),
    (152, "Dacarbazine", "Dacarbazine", "Powder For Injection", "500mg", 531.29, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 233, p. 37 | per vial | excl. GST"),
    (153, "Daclatasvir", "Daclatasvir", "Tablet", "60mg", 204.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 234, p. 37 | per tablet | excl. GST"),
    (154, "Dapsone", "Dapsone", "Tablet", "100mg", 0.42, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 235, p. 37 | per tablet | excl. GST"),
    (155, "Darunavir", "Darunavir", "Tablet", "600mg", 158.15, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 236, p. 37 | per tablet | excl. GST"),
    (156, "Desferrioxamine", "Desferrioxamine", "Powder For Injection", "500mg", 289.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 238, p. 37 | per vial | excl. GST"),
    (157, "Dexamethasone", "Dexamethasone", "Tablet", "0.5mg", 0.22, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 239, p. 37 | per tablet | excl. GST"),
    (158, "Dexamethasone", "Dexamethasone", "Tablet", "4mg", 4.73, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 240, p. 37 | per tablet | excl. GST"),
    (159, "Diazepam", "Diazepam", "Tablet", "2mg", 1.48, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 248, p. 37 | per tablet | excl. GST"),
    (160, "Diazepam", "Diazepam", "Tablet", "5mg", 1.67, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 246, p. 37 | per tablet | excl. GST"),
    (161, "Diclofenac", "Diclofenac", "Tablet", "50mg", 2.10, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 250, p. 37 | per tablet | excl. GST"),
    (162, "Digoxin", "Digoxin", "Tablet", "0.25mg", 1.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 257, p. 37 | per tablet | excl. GST"),
    (163, "Diltiazem", "Diltiazem", "Modified Release Capsule", "180mg", 26.89, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 263, p. 37 | per capsule | excl. GST"),
    (164, "Diltiazem", "Diltiazem", "Tablet", "30mg", 2.75, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 261, p. 37 | per tablet | excl. GST"),
    (165, "Diltiazem", "Diltiazem", "Tablet", "60mg", 5.60, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 260, p. 37 | per tablet | excl. GST"),
    (166, "Docetaxel", "Docetaxel", "Powder For Injection", "20mg", 2937.27, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 267, p. 37 | per vial | excl. GST"),
    (167, "Docetaxel", "Docetaxel", "Powder For Injection", "80mg", 10581.82, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 268, p. 37 | per vial | excl. GST"),
    (168, "Dolutegravir", "Dolutegravir", "Tablet", "50mg", 115.50, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 269, p. 37 | per tablet | excl. GST"),
    (169, "Domperidone", "Domperidone", "Tablet", "10mg", 2.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 270, p. 37 | per tablet | excl. GST"),
    (170, "Donepezil", "Donepezil", "Tablet", "5mg", 12.40, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 273, p. 37 | per tablet | excl. GST"),
    (171, "Donepezil", "Donepezil", "Tablet", "10mg", 17.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 272, p. 37 | per tablet | excl. GST"),
    (172, "Doxycycline", "Doxycycline", "Capsule", "100mg", 3.15, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 276, p. 38 | per capsule | excl. GST"),
    (173, "Doxycycline", "Doxycycline", "Powder For Injection", "100mg", 514.71, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 278, p. 38 | per vial | excl. GST"),
    (174, "Doxycycline", "Doxycycline", "Tablet", "100mg", 1.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 277, p. 38 | per tablet | excl. GST"),
    (175, "Efavirenz", "Efavirenz", "Capsule", "200mg", 22.51, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 283, p. 38 | per capsule | excl. GST"),
    (176, "Efavirenz", "Efavirenz", "Capsule", "600mg", 57.03, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 284, p. 38 | per capsule | excl. GST"),
    (177, "Efavirenz", "Efavirenz", "Tablet", "600mg", 72.29, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 281, p. 38 | per tablet | excl. GST"),
    (178, "Enalapril", "Enalapril", "Tablet", "2.5mg", 2.24, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 286, p. 38 | per tablet | excl. GST"),
    (179, "Enalapril", "Enalapril", "Tablet", "5mg", 3.78, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 285, p. 38 | per tablet | excl. GST"),
    (180, "Entecavir", "Entecavir", "Tablet", "0.5mg", 86.47, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 289, p. 38 | per tablet | excl. GST"),
    (181, "Entecavir", "Entecavir", "Tablet", "1mg", 133.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 288, p. 38 | per tablet | excl. GST"),
    (182, "Escitalopram", "Escitalopram", "Tablet", "5mg", 5.14, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 292, p. 38 | per tablet | excl. GST"),
    (183, "Escitalopram", "Escitalopram", "Tablet", "10mg", 9.22, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 293, p. 38 | per tablet | excl. GST"),
    (184, "Escitalopram", "Escitalopram", "Tablet", "20mg", 14.70, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 294, p. 38 | per tablet | excl. GST"),
    (185, "Ethambutol", "Ethambutol", "Tablet", "200mg", 1.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 299, p. 38 | per tablet | excl. GST"),
    (186, "Ethambutol", "Ethambutol", "Tablet", "400mg", 2.68, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 298, p. 38 | per tablet | excl. GST"),
    (187, "Ethambutol", "Ethambutol", "Tablet", "600mg", 4.18, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 296, p. 38 | per tablet | excl. GST"),
    (188, "Ethambutol", "Ethambutol", "Tablet", "800mg", 5.08, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 297, p. 38 | per tablet | excl. GST"),
    (189, "Ethionamide", "Ethionamide", "Tablet", "250mg", 15.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 301, p. 38 | per tablet | excl. GST"),
    (190, "Etoposide", "Etoposide", "Capsule", "50mg", 57.99, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 303, p. 38 | per capsule | excl. GST"),
    (191, "Filgrastim", "Filgrastim", "Injection", "300mcg", 1187.83, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 306, p. 38 | per vial | excl. GST"),
    (192, "Fluconazole", "Fluconazole", "Capsule", "100mg", 21.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 315, p. 38 | per capsule | excl. GST"),
    (193, "Fluconazole", "Fluconazole", "Capsule", "150mg", 19.68, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 313, p. 38 | per capsule | excl. GST"),
    (194, "Fluconazole", "Fluconazole", "Capsule", "200mg", 41.08, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 312, p. 38 | per capsule | excl. GST"),
    (195, "Fluconazole", "Fluconazole", "Tablet", "50mg", 9.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 311, p. 38 | per tablet | excl. GST"),
    (196, "Fluconazole", "Fluconazole", "Tablet", "100mg", 7.80, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 309, p. 38 | per tablet | excl. GST"),
    (197, "Fluconazole", "Fluconazole", "Tablet", "150mg", 12.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 310, p. 38 | per tablet | excl. GST"),
    (198, "Fluconazole", "Fluconazole", "Tablet", "200mg", 17.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 308, p. 38 | per tablet | excl. GST"),
    (199, "Fluconazole", "Fluconazole", "Tablet", "400mg", 30.47, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 307, p. 38 | per tablet | excl. GST"),
    (200, "Fludrocortisone", "Fludrocortisone", "Tablet", "0.1mg", 13.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 316, p. 38 | per tablet | excl. GST"),
    (201, "Flunarizine", "Flunarizine", "Tablet", "5mg", 2.54, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 317, p. 38 | per tablet | excl. GST"),
    (202, "Flunarizine", "Flunarizine", "Tablet", "10mg", 4.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 318, p. 39 | per tablet | excl. GST"),
    (203, "Fluoxetine", "Fluoxetine", "Capsule", "10mg", 3.40, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 322, p. 39 | per capsule | excl. GST"),
    (204, "Fluoxetine", "Fluoxetine", "Capsule", "20mg", 4.09, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 319, p. 39 | per capsule | excl. GST"),
    (205, "Fluoxetine", "Fluoxetine", "Capsule", "40mg", 6.64, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 321, p. 39 | per capsule | excl. GST"),
    (206, "Fluoxetine", "Fluoxetine", "Capsule", "60mg", 11.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 320, p. 39 | per capsule | excl. GST"),
    (207, "Fluoxetine", "Fluoxetine", "Tablet", "10mg", 2.85, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 323, p. 39 | per tablet | excl. GST"),
    (208, "Fluoxetine", "Fluoxetine", "Tablet", "20mg", 4.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 326, p. 39 | per tablet | excl. GST"),
    (209, "Fluoxetine", "Fluoxetine", "Tablet", "40mg", 5.70, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 324, p. 39 | per tablet | excl. GST"),
    (210, "Fluoxetine", "Fluoxetine", "Tablet", "60mg", 8.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 325, p. 39 | per tablet | excl. GST"),
    (211, "Folic Acid", "Folic Acid", "Capsule", "5mg", 5.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 329, p. 39 | per capsule | excl. GST"),
    (212, "Folic Acid", "Folic Acid", "Tablet", "5mg", 1.55, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 328, p. 39 | per tablet | excl. GST"),
    (213, "Furosemide", "Furosemide", "Tablet", "40mg", 0.94, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 331, p. 39 | per tablet | excl. GST"),
    (214, "Gefitinib", "Gefitinib", "Tablet", "250mg", 242.84, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 335, p. 39 | per tablet | excl. GST"),
    (215, "Gemcitabine", "Gemcitabine", "Powder For Injection", "200mg", 1331.01, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 337, p. 39 | per vial | excl. GST"),
    (216, "Gemcitabine", "Gemcitabine", "Powder For Injection", "1000mg", 5726.84, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 336, p. 39 | per vial | excl. GST"),
    (217, "Glimepiride", "Glimepiride", "Tablet", "1mg", 3.78, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 345, p. 39 | per tablet | excl. GST"),
    (218, "Glimepiride", "Glimepiride", "Tablet", "2mg", 5.94, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 344, p. 39 | per tablet | excl. GST"),
    (219, "Glyceryl trinitrate", "Glyceryl trinitrate", "Sublingual Tablet", "0.5mg", 1.30, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 350, p. 39 | per tablet | excl. GST"),
    (220, "Griseofulvin", "Griseofulvin", "Tablet", "250mg", 1.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 352, p. 39 | per tablet | excl. GST"),
    (221, "Haloperidol", "Haloperidol", "Tablet", "1.5mg", 1.62, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 358, p. 39 | per tablet | excl. GST"),
    (222, "Haloperidol", "Haloperidol", "Tablet", "5mg", 3.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 353, p. 39 | per tablet | excl. GST"),
    (223, "Haloperidol", "Haloperidol", "Tablet", "10mg", 4.89, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 354, p. 39 | per tablet | excl. GST"),
    (224, "Haloperidol", "Haloperidol", "Tablet", "20mg", 5.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 357, p. 39 | per tablet | excl. GST"),
    (225, "Hydrochlorothiazide", "Hydrochlorothiazide", "Tablet", "12.5mg", 1.07, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 373, p. 40 | per tablet | excl. GST"),
    (226, "Hydrochlorothiazide", "Hydrochlorothiazide", "Tablet", "25mg", 1.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 372, p. 40 | per tablet | excl. GST"),
    (227, "Hydrocortisone", "Hydrocortisone", "Powder For Injection", "100mg", 45.87, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 374, p. 40 | per vial | excl. GST"),
    (228, "Hydrocortisone", "Hydrocortisone", "Powder For Injection", "200mg", 67.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 376, p. 40 | per vial | excl. GST"),
    (229, "Hydrocortisone", "Hydrocortisone", "Tablet", "5mg", 3.19, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 377, p. 40 | per tablet | excl. GST"),
    (230, "Hydrocortisone", "Hydrocortisone", "Tablet", "10mg", 6.86, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 375, p. 40 | per tablet | excl. GST"),
    (231, "Hydrocortisone", "Hydrocortisone", "Tablet", "20mg", 15.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 378, p. 40 | per tablet | excl. GST"),
    (232, "Hydroxychloroquine", "Hydroxychloroquine", "Tablet", "200mg", 6.51, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 381, p. 40 | per tablet | excl. GST"),
    (233, "Hydroxychloroquine", "Hydroxychloroquine", "Tablet", "400mg", 14.13, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 380, p. 40 | per tablet | excl. GST"),
    (234, "Hydroxyurea", "Hydroxyurea", "Capsule", "500mg", 12.41, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 382, p. 40 | per capsule | excl. GST"),
    (235, "Ibuprofen", "Ibuprofen", "Capsule", "400mg", 1.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 387, p. 40 | per capsule | excl. GST"),
    (236, "Ibuprofen", "Ibuprofen", "Tablet", "200mg", 0.72, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 384, p. 40 | per tablet | excl. GST"),
    (237, "Ibuprofen", "Ibuprofen", "Tablet", "400mg", 1.23, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 385, p. 40 | per tablet | excl. GST"),
    (238, "Ifosfamide", "Ifosfamide", "Powder For Injection", "1000mg", 326.62, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 389, p. 40 | per vial | excl. GST"),
    (239, "Ifosfamide", "Ifosfamide", "Powder For Injection", "2000mg", 658.60, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 388, p. 40 | per vial | excl. GST"),
    (240, "Imatinib", "Imatinib", "Capsule", "100mg", 75.25, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 392, p. 40 | per capsule | excl. GST"),
    (241, "Imatinib", "Imatinib", "Tablet", "100mg", 71.42, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 390, p. 40 | per tablet | excl. GST"),
    (242, "Imatinib", "Imatinib", "Tablet", "400mg", 204.41, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 391, p. 40 | per tablet | excl. GST"),
    (243, "Isoniazid", "Isoniazid", "Tablet", "100mg", 0.74, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 402, p. 40 | per tablet | excl. GST"),
    (244, "Isoniazid", "Isoniazid", "Tablet", "300mg", 1.32, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 403, p. 41 | per tablet | excl. GST"),
    (245, "Isosorbide dinitrate", "Isosorbide dinitrate", "Tablet", "5mg", 0.84, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 404, p. 41 | per tablet | excl. GST"),
    (246, "Isosorbide dinitrate", "Isosorbide dinitrate", "Tablet", "10mg", 0.83, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 405, p. 41 | per tablet | excl. GST"),
    (247, "Itraconazole", "Itraconazole", "Capsule", "100mg", 17.07, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 408, p. 41 | per capsule | excl. GST"),
    (248, "Itraconazole", "Itraconazole", "Capsule", "200mg", 22.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 409, p. 41 | per capsule | excl. GST"),
    (249, "Ivermectin", "Ivermectin", "Tablet", "6mg", 22.10, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 411, p. 41 | per tablet | excl. GST"),
    (250, "Ivermectin", "Ivermectin", "Tablet", "12mg", 38.27, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 412, p. 41 | per tablet | excl. GST"),
    (251, "Labetalol", "Labetalol", "Tablet", "100mg", 15.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 417, p. 41 | per tablet | excl. GST"),
    (252, "Lamivudine", "Lamivudine", "Tablet", "100mg", 11.33, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 419, p. 41 | per tablet | excl. GST"),
    (253, "Lamivudine", "Lamivudine", "Tablet", "150mg", 11.12, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 420, p. 41 | per tablet | excl. GST"),
    (254, "Lenalidomide", "Lenalidomide", "Capsule", "5mg", 68.86, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 424, p. 41 | per capsule | excl. GST"),
    (255, "Lenalidomide", "Lenalidomide", "Capsule", "25mg", 299.30, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 425, p. 41 | per capsule | excl. GST"),
    (256, "Letrozole", "Letrozole", "Tablet", "2.5mg", 30.02, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 426, p. 41 | per tablet | excl. GST"),
    (257, "Leuprolide acetate", "Leuprolide acetate", "Powder For Injection", "3.75mg", 3187.41, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 429, p. 41 | per vial | excl. GST"),
    (258, "Leuprolide acetate", "Leuprolide acetate", "Powder For Injection", "11.25mg", 9517.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 428, p. 41 | per vial | excl. GST"),
    (259, "Leuprolide acetate", "Leuprolide acetate", "Powder For Injection", "22.5mg", 17491.66, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 427, p. 41 | per vial | excl. GST"),
    (260, "Levetiracetam", "Levetiracetam", "Modified Release Tablet", "750mg", 18.74, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 432, p. 41 | per tablet | excl. GST"),
    (261, "Levetiracetam", "Levetiracetam", "Tablet", "250mg", 6.45, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 430, p. 41 | per tablet | excl. GST"),
    (262, "Levetiracetam", "Levetiracetam", "Tablet", "500mg", 13.30, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 431, p. 41 | per tablet | excl. GST"),
    (263, "Levetiracetam", "Levetiracetam", "Tablet", "750mg", 19.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 433, p. 41 | per tablet | excl. GST"),
    (264, "Levofloxacin", "Levofloxacin", "Tablet", "250mg", 4.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 442, p. 42 | per tablet | excl. GST"),
    (265, "Levofloxacin", "Levofloxacin", "Tablet", "500mg", 9.21, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 443, p. 42 | per tablet | excl. GST"),
    (266, "Levofloxacin", "Levofloxacin", "Tablet", "750mg", 12.75, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 441, p. 41 | per tablet | excl. GST"),
    (267, "Levonorgestrel", "Levonorgestrel", "Tablet", "1.5mg", 77.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 444, p. 42 | per tablet | excl. GST"),
    (268, "Levothyroxine", "Levothyroxine", "Tablet", "12.5mcg", 1.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 451, p. 42 | per tablet | excl. GST"),
    (269, "Levothyroxine", "Levothyroxine", "Tablet", "25mcg", 1.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 449, p. 42 | per tablet | excl. GST"),
    (270, "Levothyroxine", "Levothyroxine", "Tablet", "50mcg", 1.06, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 445, p. 42 | per tablet | excl. GST"),
    (271, "Levothyroxine", "Levothyroxine", "Tablet", "62.5mcg", 1.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 450, p. 42 | per tablet | excl. GST"),
    (272, "Levothyroxine", "Levothyroxine", "Tablet", "75mcg", 1.48, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 446, p. 42 | per tablet | excl. GST"),
    (273, "Levothyroxine", "Levothyroxine", "Tablet", "88mcg", 1.69, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 447, p. 42 | per tablet | excl. GST"),
    (274, "Levothyroxine", "Levothyroxine", "Tablet", "100mcg", 1.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 452, p. 42 | per tablet | excl. GST"),
    (275, "Levothyroxine", "Levothyroxine", "Tablet", "112mcg", 1.70, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 448, p. 42 | per tablet | excl. GST"),
    (276, "Levothyroxine", "Levothyroxine", "Tablet", "125mcg", 1.73, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 453, p. 42 | per tablet | excl. GST"),
    (277, "Levothyroxine", "Levothyroxine", "Tablet", "150mcg", 1.74, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 454, p. 42 | per tablet | excl. GST"),
    (278, "Linezolid", "Linezolid", "Tablet", "300mg", 23.19, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 461, p. 42 | per tablet | excl. GST"),
    (279, "Linezolid", "Linezolid", "Tablet", "600mg", 36.53, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 460, p. 42 | per tablet | excl. GST"),
    (280, "Lithium", "Lithium", "Tablet", "300mg", 2.51, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 462, p. 42 | per tablet | excl. GST"),
    (281, "Loperamide", "Loperamide", "Capsule", "2mg", 3.89, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 464, p. 42 | per capsule | excl. GST"),
    (282, "Loperamide", "Loperamide", "Tablet", "2mg", 2.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 463, p. 42 | per tablet | excl. GST"),
    (283, "Lorazepam", "Lorazepam", "Tablet", "1mg", 2.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 466, p. 42 | per tablet | excl. GST"),
    (284, "Lorazepam", "Lorazepam", "Tablet", "2mg", 2.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 467, p. 42 | per tablet | excl. GST"),
    (285, "Mebendazole", "Mebendazole", "Tablet", "100mg", 2.97, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 474, p. 42 | per tablet | excl. GST"),
    (286, "Mefenamic acid", "Mefenamic acid", "Tablet", "250mg", 2.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 479, p. 42 | per tablet | excl. GST"),
    (287, "Mefloquine", "Mefloquine", "Tablet", "250mg", 53.41, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 480, p. 42 | per tablet | excl. GST"),
    (288, "Melphalan", "Melphalan", "Tablet", "2mg", 93.53, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 483, p. 42 | per tablet | excl. GST"),
    (289, "Melphalan", "Melphalan", "Tablet", "5mg", 88.11, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 484, p. 43 | per tablet | excl. GST"),
    (290, "Metformin", "Metformin", "Modified Release Tablet", "1000mg", 4.15, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 490, p. 43 | per tablet | excl. GST"),
    (291, "Metformin", "Metformin", "Tablet", "500mg", 2.07, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 489, p. 43 | per tablet | excl. GST"),
    (292, "Metformin", "Metformin", "Tablet", "1000mg", 3.57, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 488, p. 43 | per tablet | excl. GST"),
    (293, "Methotrexate", "Methotrexate", "Tablet", "2.5mg", 5.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 492, p. 43 | per tablet | excl. GST"),
    (294, "Methotrexate", "Methotrexate", "Tablet", "5mg", 9.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 493, p. 43 | per tablet | excl. GST"),
    (295, "Methotrexate", "Methotrexate", "Tablet", "10mg", 13.61, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 491, p. 43 | per tablet | excl. GST"),
    (296, "Methylergometrine", "Methylergometrine", "Tablet", "0.125mg", 9.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 494, p. 43 | per tablet | excl. GST"),
    (297, "Metoclopramide", "Metoclopramide", "Tablet", "10mg", 1.38, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 497, p. 43 | per tablet | excl. GST"),
    (298, "Metoprolol", "Metoprolol", "Capsule", "25mg", 4.24, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 505, p. 43 | per capsule | excl. GST"),
    (299, "Metoprolol", "Metoprolol", "Capsule", "50mg", 5.96, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 506, p. 43 | per capsule | excl. GST"),
    (300, "Metoprolol", "Metoprolol", "Modified Release Tablet", "100mg", 15.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 503, p. 43 | per tablet | excl. GST"),
    (301, "Metoprolol", "Metoprolol", "Tablet", "25mg", 4.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 501, p. 43 | per tablet | excl. GST"),
    (302, "Metoprolol", "Metoprolol", "Tablet", "50mg", 5.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 502, p. 43 | per tablet | excl. GST"),
    (303, "Metoprolol", "Metoprolol", "Tablet", "100mg", 11.39, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 504, p. 43 | per tablet | excl. GST"),
    (304, "Metronidazole", "Metronidazole", "Tablet", "200mg", 0.84, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 508, p. 43 | per tablet | excl. GST"),
    (305, "Metronidazole", "Metronidazole", "Tablet", "400mg", 1.56, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 509, p. 43 | per tablet | excl. GST"),
    (306, "Mifepristone", "Mifepristone", "Tablet", "200mg", 359.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 516, p. 43 | per tablet | excl. GST"),
    (307, "Misoprostol", "Misoprostol", "Tablet", "100mcg", 10.16, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 518, p. 43 | per tablet | excl. GST"),
    (308, "Misoprostol", "Misoprostol", "Tablet", "200mcg", 19.43, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 517, p. 43 | per tablet | excl. GST"),
    (309, "Montelukast", "Montelukast", "Tablet", "4mg", 10.48, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 520, p. 43 | per tablet | excl. GST"),
    (310, "Montelukast", "Montelukast", "Tablet", "10mg", 16.84, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 521, p. 43 | per tablet | excl. GST"),
    (311, "Moxifloxacin", "Moxifloxacin", "Tablet", "400mg", 26.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 524, p. 44 | per tablet | excl. GST"),
    (312, "Mycophenolate mofetil", "Mycophenolate mofetil", "Tablet", "250mg", 50.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 527, p. 44 | per tablet | excl. GST"),
    (313, "Mycophenolate mofetil", "Mycophenolate mofetil", "Tablet", "500mg", 76.38, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 526, p. 44 | per tablet | excl. GST"),
    (314, "Neostigmine", "Neostigmine", "Tablet", "15mg", 4.70, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 532, p. 44 | per tablet | excl. GST"),
    (315, "Nevirapine", "Nevirapine", "Tablet", "200mg", 16.17, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 533, p. 44 | per tablet | excl. GST"),
    (316, "Nifedipine", "Nifedipine", "Capsule", "10mg", 0.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 541, p. 44 | per capsule | excl. GST"),
    (317, "Nifedipine", "Nifedipine", "Tablet", "10mg", 1.58, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 540, p. 44 | per tablet | excl. GST"),
    (318, "Nitrofurantoin", "Nitrofurantoin", "Capsule", "100mg", 8.85, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 543, p. 44 | per capsule | excl. GST"),
    (319, "Nitrofurantoin", "Nitrofurantoin", "Tablet", "100mg", 8.30, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 542, p. 44 | per tablet | excl. GST"),
    (320, "Norethisterone", "Norethisterone", "Tablet", "5mg", 5.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 547, p. 44 | per tablet | excl. GST"),
    (321, "Omeprazole", "Omeprazole", "Capsule", "10mg", 2.47, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 550, p. 44 | per capsule | excl. GST"),
    (322, "Omeprazole", "Omeprazole", "Capsule", "20mg", 2.94, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 548, p. 44 | per capsule | excl. GST"),
    (323, "Omeprazole", "Omeprazole", "Capsule", "40mg", 5.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 553, p. 44 | per capsule | excl. GST"),
    (324, "Omeprazole", "Omeprazole", "Tablet", "20mg", 4.45, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 549, p. 44 | per tablet | excl. GST"),
    (325, "Omeprazole", "Omeprazole", "Tablet", "40mg", 8.66, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 552, p. 44 | per tablet | excl. GST"),
    (326, "Ondansetron", "Ondansetron", "Tablet", "4mg", 5.26, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 554, p. 44 | per tablet | excl. GST"),
    (327, "Ondansetron", "Ondansetron", "Tablet", "8mg", 9.28, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 557, p. 44 | per tablet | excl. GST"),
    (328, "Pantoprazole", "Pantoprazole", "Injection", "40mg", 51.66, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 568, p. 45 | per vial | excl. GST"),
    (329, "Paracetamol", "Paracetamol", "Tablet", "500mg", 0.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 573, p. 45 | per tablet | excl. GST"),
    (330, "Paracetamol", "Paracetamol", "Tablet", "650mg", 2.05, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 569, p. 45 | per tablet | excl. GST"),
    (331, "Phenobarbitone", "Phenobarbitone", "Tablet", "30mg", 1.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 586, p. 45 | per tablet | excl. GST"),
    (332, "Phenobarbitone", "Phenobarbitone", "Tablet", "60mg", 1.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 587, p. 45 | per tablet | excl. GST"),
    (333, "Phenytoin", "Phenytoin", "Capsule", "100mg", 1.87, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 598, p. 45 | per capsule | excl. GST"),
    (334, "Phenytoin", "Phenytoin", "Capsule", "300mg", 4.76, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 597, p. 45 | per capsule | excl. GST"),
    (335, "Phenytoin", "Phenytoin", "Tablet", "50mg", 0.86, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 594, p. 45 | per tablet | excl. GST"),
    (336, "Phenytoin", "Phenytoin", "Tablet", "100mg", 1.80, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 593, p. 45 | per tablet | excl. GST"),
    (337, "Phenytoin", "Phenytoin", "Tablet", "300mg", 5.62, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 590, p. 45 | per tablet | excl. GST"),
    (338, "Prednisolone", "Prednisolone", "Tablet", "5mg", 0.69, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 617, p. 46 | per tablet | excl. GST"),
    (339, "Prednisolone", "Prednisolone", "Tablet", "10mg", 1.23, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 616, p. 46 | per tablet | excl. GST"),
    (340, "Prednisolone", "Prednisolone", "Tablet", "20mg", 2.46, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 618, p. 46 | per tablet | excl. GST"),
    (341, "Prednisolone", "Prednisolone", "Tablet", "40mg", 3.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 613, p. 46 | per tablet | excl. GST"),
    (342, "Primaquine", "Primaquine", "Tablet", "2.5mg", 1.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 623, p. 46 | per tablet | excl. GST"),
    (343, "Primaquine", "Primaquine", "Tablet", "7.5mg", 2.44, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 621, p. 46 | per tablet | excl. GST"),
    (344, "Primaquine", "Primaquine", "Tablet", "15mg", 5.26, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 622, p. 46 | per tablet | excl. GST"),
    (345, "Propranolol", "Propranolol", "Capsule", "10mg", 2.04, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 631, p. 46 | per capsule | excl. GST"),
    (346, "Propranolol", "Propranolol", "Capsule", "20mg", 2.41, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 630, p. 46 | per capsule | excl. GST"),
    (347, "Propranolol", "Propranolol", "Capsule", "40mg", 4.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 629, p. 46 | per capsule | excl. GST"),
    (348, "Propranolol", "Propranolol", "Tablet", "10mg", 1.34, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 627, p. 46 | per tablet | excl. GST"),
    (349, "Propranolol", "Propranolol", "Tablet", "20mg", 3.28, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 628, p. 46 | per tablet | excl. GST"),
    (350, "Propranolol", "Propranolol", "Tablet", "40mg", 3.30, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 626, p. 46 | per tablet | excl. GST"),
    (351, "Pyrazinamide", "Pyrazinamide", "Tablet", "500mg", 5.01, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 634, p. 46 | per tablet | excl. GST"),
    (352, "Pyrazinamide", "Pyrazinamide", "Tablet", "750mg", 7.39, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 635, p. 46 | per tablet | excl. GST"),
    (353, "Pyrazinamide", "Pyrazinamide", "Tablet", "1000mg", 10.78, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 633, p. 46 | per tablet | excl. GST"),
    (354, "Pyrazinamide", "Pyrazinamide", "Tablet", "1500mg", 12.10, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 636, p. 46 | per tablet | excl. GST"),
    (355, "Pyridoxine", "Pyridoxine", "Tablet", "10mg", 0.11, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 638, p. 46 | per tablet | excl. GST"),
    (356, "Pyridoxine", "Pyridoxine", "Tablet", "100mg", 6.12, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 637, p. 46 | per tablet | excl. GST"),
    (357, "Quinine", "Quinine", "Tablet", "300mg", 5.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 639, p. 46 | per tablet | excl. GST"),
    (358, "Raltegravir", "Raltegravir", "Tablet", "400mg", 151.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 642, p. 46 | per tablet | excl. GST"),
    (359, "Ramipril", "Ramipril", "Capsule", "2.5mg", 4.77, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 645, p. 46 | per capsule | excl. GST"),
    (360, "Ramipril", "Ramipril", "Capsule", "5mg", 7.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 646, p. 46 | per capsule | excl. GST"),
    (361, "Ramipril", "Ramipril", "Tablet", "2.5mg", 5.33, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 643, p. 46 | per tablet | excl. GST"),
    (362, "Ramipril", "Ramipril", "Tablet", "5mg", 8.37, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 644, p. 46 | per tablet | excl. GST"),
    (363, "Ribavirin", "Ribavirin", "Capsule", "200mg", 27.13, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 647, p. 46 | per capsule | excl. GST"),
    (364, "Riboflavin", "Riboflavin", "Tablet", "10mg", 1.12, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 648, p. 46 | per tablet | excl. GST"),
    (365, "Rifampicin", "Rifampicin", "Capsule", "150mg", 2.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 651, p. 47 | per capsule | excl. GST"),
    (366, "Rifampicin", "Rifampicin", "Capsule", "300mg", 4.72, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 652, p. 47 | per capsule | excl. GST"),
    (367, "Rifampicin", "Rifampicin", "Capsule", "450mg", 5.81, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 650, p. 47 | per capsule | excl. GST"),
    (368, "Rifampicin", "Rifampicin", "Capsule", "600mg", 11.64, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 649, p. 47 | per capsule | excl. GST"),
    (369, "Rifampicin", "Rifampicin", "Tablet", "300mg", 3.72, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 653, p. 47 | per tablet | excl. GST"),
    (370, "Risperidone", "Risperidone", "Tablet", "1mg", 3.10, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 655, p. 47 | per tablet | excl. GST"),
    (371, "Risperidone", "Risperidone", "Tablet", "2mg", 4.59, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 656, p. 47 | per tablet | excl. GST"),
    (372, "Risperidone", "Risperidone", "Tablet", "4mg", 7.54, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 657, p. 47 | per tablet | excl. GST"),
    (373, "Ritonavir", "Ritonavir", "Tablet", "100mg", 29.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 661, p. 47 | per tablet | excl. GST"),
    (374, "Salbutamol", "Salbutamol", "Tablet", "2mg", 0.27, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 665, p. 47 | per tablet | excl. GST"),
    (375, "Salbutamol", "Salbutamol", "Tablet", "4mg", 0.33, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 664, p. 47 | per tablet | excl. GST"),
    (376, "Sodium Valproate", "Sodium Valproate", "Tablet", "200mg", 3.67, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 679, p. 47 | per tablet | excl. GST"),
    (377, "Sodium Valproate", "Sodium Valproate", "Tablet", "300mg", 4.57, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 677, p. 47 | per tablet | excl. GST"),
    (378, "Sodium Valproate", "Sodium Valproate", "Tablet", "500mg", 8.31, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 681, p. 47 | per tablet | excl. GST"),
    (379, "Sofosbuvir", "Sofosbuvir", "Tablet", "400mg", 537.73, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 684, p. 47 | per tablet | excl. GST"),
    (380, "Somatostatin", "Somatostatin", "Powder For Injection", "3mg", 1391.63, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 685, p. 47 | per vial | excl. GST"),
    (381, "Spironolactone", "Spironolactone", "Tablet", "25mg", 2.24, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 687, p. 47 | per tablet | excl. GST"),
    (382, "Spironolactone", "Spironolactone", "Tablet", "50mg", 4.48, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 686, p. 47 | per tablet | excl. GST"),
    (383, "Streptomycin", "Streptomycin", "Powder For Injection", "750mg", 15.51, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 689, p. 48 | per vial | excl. GST"),
    (384, "Streptomycin", "Streptomycin", "Powder For Injection", "1000mg", 16.68, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 690, p. 48 | per vial | excl. GST"),
    (385, "Sulfasalazine", "Sulfasalazine", "Tablet", "500mg", 4.83, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 692, p. 48 | per tablet | excl. GST"),
    (386, "Sumatriptan", "Sumatriptan", "Tablet", "25mg", 33.28, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 693, p. 48 | per tablet | excl. GST"),
    (387, "Sumatriptan", "Sumatriptan", "Tablet", "50mg", 57.02, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 694, p. 48 | per tablet | excl. GST"),
    (388, "Tacrolimus", "Tacrolimus", "Tablet", "0.5mg", 21.47, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 701, p. 48 | per tablet | excl. GST"),
    (389, "Tacrolimus", "Tacrolimus", "Tablet", "1mg", 40.94, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 699, p. 48 | per tablet | excl. GST"),
    (390, "Tacrolimus", "Tacrolimus", "Tablet", "2mg", 79.55, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 700, p. 48 | per tablet | excl. GST"),
    (391, "Tamoxifen", "Tamoxifen", "Tablet", "10mg", 2.26, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 703, p. 48 | per tablet | excl. GST"),
    (392, "Tamoxifen", "Tamoxifen", "Tablet", "20mg", 3.02, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 702, p. 48 | per tablet | excl. GST"),
    (393, "Telmisartan", "Telmisartan", "Tablet", "20mg", 3.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 704, p. 48 | per tablet | excl. GST"),
    (394, "Telmisartan", "Telmisartan", "Tablet", "40mg", 6.92, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 705, p. 48 | per tablet | excl. GST"),
    (395, "Telmisartan", "Telmisartan", "Tablet", "80mg", 10.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 706, p. 48 | per tablet | excl. GST"),
    (396, "Temozolomide", "Temozolomide", "Capsule", "20mg", 451.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 707, p. 48 | per capsule | excl. GST"),
    (397, "Temozolomide", "Temozolomide", "Capsule", "100mg", 1544.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 709, p. 48 | per capsule | excl. GST"),
    (398, "Temozolomide", "Temozolomide", "Capsule", "250mg", 4407.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 708, p. 48 | per capsule | excl. GST"),
    (399, "Temozolomide", "Temozolomide", "Tablet", "20mg", 344.73, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 710, p. 48 | per tablet | excl. GST"),
    (400, "Temozolomide", "Temozolomide", "Tablet", "250mg", 3848.39, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 711, p. 48 | per tablet | excl. GST"),
    (401, "Teneligliptin", "Teneligliptin", "Tablet", "20mg", 11.35, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 714, p. 48 | per tablet | excl. GST"),
    (402, "Thalidomide", "Thalidomide", "Capsule", "50mg", 31.91, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 723, p. 48 | per capsule | excl. GST"),
    (403, "Thalidomide", "Thalidomide", "Capsule", "100mg", 63.50, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 724, p. 48 | per capsule | excl. GST"),
    (404, "Thiamine", "Thiamine", "Tablet", "100mg", 4.57, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 725, p. 48 | per tablet | excl. GST"),
    (405, "Thiopentone", "Thiopentone", "Powder For Injection", "0.5g", 46.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 728, p. 49 | per vial | excl. GST"),
    (406, "Thiopentone", "Thiopentone", "Powder For Injection", "1g", 56.65, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 727, p. 48 | per vial | excl. GST"),
    (407, "Tramadol", "Tramadol", "Capsule", "50mg", 4.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 733, p. 49 | per capsule | excl. GST"),
    (408, "Tramadol", "Tramadol", "Capsule", "100mg", 9.26, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 734, p. 49 | per capsule | excl. GST"),
    (409, "Tramadol", "Tramadol", "Tablet", "50mg", 9.93, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 735, p. 49 | per tablet | excl. GST"),
    (410, "Tramadol", "Tramadol", "Tablet", "100mg", 25.07, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 736, p. 49 | per tablet | excl. GST"),
    (411, "Tranexamic acid", "Tranexamic acid", "Tablet", "500mg", 18.98, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 738, p. 49 | per tablet | excl. GST"),
    (412, "Trihexyphenidyl", "Trihexyphenidyl", "Tablet", "2mg", 1.40, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 740, p. 49 | per tablet | excl. GST"),
    (413, "Valganciclovir", "Valganciclovir", "Tablet", "450mg", 418.08, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 742, p. 49 | per tablet | excl. GST"),
    (414, "Vancomycin", "Vancomycin", "Capsule", "250mg", 156.05, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 746, p. 49 | per capsule | excl. GST"),
    (415, "Vancomycin", "Vancomycin", "Powder For Injection", "250mg", 257.28, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 745, p. 49 | per vial | excl. GST"),
    (416, "Vancomycin", "Vancomycin", "Powder For Injection", "500mg", 325.27, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 743, p. 49 | per vial | excl. GST"),
    (417, "Vancomycin", "Vancomycin", "Powder For Injection", "1000mg", 481.56, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 744, p. 49 | per vial | excl. GST"),
    (418, "Vecuronium", "Vecuronium", "Powder For Injection", "4mg", 76.18, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 748, p. 49 | per vial | excl. GST"),
    (419, "Vecuronium", "Vecuronium", "Powder For Injection", "10mg", 120.19, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 747, p. 49 | per vial | excl. GST"),
    (420, "Verapamil", "Verapamil", "Tablet", "40mg", 0.88, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 750, p. 49 | per tablet | excl. GST"),
    (421, "Verapamil", "Verapamil", "Tablet", "80mg", 1.63, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 749, p. 49 | per tablet | excl. GST"),
    (422, "Warfarin", "Warfarin", "Tablet", "1mg", 2.52, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 757, p. 49 | per tablet | excl. GST"),
    (423, "Warfarin", "Warfarin", "Tablet", "2mg", 2.79, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 756, p. 49 | per tablet | excl. GST"),
    (424, "Warfarin", "Warfarin", "Tablet", "3mg", 3.26, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 755, p. 49 | per tablet | excl. GST"),
    (425, "Warfarin", "Warfarin", "Tablet", "5mg", 2.46, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 754, p. 49 | per tablet | excl. GST"),
    (426, "Zidovudine", "Zidovudine", "Tablet", "300mg", 13.92, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 761, p. 49 | per tablet | excl. GST"),
    (427, "Zinc Sulphate", "Zinc Sulphate", "Dispersible Tablet", "20mg", 3.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 764, p. 49 | per tablet | excl. GST"),
    (428, "Zoledronic acid", "Zoledronic acid", "Powder For Injection", "4mg", 2449.49, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 765, p. 49 | per vial | excl. GST"),
    (429, "Zolpidem", "Zolpidem", "Tablet", "5mg", 6.36, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 766, p. 49 | per tablet | excl. GST"),
    (430, "Zolpidem", "Zolpidem", "Tablet", "10mg", 8.72, "NPPA S.O. 1575(E) | effective 2026-04-01 | row 767, p. 49 | per tablet | excl. GST"),
)


NPPA_CSV_PATH = Path(__file__).resolve().parent / "data" / "nppa_2026_04_sample.csv"
CGHS_TESTS_CSV_PATH = Path(__file__).resolve().parent / "data" / "cghs_tests_2025.csv"


def normalize_nppa_strength(value: object) -> str:
    """Canonicalize equivalent strengths such as 1g and 1000mg."""
    text = re.sub(r"[\s,]+", "", str(value or "").casefold())
    pattern = re.fullmatch(
        r"(\d+(?:\.\d+)?)(mcg|ug|mg|gm|g|ml|l|iu)"
        r"(?:/(\d+(?:\.\d+)?)(mcg|ug|mg|gm|g|ml|l|iu))?",
        text,
    )
    if not pattern:
        return _verified_key(text)
    factors = {
        "mcg": (Decimal("0.001"), "mg"), "ug": (Decimal("0.001"), "mg"),
        "mg": (Decimal("1"), "mg"), "gm": (Decimal("1000"), "mg"),
        "g": (Decimal("1000"), "mg"), "ml": (Decimal("1"), "ml"),
        "l": (Decimal("1000"), "ml"), "iu": (Decimal("1"), "iu"),
    }
    def part(amount: str, unit: str) -> str:
        factor, canonical_unit = factors[unit]
        return f"{format((Decimal(amount) * factor).normalize(), 'f')}{canonical_unit}"
    result = part(pattern.group(1), pattern.group(2))
    if pattern.group(3):
        result += "/" + part(pattern.group(3), pattern.group(4))
    return result


def normalize_nppa_form(value: object) -> str:
    key = _verified_key(value)
    aliases = {
        "tab": "tablet", "tabs": "tablet", "tablet": "tablet",
        "cap": "capsule", "caps": "capsule", "capsule": "capsule",
        "inj": "injection", "injectable": "injection", "injection": "injection",
        "ivinfusion": "infusion", "infusion": "infusion",
        "syrup": "syrup", "oralfluid": "oralfluid",
        "solution": "solution", "suspension": "suspension",
    }
    if key in aliases:
        return aliases[key]
    if "injection" in key:
        return "injection"
    if "tablet" in key:
        return "tablet"
    if "capsule" in key:
        return "capsule"
    return key

def normalize_nppa_unit(value: object) -> str:
    key = _verified_key(value)
    return {
        "tab": "tablet", "tabs": "tablet", "tablet": "tablet", "tablets": "tablet", "pertablet": "tablet",
        "cap": "capsule", "caps": "capsule", "capsule": "capsule", "capsules": "capsule", "percapsule": "capsule",
        "vial": "vial", "vials": "vial", "pervial": "vial", "amp": "ampoule", "ampoule": "ampoule",
        "ampoules": "ampoule", "ml": "ml", "milliliter": "ml", "milliliters": "ml",
        "bottle": "bottle", "bottles": "bottle", "bag": "bag", "bags": "bag",
        "unit": "unit", "units": "unit", "piece": "unit", "pieces": "unit",
    }.get(key, key)


def _nppa_date(value: object) -> date | None:
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d-%B-%Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            pass
    return None


def _nppa_decimal(value: object) -> Decimal | None:
    text = re.sub(r"(?i)(?:rs\.?|inr|,|\s)", "", str(value or "")).strip()
    try:
        return Decimal(text) if text else None
    except Exception:
        return None

def _nppa_csv_value(row: dict[str, object], *aliases: str) -> str:
    normalized = {_verified_key(key): str(value or "").strip() for key, value in row.items()}
    for alias in aliases:
        value = normalized.get(_verified_key(alias), "")
        if value:
            return value
    return ""


def _nppa_bool(value: object) -> bool | None:
    key = _verified_key(value)
    if key in {"true", "yes", "y", "1", "exclusive", "gstexclusive", "exgst", "excludesgst", "excludesapplicablegst", "excludinggst", "beforegst"}:
        return True
    if key in {"false", "no", "n", "0", "inclusive", "gstinclusive", "incgst"}:
        return False
    return None


def _cghs_key(value: object) -> str:
    text = str(value or "").casefold().replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _cghs_csv_value(row: dict[str, object], *aliases: str) -> str:
    normalized = {_verified_key(key): str(value or "").strip() for key, value in row.items()}
    for alias in aliases:
        value = normalized.get(_verified_key(alias), "")
        if value:
            return value
    return ""


def _cghs_decimal(value: object) -> Decimal | None:
    text = str(value or "").strip().replace(chr(0x20B9), "")
    text = re.sub(r"(?i)(?:rs\.?|inr)", "", text)
    text = text.replace(",", "").replace("/-", "").strip()
    try:
        result = Decimal(text)
        return result if result >= 0 else None
    except Exception:
        return None


def _cghs_range(value: object) -> tuple[Decimal, Decimal] | None:
    text = str(value or "").strip()
    values = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    amounts = []
    for value in values:
        amount = _cghs_decimal(value)
        if amount is not None:
            amounts.append(amount)
    if not amounts:
        return None
    return min(amounts), max(amounts)


def _cghs_aliases(value: object) -> list[str]:
    raw = re.split(r"[|;,\r\n]+", str(value or ""))
    return list(dict.fromkeys(alias.strip() for alias in raw if _cghs_key(alias)))


def _cghs_contains(description: str, alias: str) -> bool:
    desc_key = f" {_cghs_key(description)} "
    alias_key = f" {_cghs_key(alias)} "
    return alias_key.strip() and alias_key in desc_key


NPPA_2026_NOTIFICATION_REFERENCE = "S.O. 1575(E), dated 25 March 2026"
NPPA_2026_NOTIFICATION_URL = (
    "https://nppa.gov.in/storage/uploads/tender/"
    "0fd8be342c35d5a46a13b281cadc5e4f.pdf"
)

# Official Gazette rates are separate from the illustrative sample data.
VERIFIED_NPPA_PRICES: tuple[dict[str, Any], ...] = (
    {
        "generic_name": "Paracetamol",
        "strength": "500mg",
        "dosage_form": "tablet",
        "unit": "tablet",
        "ceiling_price_inr": Decimal("0.93"),
        "effective_from": date(2026, 4, 1),
        "notification_reference": NPPA_2026_NOTIFICATION_REFERENCE,
        "notification_date": date(2026, 3, 25),
        "gst_exclusive": True,
    },
    {
        "generic_name": "Paracetamol",
        "strength": "650mg",
        "dosage_form": "tablet",
        "unit": "tablet",
        "ceiling_price_inr": Decimal("2.05"),
        "effective_from": date(2026, 4, 1),
        "notification_reference": NPPA_2026_NOTIFICATION_REFERENCE,
        "notification_date": date(2026, 3, 25),
        "gst_exclusive": True,
    },
)


def _verified_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).casefold())


def verified_nppa_candidates(generic_name: str) -> list[dict[str, Any]]:
    """Return verified Gazette records for an exact generic name."""
    key = _verified_key(generic_name)
    return [
        dict(record)
        for record in VERIFIED_NPPA_PRICES
        if _verified_key(record["generic_name"]) == key
    ]


def find_verified_nppa_price(
    generic_name: str, strength: str, dosage_form: str, unit: str
) -> dict[str, Any] | None:
    """Require exact generic, strength, dosage form, and unit."""
    target = tuple(
        _verified_key(value)
        for value in (generic_name, strength, dosage_form, unit)
    )
    for record in VERIFIED_NPPA_PRICES:
        key = tuple(
            _verified_key(record[field])
            for field in ("generic_name", "strength", "dosage_form", "unit")
        )
        if key == target:
            return dict(record)
    return None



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
    """Own one thread-confined SQLite connection for one request or operation."""

    def __init__(
        self, db_path: str | Path = ":memory:", *, seed_data: bool = True,
        csv_path: str | Path | None = None,
        cghs_tests_csv_path: str | Path | None = None,
    ) -> None:
        self.db_path = str(db_path)
        self.csv_path = Path(csv_path) if csv_path is not None else NPPA_CSV_PATH
        self.cghs_tests_csv_path = (
            Path(cghs_tests_csv_path)
            if cghs_tests_csv_path is not None else CGHS_TESTS_CSV_PATH
        )
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self._closed = False
        self._create_tables()
        if seed_data:
            self._seed_tables()
        self._seed_verified_nppa_prices()
        self.import_nppa_csv()
        self.import_cghs_tests_csv()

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

            CREATE TABLE IF NOT EXISTS cghs_test_reference_rates (
                id INTEGER PRIMARY KEY,
                cghs_code TEXT NOT NULL DEFAULT '',
                test_name TEXT NOT NULL,
                test_key TEXT NOT NULL,
                aliases_json TEXT NOT NULL,
                rate_low TEXT NOT NULL,
                rate_high TEXT NOT NULL,
                unit TEXT NOT NULL DEFAULT '',
                rate_context TEXT NOT NULL DEFAULT '',
                city_tier TEXT NOT NULL DEFAULT '',
                accreditation TEXT NOT NULL DEFAULT '',
                match_rule TEXT NOT NULL DEFAULT '',
                match_note TEXT NOT NULL DEFAULT '',
                use_as TEXT NOT NULL DEFAULT '',
                source_name TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                effective_from TEXT NOT NULL DEFAULT '',
                issue_date TEXT NOT NULL DEFAULT '',
                source_pdf_page TEXT NOT NULL DEFAULT '',
                source_row TEXT NOT NULL DEFAULT '',
                UNIQUE (
                    test_key, aliases_json, rate_low, rate_high, unit,
                    rate_context, city_tier, accreditation, match_rule,
                    match_note, use_as, source_name, source_url, effective_from,
                    issue_date, source_pdf_page, source_row
                )
            );

            CREATE TABLE IF NOT EXISTS official_nppa_prices (
                id INTEGER PRIMARY KEY,
                generic_name TEXT NOT NULL,
                generic_key TEXT NOT NULL,
                strength TEXT NOT NULL,
                strength_key TEXT NOT NULL,
                dosage_form TEXT NOT NULL,
                form_key TEXT NOT NULL,
                unit TEXT NOT NULL,
                unit_key TEXT NOT NULL,
                ceiling_price_inr TEXT NOT NULL,
                effective_from TEXT NOT NULL DEFAULT '',
                effective_to TEXT NOT NULL DEFAULT '',
                notification_reference TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                gst_exclusive INTEGER,
                record_verified INTEGER NOT NULL DEFAULT 0,
                UNIQUE (
                    generic_key, strength_key, form_key, unit_key,
                    effective_from, notification_reference, source_url
                )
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

    def _insert_verified_nppa_record(self, record: dict[str, Any]) -> int:
        generic = str(record.get("generic_name") or "").strip()
        strength = str(record.get("strength") or "").strip()
        form = str(record.get("dosage_form") or "").strip()
        unit = str(record.get("unit") or "").strip()
        amount = _nppa_decimal(record.get("ceiling_price_inr"))
        if not generic or not strength or not form or not unit or amount is None:
            return 0
        effective_from = _nppa_date(record.get("effective_from"))
        effective_to = _nppa_date(record.get("effective_to"))
        reference = str(
            record.get("notification_reference")
            or record.get("source_reference")
            or record.get("nppa_order_ref") or ""
        ).strip()
        source_url = str(record.get("source_url") or "").strip()
        gst_exclusive = _nppa_bool(record.get("gst_exclusive"))
        complete = bool(effective_from and (reference or source_url) and gst_exclusive is True)
        cursor = self.connection.execute(
            """
            INSERT OR IGNORE INTO official_nppa_prices (
                generic_name, generic_key, strength, strength_key,
                dosage_form, form_key, unit, unit_key, ceiling_price_inr,
                effective_from, effective_to, notification_reference,
                source_url, gst_exclusive, record_verified
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                generic, _verified_key(generic), strength,
                normalize_nppa_strength(strength), form, normalize_nppa_form(form),
                unit, normalize_nppa_unit(unit), format(amount, "f"),
                effective_from.isoformat() if effective_from else "",
                effective_to.isoformat() if effective_to else "",
                reference, source_url,
                None if gst_exclusive is None else int(gst_exclusive),
                int(complete),
            ),
        )
        return max(cursor.rowcount, 0)

    def _seed_verified_nppa_prices(self) -> None:
        # The first 30 rows are illustrative samples. The following 400 are
        # the official S.O. 1575(E) reference records already in SQLite.
        for row in NPPA_MEDICINES[30:]:
            _, _, generic, form, strength, price, source_text = row
            effective_match = re.search(
                r"effective\s+(\d{4}-\d{2}-\d{2})", source_text, re.IGNORECASE
            )
            unit_match = re.search(
                r"\bper\s+(tablet|capsule|vial)\b", source_text, re.IGNORECASE
            )
            if not effective_match or not unit_match:
                continue
            effective_from = _nppa_date(effective_match.group(1))
            self._insert_verified_nppa_record({
                "generic_name": generic,
                "strength": strength,
                "dosage_form": form,
                "unit": unit_match.group(1).lower(),
                "ceiling_price_inr": Decimal(str(price)),
                "effective_from": effective_from,
                "notification_reference": source_text,
                "source_url": NPPA_2026_NOTIFICATION_URL,
                "gst_exclusive": "excl. gst" in source_text.casefold(),
            })

        # Keep the earlier specifically verified rows when they are absent
        # from the 400-record catalog; skip them when the catalog has them.
        for record in VERIFIED_NPPA_PRICES:
            key = (
                _verified_key(record["generic_name"]),
                normalize_nppa_strength(record["strength"]),
                normalize_nppa_form(record["dosage_form"]),
                normalize_nppa_unit(record["unit"]),
                _nppa_date(record["effective_from"]).isoformat(),
            )
            exists = self.connection.execute(
                """
                SELECT 1 FROM official_nppa_prices
                WHERE generic_key = ? AND strength_key = ? AND form_key = ?
                  AND unit_key = ? AND effective_from = ?
                LIMIT 1
                """,
                key,
            ).fetchone()
            if exists is None:
                self._insert_verified_nppa_record(record)
        self.connection.commit()

    def import_nppa_csv(self, csv_path: str | Path | None = None) -> int:
        """Idempotently import official reference rows from the NPPA CSV."""
        path = Path(csv_path) if csv_path is not None else self.csv_path
        if not path.is_file():
            return 0
        imported = 0
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                generic = _nppa_csv_value(row, "generic_name", "generic medicine", "generic medicine name", "generic", "molecule", "active ingredient")
                strength = _nppa_csv_value(row, "strength", "strength per unit", "dose")
                form = _nppa_csv_value(row, "dosage_form", "dosage form", "form")
                unit = _nppa_csv_value(row, "unit", "unit of sale", "unit of measure", "pack unit", "price unit")
                price = _nppa_decimal(_nppa_csv_value(
                    row, "ceiling_price_inr", "ceiling price", "nppa rate", "price inr", "price per unit", "rate", "price"
                ))
                if not (generic and strength and form and unit and price is not None):
                    continue
                effective_from = _nppa_date(_nppa_csv_value(
                    row, "effective_from", "effective date", "effective from date"
                ))
                effective_to = _nppa_date(_nppa_csv_value(
                    row, "effective_to", "valid to", "effective end date"
                ))
                reference = _nppa_csv_value(
                    row, "notification_reference", "source_reference",
                    "government notification", "nppa order", "source reference", "source"
                )
                source_value = _nppa_csv_value(
                    row, "source_url", "source link", "government source", "notification url", "url", "source"
                )
                source_url = source_value if source_value.lower().startswith(("http://", "https://")) else ""
                if not reference and source_value and not source_url:
                    reference = source_value
                gst_exclusive = _nppa_bool(_nppa_csv_value(
                    row, "gst_exclusive", "tax basis", "gst basis"
                ))
                imported += self._insert_verified_nppa_record({
                    "generic_name": generic, "strength": strength,
                    "dosage_form": form, "unit": unit,
                    "ceiling_price_inr": price,
                    "effective_from": effective_from, "effective_to": effective_to,
                    "notification_reference": reference, "source_url": source_url,
                    "gst_exclusive": gst_exclusive,
                })
        self.connection.commit()
        return imported

    def query_verified_nppa(self, generic_name: str | None = None) -> list[dict[str, Any]]:
        """Read official references only; illustrative sample rates stay separate."""
        if generic_name:
            rows = self.connection.execute(
                "SELECT * FROM official_nppa_prices WHERE generic_key = ? ORDER BY effective_from",
                (_verified_key(generic_name),),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM official_nppa_prices ORDER BY generic_key, strength_key, effective_from"
            ).fetchall()
        records = []
        for row in rows:
            record = dict(row)
            record["ceiling_price_inr"] = Decimal(record["ceiling_price_inr"])
            record["effective_from"] = _nppa_date(record["effective_from"])
            record["effective_to"] = _nppa_date(record["effective_to"])
            record["gst_exclusive"] = (
                None if record["gst_exclusive"] is None else bool(record["gst_exclusive"])
            )
            record["record_verified"] = bool(record["record_verified"])
            records.append(record)
        return records

    def close(self) -> None:
        """Close this instance's connection once; keep SQLite thread checks enabled."""
        if not self._closed:
            self.connection.close()
            self._closed = True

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

    def _insert_cghs_test_rate(
        self,
        *,
        test_name: str,
        aliases: list[str],
        rate_low: Decimal,
        rate_high: Decimal,
        cghs_code: str = "",
        unit: str = "",
        rate_context: str = "",
        city_tier: str = "",
        accreditation: str = "",
        match_rule: str = "",
        match_note: str = "",
        use_as: str = "",
        source_name: str = "",
        source_url: str = "",
        effective_from: str = "",
        issue_date: str = "",
        source_pdf_page: str = "",
        source_row: str = "",
    ) -> int:
        aliases = list(dict.fromkeys([test_name, *aliases]))
        aliases_json = json.dumps(aliases, ensure_ascii=False)
        cursor = self.connection.execute(
            """
            INSERT OR IGNORE INTO cghs_test_reference_rates (
                cghs_code, test_name, test_key, aliases_json, rate_low, rate_high,
                unit, rate_context, city_tier, accreditation, match_rule, match_note,
                use_as, source_name, source_url, effective_from, issue_date,
                source_pdf_page, source_row
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cghs_code, test_name, _cghs_key(test_name), aliases_json,
                format(rate_low, "f"), format(rate_high, "f"), unit,
                rate_context, city_tier, accreditation, match_rule, match_note,
                use_as, source_name, source_url, effective_from, issue_date,
                source_pdf_page, source_row,
            ),
        )
        return max(cursor.rowcount, 0)

    def import_cghs_tests_csv(self, csv_path: str | Path | None = None) -> int:
        """Idempotently import CGHS test rates, aliases, conditions, and citations."""
        path = Path(csv_path) if csv_path is not None else self.cghs_tests_csv_path
        if not path.is_file():
            return 0
        imported = 0
        low_aliases = (
            "rate_min", "minimum_rate", "min_rate", "rate_low",
            "reference_rate_min", "cghs_rate_min", "lower_rate",
        )
        high_aliases = (
            "rate_max", "maximum_rate", "max_rate", "rate_high",
            "reference_rate_max", "cghs_rate_max", "upper_rate",
        )
        range_aliases = (
            "rate_range", "rate_range_inr", "cghs_rate_range",
            "reference_rate_range", "reference_range", "rate_or_range",
        )
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                test_name = _cghs_csv_value(
                    row, "test_name", "cghs_test_name", "test", "test item",
                    "investigation", "investigation_name", "service_name",
                    "procedure_name", "name",
                )
                if not test_name:
                    continue
                aliases = _cghs_aliases(_cghs_csv_value(
                    row, "aliases", "alias", "test_aliases", "test_alias",
                    "alternate_names", "alternate_test_names", "alternative_names",
                    "synonyms", "search_terms", "common_names",
                ))
                low = _cghs_decimal(_cghs_csv_value(row, *low_aliases))
                high = _cghs_decimal(_cghs_csv_value(row, *high_aliases))
                range_text = _cghs_csv_value(row, *range_aliases)
                parsed_range = _cghs_range(range_text) if range_text else None
                rates: list[tuple[str, Decimal, Decimal]] = []
                if low is not None or high is not None:
                    lower = low if low is not None else high
                    upper = high if high is not None else low
                    if lower is not None and upper is not None:
                        rates.append(("Reference range", min(lower, upper), max(lower, upper)))
                if parsed_range is not None:
                    rates.append(("Reference range", parsed_range[0], parsed_range[1]))

                excluded_headers = {
                    _verified_key(name)
                    for name in (*low_aliases, *high_aliases, *range_aliases)
                }
                for header, value in row.items():
                    header_key = _verified_key(header)
                    if header_key in excluded_headers or not value:
                        continue
                    if not any(token in header_key for token in ("rate", "price", "amount", "fee", "cost")):
                        continue
                    parsed = _cghs_range(value)
                    if parsed is not None:
                        rates.append((str(header).strip(), parsed[0], parsed[1]))
                unique_rates = list(dict.fromkeys(rates))
                if not unique_rates:
                    continue

                city_tier = _cghs_csv_value(
                    row, "city_tier", "city category", "tier", "city_class"
                )
                accreditation = _cghs_csv_value(
                    row, "facility_category", "accreditation", "hospital_accreditation",
                    "facility_accreditation", "nabh_status",
                )
                source_url = _cghs_csv_value(
                    row, "source_url", "source_link", "government_url",
                    "official_url", "government_source_link", "url",
                )
                if not source_url:
                    possible_url = _cghs_csv_value(row, "government_source", "source")
                    if possible_url.casefold().startswith(("http://", "https://")):
                        source_url = possible_url

                cghs_code = _cghs_csv_value(row, "cghs_code", "code")
                source_name = _cghs_csv_value(
                    row, "order_ref", "government_source_name", "source_name",
                    "source_reference", "notification", "government_source", "source",
                )
                source_parts = [source_name] if source_name else []
                if cghs_code:
                    source_parts.append(cghs_code)
                page = _cghs_csv_value(row, "source_pdf_page", "source_page", "page")
                source_row = _cghs_csv_value(row, "source_row", "row")
                if page:
                    source_parts.append("p. " + page)
                if source_row:
                    source_parts.append("row " + source_row)
                source_name = " | ".join(source_parts)

                effective_from = _cghs_csv_value(
                    row, "effective_from", "effective_date"
                )
                issue_date = _cghs_csv_value(row, "issue_date", "notification_date")
                unit = _cghs_csv_value(row, "unit", "rate_unit", "unit_of_measure")
                match_rule = _cghs_csv_value(row, "match_rule", "matching_rule")
                match_note = _cghs_csv_value(row, "match_note", "matching_note", "notes")
                use_as = _cghs_csv_value(row, "use_as", "applicability", "rate_use")
                for context, rate_low, rate_high in unique_rates:
                    rate_context = " / ".join(
                        value for value in (city_tier, accreditation, context) if value
                    )
                    imported += self._insert_cghs_test_rate(
                        test_name=test_name,
                        aliases=aliases,
                        rate_low=rate_low,
                        rate_high=rate_high,
                        cghs_code=cghs_code,
                        unit=unit,
                        rate_context=rate_context,
                        city_tier=city_tier,
                        accreditation=accreditation,
                        match_rule=match_rule,
                        match_note=match_note,
                        use_as=use_as,
                        source_name=source_name,
                        source_url=source_url,
                        effective_from=effective_from,
                        issue_date=issue_date,
                        source_pdf_page=page,
                        source_row=source_row,
                    )
        self.connection.commit()
        return imported

    def match_cghs_test(self, bill_text: str) -> dict[str, Any] | None:
        """Match a test name or CSV alias and aggregate its city/facility rates."""
        if not isinstance(bill_text, str) or not bill_text.strip():
            raise ValueError("bill_text must be a non-empty string")
        rows = self.connection.execute(
            "SELECT * FROM cghs_test_reference_rates ORDER BY test_key, id"
        ).fetchall()
        matches = []
        for row in rows:
            record = dict(row)
            aliases = json.loads(record["aliases_json"])
            hit_lengths = [
                len(_cghs_key(alias))
                for alias in aliases
                if _cghs_contains(bill_text, alias)
            ]
            if hit_lengths:
                matches.append((max(hit_lengths), record))

        if not matches:
            return None
        best_alias_length = max(length for length, _ in matches)
        best_records = [
            record for length, record in matches if length == best_alias_length
        ]
        test_keys = {record["test_key"] for record in best_records}
        if len(test_keys) != 1:
            return {
                "ambiguous": True,
                "candidates": sorted({record["test_name"] for record in best_records}),
            }

        test_key = next(iter(test_keys))
        matched_records = [
            record for _, record in matches if record["test_key"] == test_key
        ]
        lows = [Decimal(record["rate_low"]) for record in matched_records]
        highs = [Decimal(record["rate_high"]) for record in matched_records]
        sources = []
        for record in matched_records:
            source = {"name": record["source_name"], "url": record["source_url"]}
            if source not in sources:
                sources.append(source)
        return {
            "ambiguous": False,
            "test_name": matched_records[0]["test_name"],
            "cghs_code": matched_records[0]["cghs_code"],
            "unit": matched_records[0]["unit"],
            "rate_min": min(lows),
            "rate_max": max(highs),
            "city_tiers": sorted({r["city_tier"] for r in matched_records if r["city_tier"]}),
            "accreditations": sorted({
                r["accreditation"] for r in matched_records if r["accreditation"]
            }),
            "match_rules": sorted({r["match_rule"] for r in matched_records if r["match_rule"]}),
            "match_notes": sorted({r["match_note"] for r in matched_records if r["match_note"]}),
            "use_as": sorted({r["use_as"] for r in matched_records if r["use_as"]}),
            "effective_dates": sorted({
                r["effective_from"] for r in matched_records if r["effective_from"]
            }),
            "government_sources": sources,
        }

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
    "CGHS_TESTS_CSV_PATH",
    "NPPA_MEDICINES",
    "NPPA_CSV_PATH",
    "PriceCapMatcher",
    "VERIFIED_NPPA_PRICES",
    "NPPA_2026_NOTIFICATION_REFERENCE",
    "NPPA_2026_NOTIFICATION_URL",
    "find_verified_nppa_price",
    "normalize_nppa_strength",
    "normalize_nppa_form",
    "normalize_nppa_unit",
    "verified_nppa_candidates",
    "load_price_caps",
]
