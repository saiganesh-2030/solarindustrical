# Solar potential climatology service using NASA POWER API.

import json
import threading
import httpx
from config import API_URLS, HTTP_HEADERS
from database import fetch_one, insert_row

_nasa_lock = threading.Lock()
_nasa_cache = {}

DEFAULT_MONTHLY_INSOLATION = {
    "JAN": 4.55, "FEB": 5.25, "MAR": 6.10, "APR": 6.45,
    "MAY": 6.30, "JUN": 4.80, "JUL": 3.90, "AUG": 3.85,
    "SEP": 4.60, "OCT": 5.10, "NOV": 4.70, "DEC": 4.35,
}


def _save_solar_record(latitude, longitude, annual_psh, monthly_values, source):
    try:
        insert_row("solar_potential_records", {
            "latitude": latitude,
            "longitude": longitude,
            "annual_psh": annual_psh,
            "monthly_json": json.dumps(monthly_values),
            "source": source,
        })
    except Exception as db_err:
        print(f"[Database Notice] Solar potential log skipped: {db_err}")


def fetch_solar_potential(latitude, longitude, log_to_db=False):
    # Return 12 monthly solar insolation averages (kWh/m2/day) and annual average Peak Sun Hours.
    cache_key = f"{round(latitude, 2)},{round(longitude, 2)}"
    with _nasa_lock:
        cached = _nasa_cache.get(cache_key)
    if cached is not None:
        if log_to_db:
            _save_solar_record(
                latitude, longitude,
                cached["annual_average_peak_sun_hours"],
                cached["monthly_radiation_kwh_m2_day"],
                cached["source"],
            )
        return cached

    params = {
        "parameters": "ALLSKY_SFC_SW_DWN",
        "community": "RE",
        "longitude": longitude,
        "latitude": latitude,
        "format": "JSON",
    }

    try:
        resp = httpx.get(API_URLS["nasa_power"], params=params, headers=HTTP_HEADERS, timeout=8.0)
        if resp.status_code == 200:
            param_dict = resp.json().get("properties", {}).get("parameter", {}).get("ALLSKY_SFC_SW_DWN", {})
            monthly_values = {}
            for m, default_val in DEFAULT_MONTHLY_INSOLATION.items():
                val = param_dict.get(m)
                monthly_values[m] = round(float(val), 2) if val is not None and val > 0 else default_val

            annual_val = param_dict.get("ANN")
            annual_psh = (
                round(float(annual_val), 2)
                if annual_val is not None and annual_val > 0
                else round(sum(monthly_values.values()) / 12.0, 2)
            )

            result = {
                "latitude": latitude,
                "longitude": longitude,
                "monthly_radiation_kwh_m2_day": monthly_values,
                "annual_average_peak_sun_hours": annual_psh,
                "parameter": "ALLSKY_SFC_SW_DWN (All Sky Surface Shortwave Downward Irradiance)",
                "unit": "kWh/m2/day",
                "source": "NASA POWER Climatology API",
                "source_label": "HISTORICAL API",
            }
            with _nasa_lock:
                _nasa_cache[cache_key] = result
            if log_to_db:
                _save_solar_record(latitude, longitude, annual_psh, monthly_values, "NASA POWER Climatology API")
            return result
    except Exception as e:
        print(f"[NASA POWER Notice] Request failed: {e}. Checking database / fallback.")

    cached_row = fetch_one(
        "SELECT * FROM solar_potential_records WHERE ROUND(latitude, 1) = ROUND(?, 1) AND ROUND(longitude, 1) = ROUND(?, 1) ORDER BY fetched_at DESC LIMIT 1",
        (latitude, longitude),
    )
    if cached_row and cached_row.get("monthly_json"):
        try:
            return {
                "latitude": float(cached_row.get("latitude", latitude)),
                "longitude": float(cached_row.get("longitude", longitude)),
                "monthly_radiation_kwh_m2_day": json.loads(cached_row["monthly_json"]),
                "annual_average_peak_sun_hours": float(cached_row["annual_psh"]),
                "parameter": "ALLSKY_SFC_SW_DWN",
                "unit": "kWh/m2/day",
                "source": "Cached NASA POWER Record",
                "source_label": f"cached at {cached_row.get('fetched_at', 'recent')}",
            }
        except Exception:
            pass

    fallback = {
        "latitude": latitude,
        "longitude": longitude,
        "monthly_radiation_kwh_m2_day": DEFAULT_MONTHLY_INSOLATION,
        "annual_average_peak_sun_hours": round(sum(DEFAULT_MONTHLY_INSOLATION.values()) / 12.0, 2),
        "parameter": "ALLSKY_SFC_SW_DWN",
        "unit": "kWh/m2/day",
        "source": "Central India Benchmark Solar Insolation",
        "source_label": "BENCHMARK ESTIMATE",
    }
    with _nasa_lock:
        _nasa_cache[cache_key] = fallback
    return fallback
