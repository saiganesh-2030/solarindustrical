# Energy Feasibility Engine for Industrial Solar Sizing, Cost Lookup, and State Ranking.

import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from config import ASSUMPTIONS, DATA_DIR
from database import fetch_one, insert_row
from model_service import calculate_yield_fraction, predict_ac_power_batch
from solar_potential_service import fetch_solar_potential
from tariff_service import get_all_tariffs, get_tariff_for_state

_benchmark_lock = threading.Lock()
_cost_per_kw_cache = None
_industry_benchmark_cache = {}
_states_cache = None
_states_cache_expires_at = 0.0
STATES_CACHE_TTL_SECONDS = 3600

STATE_LOCATIONS = {
    "Telangana": {"lat": 17.3850, "lon": 78.4867},
    "Andhra Pradesh": {"lat": 16.5062, "lon": 80.6480},
    "Karnataka": {"lat": 12.9716, "lon": 77.5946},
    "Tamil Nadu": {"lat": 13.0827, "lon": 80.2707},
    "Maharashtra": {"lat": 19.0760, "lon": 72.8777},
    "Gujarat": {"lat": 23.0225, "lon": 72.5714},
    "Rajasthan": {"lat": 26.9124, "lon": 75.7873},
    "Delhi": {"lat": 28.6139, "lon": 77.2090},
    "Uttar Pradesh": {"lat": 26.8467, "lon": 80.9462},
    "Madhya Pradesh": {"lat": 23.2599, "lon": 77.4126},
    "West Bengal": {"lat": 22.5726, "lon": 88.3639},
    "Kerala": {"lat": 8.5241, "lon": 76.9366},
    "Punjab": {"lat": 30.7333, "lon": 76.7794},
    "Haryana": {"lat": 28.4595, "lon": 77.0266},
    "Odisha": {"lat": 20.2961, "lon": 85.8245},
}


def get_cost_per_kw():
    global _cost_per_kw_cache
    with _benchmark_lock:
        if _cost_per_kw_cache is not None:
            return _cost_per_kw_cache

    db_row = fetch_one("SELECT cost_per_kw FROM cost_benchmarks WHERE region LIKE ? LIMIT 1", ("%National Average%",))
    cost = float(db_row["cost_per_kw"]) if db_row and db_row.get("cost_per_kw") else ASSUMPTIONS["default_cost_per_kw"]
    with _benchmark_lock:
        _cost_per_kw_cache = cost
    return cost


def _copy_benchmark(item):
    copied = dict(item)
    copied["hourly_profile"] = list(item["hourly_profile"])
    return copied


def get_industry_benchmark(industry_type=None):
    # Fetch benchmark load (kW) and 24-hour demand curve from cache, DB, CSV, or default.
    cache_key = (industry_type or "").strip().lower()
    with _benchmark_lock:
        cached = _industry_benchmark_cache.get(cache_key)
        if cached is not None:
            return _copy_benchmark(cached)

    result = None
    if industry_type:
        row = fetch_one("SELECT * FROM industry_benchmarks WHERE industry_type = ?", (industry_type,))
        if row:
            result = {
                "industry_type": row["industry_type"],
                "description": row["description"],
                "connected_load_kw": float(row["connected_load_kw"]),
                "hourly_profile": json.loads(row["hourly_profile_json"]),
                "source_note": row["source_note"],
            }

    if result is None:
        csv_path = os.path.join(DATA_DIR, "industry_benchmarks.csv")
        if os.path.exists(csv_path):
            with open(csv_path, "r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if not industry_type or row["industry_type"].lower() == industry_type.lower():
                        result = {
                            "industry_type": row["industry_type"],
                            "description": row["description"],
                            "connected_load_kw": float(row["connected_load_kw"]),
                            "hourly_profile": json.loads(row["hourly_profile_json"]),
                            "source_note": row["source_note"],
                        }
                        break

    if result is None:
        result = {
            "industry_type": "Light Manufacturing",
            "description": "Component assembly and packaging unit operating daytime shift",
            "connected_load_kw": 250.0,
            "hourly_profile": [
                0.15, 0.15, 0.15, 0.15, 0.15, 0.18, 0.25, 0.45,
                0.88, 0.92, 0.95, 0.90, 0.85, 0.90, 0.92, 0.95,
                0.90, 0.85, 0.50, 0.30, 0.20, 0.18, 0.15, 0.15,
            ],
            "source_note": "BENCHMARK ESTIMATE, not measured factory data",
        }

    with _benchmark_lock:
        _industry_benchmark_cache[cache_key] = _copy_benchmark(result)
    return _copy_benchmark(result)


def generate_hourly_yield_profile(weather_hourly=None):
    # Build 24-hour normalized solar generation (kWh per 1 kW solar) using one ML batch call.
    yield_profile = [0.0] * 24
    batch_indices = []
    batch_records = []

    if weather_hourly and len(weather_hourly) >= 24:
        for idx, item in enumerate(weather_hourly[:24]):
            irrad = float(item["model_irradiation_kwm2"])
            if irrad > 0.001:
                hour_ts = datetime.strptime(item["time"].split("+")[0], "%Y-%m-%dT%H:%M")
                batch_indices.append(idx)
                batch_records.append((hour_ts, item["temperature"], None, irrad))
    else:
        for h in range(24):
            if 6 <= h <= 18:
                irrad = 0.85 * max(0.0, 1.0 - abs(h - 12.5) / 6.0)
                batch_indices.append(h)
                batch_records.append((datetime(2020, 6, 15, h, 0), 32.0, None, irrad))

    if batch_records:
        preds = predict_ac_power_batch(batch_records)
        for idx, pred_ac in zip(batch_indices, preds):
            yield_profile[idx] = round(calculate_yield_fraction(pred_ac), 4)

    return yield_profile


def _evaluate_sizing_option(
    pct, base_capacity_kw, hourly_demand, yield_1kw_hourly,
    annual_yield_per_kw, annual_demand_kwh, grid_tariff, export_credit, cost_per_kw
):
    cap = round(base_capacity_kw * (pct / 100.0), 1)
    annual_om_rate = ASSUMPTIONS["annual_om_rate_of_capex"]
    annual_deg_rate = ASSUMPTIONS["annual_degradation_rate"]
    system_life = ASSUMPTIONS["system_life_years"]

    day_gen = sum(cap * y for y in yield_1kw_hourly)
    day_self_cons = sum(min(cap * y, d) for y, d in zip(yield_1kw_hourly, hourly_demand))
    self_cons_ratio = (day_self_cons / day_gen) if day_gen > 0 else 1.0

    year_gen = round(cap * annual_yield_per_kw, 2)
    annual_self_cons = round(year_gen * self_cons_ratio, 2)
    annual_grid_import = round(max(0.0, annual_demand_kwh - annual_self_cons), 2)
    annual_export = round(max(0.0, year_gen - annual_self_cons), 2)

    installation_cost = round(cap * cost_per_kw, 2)
    annual_om = round(installation_cost * annual_om_rate, 2)
    grid_only_cost = round(annual_demand_kwh * grid_tariff, 2)
    hybrid_cost = round(annual_om + (annual_grid_import * grid_tariff) - (annual_export * export_credit), 2)
    annual_savings = round(grid_only_cost - hybrid_cost, 2)

    payback_years = round(installation_cost / annual_savings, 2) if annual_savings > 0 else 99.0
    roi_percent = round((annual_savings / installation_cost) * 100.0, 2) if installation_cost > 0 else 0.0

    cum_gen_25yr = 0.0
    cum_savings_25yr = 0.0
    cashflow_25yr = [-round(installation_cost)]
    for yr in range(1, system_life + 1):
        yr_gen = year_gen * ((1.0 - annual_deg_rate) ** (yr - 1))
        cum_gen_25yr += yr_gen
        yr_self = min(annual_demand_kwh, yr_gen * self_cons_ratio)
        yr_imp = annual_demand_kwh - yr_self
        yr_exp = max(0.0, yr_gen - yr_self)
        yr_cost = (yr_imp * grid_tariff) + annual_om - (yr_exp * export_credit)
        cum_savings_25yr += grid_only_cost - yr_cost
        cashflow_25yr.append(round(cum_savings_25yr - installation_cost))

    net_25yr_savings = round(cum_savings_25yr - installation_cost, 2)
    t_solar = 0.0
    if cum_gen_25yr > 0:
        t_solar = round((installation_cost / cum_gen_25yr) + (annual_om / (cum_gen_25yr / system_life)), 2)

    co2_factor = ASSUMPTIONS.get("co2_emission_factor_kg_per_kwh", 0.82)
    return {
        "percentage": pct,
        "capacity_kw": cap,
        "installation_cost": installation_cost,
        "annual_om_cost": annual_om,
        "annual_generation_kwh": year_gen,
        "annual_self_consumption_kwh": annual_self_cons,
        "annual_grid_import_kwh": annual_grid_import,
        "annual_export_kwh": annual_export,
        "annual_savings": annual_savings,
        "payback_years": payback_years,
        "roi_percent": roi_percent,
        "net_25yr_savings": net_25yr_savings,
        "cashflow_25yr": cashflow_25yr,
        "t_solar_per_kwh": t_solar,
        "annual_co2_offset_tonnes": round((year_gen * co2_factor) / 1000.0, 1),
    }


def _choose_recommendation(best_hybrid, solar_max):
    chosen = solar_max if solar_max["net_25yr_savings"] > best_hybrid["net_25yr_savings"] else best_hybrid
    option_name = "SOLAR-MAX" if chosen is solar_max else "HYBRID"

    if chosen["payback_years"] <= 7.0 and chosen["annual_savings"] > 0:
        summary = (
            f"Recommend {option_name} system ({chosen['capacity_kw']} kW). "
            f"Payback period is {chosen['payback_years']} years with estimated annual savings of Rs {chosen['annual_savings']:,.2f}."
        )
        return option_name, summary, chosen

    if chosen["payback_years"] > 10.0 or chosen["annual_savings"] <= 0:
        summary = (
            "No solar installation is recommended at this time. "
            f"Evaluated solar payback extends beyond 10 years ({chosen['payback_years']} years) under current conditions. Continue using utility grid supply."
        )
        return "GRID ONLY", summary, chosen

    summary = (
        f"Recommend HYBRID installation ({best_hybrid['capacity_kw']} kW) with caution. "
        f"Payback is moderate at {best_hybrid['payback_years']} years."
    )
    return "HYBRID (Marginal)", summary, chosen


def _build_comparison_option(name, grid_annual_cost, eval_row):
    return {
        "name": name,
        "percentage": eval_row["percentage"],
        "capacity_kw": eval_row["capacity_kw"],
        "installation_cost": eval_row["installation_cost"],
        "annual_cost": round(grid_annual_cost - eval_row["annual_savings"], 2),
        "annual_savings": eval_row["annual_savings"],
        "payback_years": eval_row["payback_years"],
        "roi_percent": eval_row["roi_percent"],
        "cost_per_kwh": eval_row["t_solar_per_kwh"],
        "net_25yr_savings": eval_row["net_25yr_savings"],
        "cashflow_25yr": eval_row["cashflow_25yr"],
    }


def run_feasibility_analysis(location_info, weather_data=None, industry_type=None, connected_load_kw=None, log_to_db=False):
    lat = float(location_info.get("latitude", 17.3850))
    lon = float(location_info.get("longitude", 78.4867))
    location_name = location_info.get("city", "Detected Location")
    state_name = location_info.get("state", "Telangana")

    tariff_data = get_tariff_for_state(state_name)
    grid_tariff = float(tariff_data["energy_charge_per_kwh"])
    export_credit = float(tariff_data.get("export_credit_per_kwh") or 0.0)
    cost_per_kw = get_cost_per_kw()

    industry = get_industry_benchmark(industry_type)
    connected_load = float(connected_load_kw) if (connected_load_kw is not None and float(connected_load_kw) > 0) else float(industry["connected_load_kw"])

    hourly_demand = [round(connected_load * f, 2) for f in industry["hourly_profile"]]
    daily_demand_kwh = round(sum(hourly_demand), 2)
    annual_demand_kwh = round(daily_demand_kwh * 365, 2)

    solar_pot = fetch_solar_potential(lat, lon, log_to_db=False)
    psh = float(solar_pot["annual_average_peak_sun_hours"])
    monthly_psh = solar_pot["monthly_radiation_kwh_m2_day"]

    pr = ASSUMPTIONS["performance_ratio"]
    base_capacity_kw = round(daily_demand_kwh / (psh * pr), 1)
    weather_hourly = weather_data.get("hourly") if weather_data else None
    yield_1kw_hourly = generate_hourly_yield_profile(weather_hourly)
    daily_1kw_kwh = sum(yield_1kw_hourly)

    month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    month_keys = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    annual_yield_per_kw = round(
        sum(daily_1kw_kwh * ((monthly_psh.get(mk, psh) / psh) if psh > 0 else 1.0) * d for d, mk in zip(month_days, month_keys)),
        1,
    )

    evaluations = {
        str(pct): _evaluate_sizing_option(
            pct, base_capacity_kw, hourly_demand, yield_1kw_hourly,
            annual_yield_per_kw, annual_demand_kwh, grid_tariff, export_credit, cost_per_kw,
        )
        for pct in (25, 50, 75, 100)
    }

    best_hybrid = evaluations[max(("25", "50", "75"), key=lambda k: evaluations[k]["net_25yr_savings"])]
    solar_max = evaluations["100"]

    grid_annual_cost = round(annual_demand_kwh * grid_tariff, 2)
    grid_only_option = {
        "name": "GRID ONLY",
        "capacity_kw": 0.0,
        "installation_cost": 0.0,
        "annual_cost": grid_annual_cost,
        "annual_savings": 0.0,
        "payback_years": 0.0,
        "roi_percent": 0.0,
        "cost_per_kwh": grid_tariff,
        "net_25yr_savings": 0.0,
    }
    hybrid_option = _build_comparison_option(f"HYBRID ({best_hybrid['percentage']}% Sizing)", grid_annual_cost, best_hybrid)
    solar_max_option = _build_comparison_option("SOLAR-MAX (100% Sizing)", grid_annual_cost, solar_max)

    recommendation, rec_summary, chosen_solar = _choose_recommendation(best_hybrid, solar_max)
    is_grid_only = recommendation == "GRID ONLY"

    if tariff_data.get("is_fallback"):
        confidence, confidence_reason = "Low", "State tariff rate unavailable; using national industrial benchmark fallback assumption."
    elif weather_data and weather_data.get("source_label") == "LIVE API":
        confidence, confidence_reason = "High", "Live weather forecast, SERC industrial tariff schedule, and NASA POWER climatology were used."
    else:
        confidence, confidence_reason = "Medium", "SERC industrial tariff schedule combined with regional benchmark solar radiation."

    if log_to_db:
        insert_row("energy_analysis", {
            "location": location_name[:150],
            "state": state_name[:100],
            "industry_type": industry["industry_type"][:100],
            "estimated_daily_demand_kwh": daily_demand_kwh,
            "recommended_capacity_kw": 0.0 if is_grid_only else chosen_solar["capacity_kw"],
            "annual_solar_generation_kwh": 0.0 if is_grid_only else chosen_solar["annual_generation_kwh"],
            "grid_cost": grid_annual_cost,
            "hybrid_cost": hybrid_option["annual_cost"],
            "solar_cost": 0.0 if is_grid_only else chosen_solar["installation_cost"],
            "annual_savings": 0.0 if is_grid_only else chosen_solar["annual_savings"],
            "installation_cost": 0.0 if is_grid_only else chosen_solar["installation_cost"],
            "roi_percent": 0.0 if is_grid_only else chosen_solar["roi_percent"],
            "payback_years": 0.0 if is_grid_only else min(99.9, chosen_solar["payback_years"]),
            "recommendation": recommendation,
            "confidence": confidence,
            "created_at": datetime.now(),
        })

    return {
        "inputs": {
            "location": location_name,
            "state": state_name,
            "latitude": lat,
            "longitude": lon,
            "industry_type": industry["industry_type"],
            "industry_description": industry["description"],
            "connected_load_kw": connected_load,
            "grid_tariff_per_kwh": grid_tariff,
            "export_credit_per_kwh": export_credit,
            "capital_cost_per_kw": cost_per_kw,
            "peak_sun_hours": psh,
            "performance_ratio": pr,
            "system_life_years": ASSUMPTIONS["system_life_years"],
            "tariff_source": tariff_data.get("source_name", ""),
        },
        "intermediate_calculations": {
            "daily_demand_kwh": daily_demand_kwh,
            "base_100pct_capacity_kw": base_capacity_kw,
            "annual_yield_per_kw": annual_yield_per_kw,
        },
        "system_sizes_evaluated": evaluations,
        "options_comparison": {
            "grid_only": grid_only_option,
            "hybrid": hybrid_option,
            "solar_max": solar_max_option,
        },
        "recommendation": {
            "decision": recommendation,
            "summary": rec_summary,
            "recommended_capacity_kw": 0.0 if is_grid_only else chosen_solar["capacity_kw"],
            "payback_years": None if is_grid_only else chosen_solar["payback_years"],
            "annual_savings": 0.0 if is_grid_only else chosen_solar["annual_savings"],
            "roi_percent": 0.0 if is_grid_only else chosen_solar["roi_percent"],
            "annual_co2_offset_tonnes": 0.0 if is_grid_only else chosen_solar["annual_co2_offset_tonnes"],
            "confidence": confidence,
            "confidence_reason": confidence_reason,
        },
    }


def compute_states_comparison():
    # Rank Indian states by industrial solar payback period for a 100 kW reference system.
    global _states_cache, _states_cache_expires_at
    now = time.monotonic()
    with _benchmark_lock:
        if _states_cache is not None and now < _states_cache_expires_at:
            return {**_states_cache, "ranked_states": [dict(r) for r in _states_cache["ranked_states"]]}

    cost_per_kw = get_cost_per_kw()
    tariffs = get_all_tariffs()
    ref_kw = 100.0

    def _fetch_psh(t):
        coords = STATE_LOCATIONS.get(t["state"], {"lat": 20.5937, "lon": 78.9629})
        return fetch_solar_potential(coords["lat"], coords["lon"], log_to_db=False)["annual_average_peak_sun_hours"]

    with ThreadPoolExecutor(max_workers=15) as pool:
        psh_values = list(pool.map(_fetch_psh, tariffs))

    results = []
    for t, psh in zip(tariffs, psh_values):
        annual_yield = round(psh * 365 * ASSUMPTIONS["performance_ratio"], 1)
        tariff_val = t["energy_charge_per_kwh"]
        row = {
            "state": t["state"],
            "discom": t["discom"],
            "tariff_per_kwh": tariff_val,
            "tariff_status": f"Rs {tariff_val:.2f}/kWh" if tariff_val is not None else "NOT FOUND",
            "annual_solar_yield_per_kw": annual_yield,
            "annual_savings": None,
            "payback_years": None,
            "source_url": t.get("source_url", ""),
        }
        if tariff_val is not None:
            annual_savings = ref_kw * annual_yield * tariff_val - (ref_kw * cost_per_kw * ASSUMPTIONS["annual_om_rate_of_capex"])
            payback = (ref_kw * cost_per_kw) / annual_savings if annual_savings > 0 else 99.0
            row["annual_savings"] = round(annual_savings, 2)
            row["payback_years"] = round(payback, 2)
        results.append(row)

    valid = sorted([r for r in results if r["payback_years"] is not None], key=lambda x: x["payback_years"])
    missing = [r for r in results if r["payback_years"] is None]
    ranked = valid + missing
    for idx, item in enumerate(ranked):
        item["rank"] = idx + 1 if item["payback_years"] is not None else "-"

    result = {
        "reference_system_kw": ref_kw,
        "cost_per_kw": cost_per_kw,
        "ranked_states": ranked,
    }
    with _benchmark_lock:
        _states_cache = result
        _states_cache_expires_at = time.monotonic() + STATES_CACHE_TTL_SECONDS
    return {**result, "ranked_states": [dict(r) for r in ranked]}
