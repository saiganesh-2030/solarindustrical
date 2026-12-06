# Solar generation deviation analysis service.

import os
import threading
from datetime import datetime
import pandas as pd
from config import ASSUMPTIONS, DATA_DIR
from model_service import predict_ac_power, predict_ac_power_batch

_cached_test_df = None
_replay_lock = threading.Lock()
_replay_cache = {}


def classify_deviation(actual, predicted, threshold, irradiation):
    deviation = actual - predicted
    abs_dev = abs(deviation)

    if irradiation >= 0.25 and actual <= 50.0 and predicted >= 1000.0:
        return "Possible sensor issue", deviation, abs_dev
    if abs_dev > threshold:
        return ("Unusual underperformance" if deviation < 0 else "Unusual overperformance"), deviation, abs_dev
    return "Normal", deviation, abs_dev


def evaluate_manual_deviation(
    actual_kw=0.0, ambient_temp=30.0,
    irradiation_kwm2=0.75, hour=12, minute=0, module_temp=None,
):
    threshold = ASSUMPTIONS.get("deviation_threshold_kw", 1321.80)
    pred_kw = predict_ac_power(
        timestamp=datetime(2020, 6, 15, int(hour), int(minute)),
        ambient_temperature=ambient_temp,
        module_temperature=module_temp,
        irradiation=irradiation_kwm2,
    )
    status, dev, abs_dev = classify_deviation(actual_kw, pred_kw, threshold, irradiation_kwm2)
    dev_pct = round(((actual_kw - pred_kw) / pred_kw) * 100.0, 1) if pred_kw > 20.0 else 0.0

    if status == "Normal":
        explanation = f"Output is within normal range ({abs_dev:.1f} kW difference, below {threshold:.2f} kW threshold)."
    elif status == "Unusual underperformance":
        explanation = f"Actual output is {abs_dev:.1f} kW below expected ({abs(dev_pct):.1f}% lower), exceeding the {threshold:.2f} kW threshold."
    elif status == "Unusual overperformance":
        explanation = f"Actual output is {abs_dev:.1f} kW above expected (+{dev_pct:.1f}% higher), exceeding the {threshold:.2f} kW threshold."
    else:
        explanation = f"Sunlight is strong ({irradiation_kwm2:.2f} kW/m2, expected {pred_kw:.1f} kW) while measured output is near zero ({actual_kw:.1f} kW)."

    return {
        "hour": int(hour),
        "minute": int(minute),
        "time_str": f"{int(hour):02d}:{int(minute):02d}",
        "ambient_temp": float(ambient_temp),
        "irradiation_kwm2": float(irradiation_kwm2),
        "actual_kw": round(float(actual_kw), 2),
        "predicted_kw": round(float(pred_kw), 2),
        "deviation_kw": round(float(dev), 2),
        "abs_deviation_kw": round(float(abs_dev), 2),
        "deviation_percent": dev_pct,
        "threshold_kw": threshold,
        "status": status,
        "is_unusual": status != "Normal",
        "explanation": explanation,
    }


def _get_test_daytime_df():
    global _cached_test_df
    if _cached_test_df is None:
        csv_path = os.path.join(DATA_DIR, "combined_merged.csv")
        if not os.path.exists(csv_path):
            return None
        df = pd.read_csv(csv_path, usecols=["DATE_TIME", "AMBIENT_TEMPERATURE", "MODULE_TEMPERATURE", "IRRADIATION", "AC_POWER"])
        df["DATE_TIME"] = pd.to_datetime(df["DATE_TIME"])
        sub = df[df["DATE_TIME"] >= "2020-06-13"].sort_values("DATE_TIME")
        _cached_test_df = sub[(sub["DATE_TIME"].dt.hour >= 6) & (sub["DATE_TIME"].dt.hour <= 18)].copy()
    return _cached_test_df


def run_deviation_replay(limit=60):
    with _replay_lock:
        cached = _replay_cache.get(limit)
        if cached is not None:
            return {
                **cached,
                "summary": dict(cached["summary"]),
                "records": list(cached["records"]),
            }

    daytime_all = _get_test_daytime_df()
    if daytime_all is None:
        return {"error": "Dataset file combined_merged.csv not found", "records": []}

    threshold = ASSUMPTIONS.get("deviation_threshold_kw", 1321.80)
    rows = daytime_all.head(limit).to_dict("records")

    # Batch predict all replay rows in one call so chart load stays instant.
    batch_inputs = [
        (r["DATE_TIME"], float(r["AMBIENT_TEMPERATURE"]), float(r["MODULE_TEMPERATURE"]), float(r["IRRADIATION"]))
        for r in rows
    ]
    preds = predict_ac_power_batch(batch_inputs)

    records = []
    counts = {"Normal": 0, "Unusual underperformance": 0, "Unusual overperformance": 0, "Possible sensor issue": 0}

    for r, pred in zip(rows, preds):
        ts = r["DATE_TIME"]
        irrad = float(r["IRRADIATION"])
        actual = float(r["AC_POWER"])
        status, dev, _ = classify_deviation(actual, pred, threshold, irrad)
        counts[status] += 1

        records.append({
            "timestamp": ts.strftime("%Y-%m-%d %H:%M"),
            "irradiation_kwm2": round(irrad, 4),
            "actual_kw": round(actual, 2),
            "predicted_kw": round(pred, 2),
            "deviation_kw": round(dev, 2),
            "deviation_percent": round(((actual - pred) / pred) * 100.0, 1) if pred > 50.0 else 0.0,
            "threshold_kw": threshold,
            "status": status,
            "is_unusual": status != "Normal",
        })

    unusual_total = counts["Unusual underperformance"] + counts["Unusual overperformance"] + counts["Possible sensor issue"]
    result = {
        "threshold_kw": threshold,
        "total_records_replayed": len(records),
        "summary": {
            "normal": counts["Normal"],
            "unusual_underperformance": counts["Unusual underperformance"],
            "unusual_overperformance": counts["Unusual overperformance"],
            "possible_sensor_issues": counts["Possible sensor issue"],
            "total_unusual": unusual_total,
        },
        "source_label": "HISTORICAL API",
        "records": records,
    }
    with _replay_lock:
        _replay_cache[limit] = result
    return {
        **result,
        "summary": dict(result["summary"]),
        "records": list(result["records"]),
    }
