# Electricity tariff lookup service for Indian states.

import csv
import os
from config import ASSUMPTIONS, DATA_DIR
from database import fetch_all, fetch_one


def _load_tariffs_from_csv():
    csv_file = os.path.join(DATA_DIR, "state_tariffs.csv")
    if not os.path.exists(csv_file):
        return []
    with open(csv_file, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _format_tariff(row, default_export=0.0):
    raw_rate = row.get("energy_charge_per_kwh")
    rate = float(raw_rate) if raw_rate not in (None, "", "NOT FOUND") else None
    raw_exp = row.get("export_credit_per_kwh")
    export_val = float(raw_exp) if raw_exp not in (None, "") else default_export
    return {
        "state": row["state"],
        "discom": row["discom"],
        "category": row["category"],
        "energy_charge_per_kwh": rate,
        "fixed_charge_note": row.get("fixed_charge_note", ""),
        "export_credit_per_kwh": export_val,
        "source_name": row.get("source_name", "SERC Tariff Schedule"),
        "source_url": row.get("source_url", ""),
        "effective_date": str(row.get("effective_date", "2023-04-01")),
        "notes": row.get("notes", ""),
    }


def get_tariff_for_state(state_name):
    # Return industrial HT tariff for the given state (DB first, then CSV, then national fallback).
    state_name = state_name or "Telangana"
    state_key = state_name.strip().lower()

    db_row = fetch_one("SELECT * FROM state_tariffs WHERE LOWER(state) = ?", (state_key,))
    if db_row and db_row.get("energy_charge_per_kwh") is not None:
        return {**_format_tariff(db_row, 0.0), "is_fallback": False, "source_label": "SERC SCHEDULE"}

    for row in _load_tariffs_from_csv():
        name_lower = row["state"].strip().lower()
        if name_lower in state_key or state_key in name_lower:
            parsed = _format_tariff(row, 0.0)
            if parsed["energy_charge_per_kwh"] is not None:
                return {**parsed, "is_fallback": False, "source_label": "SERC SCHEDULE"}

    fallback_rate = ASSUMPTIONS["default_tariff_per_kwh"]
    return {
        "state": state_name,
        "discom": "DISCOM Not Listed",
        "category": "HT Industrial (Assumption)",
        "energy_charge_per_kwh": fallback_rate,
        "fixed_charge_note": "Demand charges not applied under fallback assumption.",
        "export_credit_per_kwh": 0.0,
        "source_name": "National Industrial Tariff Average Benchmark",
        "source_url": "",
        "effective_date": "2024-01-01",
        "notes": f"Tariff unavailable for {state_name}. Using standard fallback benchmark of Rs {fallback_rate}/kWh.",
        "is_fallback": True,
        "source_label": "ASSUMPTION",
    }


def get_all_tariffs():
    rows = fetch_all("SELECT * FROM state_tariffs ORDER BY energy_charge_per_kwh DESC") or _load_tariffs_from_csv()
    results = []
    for row in rows:
        try:
            results.append(_format_tariff(row, default_export=None))
        except (ValueError, TypeError):
            continue
    return results
