# Electricity tariff lookup service for Indian states.

import csv
import os
import threading
from config import ASSUMPTIONS, DATA_DIR
from database import fetch_all

_tariff_lock = threading.Lock()
_tariff_rows_cache = None
_state_tariff_cache = {}
_all_tariffs_cache = None


def _get_raw_tariff_rows():
    global _tariff_rows_cache
    with _tariff_lock:
        if _tariff_rows_cache is not None:
            return _tariff_rows_cache

    rows = fetch_all("SELECT * FROM state_tariffs ORDER BY energy_charge_per_kwh DESC") or _load_tariffs_from_csv()
    with _tariff_lock:
        if _tariff_rows_cache is None and rows:
            _tariff_rows_cache = rows
    return rows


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
    # Return industrial HT tariff for the given state (cache first, then DB/CSV, then fallback).
    state_name = state_name or "Telangana"
    state_key = state_name.strip().lower()

    with _tariff_lock:
        cached = _state_tariff_cache.get(state_key)
        if cached is not None:
            return dict(cached)

    rows = _get_raw_tariff_rows()
    matched_row = None

    for row in rows:
        if row.get("state", "").strip().lower() == state_key:
            matched_row = row
            break

    if matched_row is None:
        for row in rows:
            name_lower = row.get("state", "").strip().lower()
            if name_lower and (name_lower in state_key or state_key in name_lower):
                matched_row = row
                break

    result = None
    if matched_row is not None:
        parsed = _format_tariff(matched_row, 0.0)
        if parsed["energy_charge_per_kwh"] is not None:
            result = {**parsed, "is_fallback": False, "source_label": "SERC SCHEDULE"}

    if result is None:
        fallback_rate = ASSUMPTIONS["default_tariff_per_kwh"]
        result = {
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

    with _tariff_lock:
        _state_tariff_cache[state_key] = dict(result)
    return dict(result)


def get_all_tariffs():
    global _all_tariffs_cache
    with _tariff_lock:
        if _all_tariffs_cache is not None:
            return [dict(item) for item in _all_tariffs_cache]

    results = []
    for row in _get_raw_tariff_rows():
        try:
            results.append(_format_tariff(row, default_export=None))
        except (ValueError, TypeError):
            continue

    with _tariff_lock:
        if _all_tariffs_cache is None and results:
            _all_tariffs_cache = [dict(item) for item in results]
    return [dict(item) for item in results]
