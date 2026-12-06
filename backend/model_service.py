# Machine learning service for solar power generation prediction.

import math
import os
from datetime import datetime
import joblib
import pandas as pd
from config import ASSUMPTIONS, MODELS_DIR

MODEL_PATH = os.path.join(MODELS_DIR, "random_forest.pkl")
_model = None

MODEL_METRICS = {
    "academic_note": "MAE, RMSE, and R2 are evaluation metrics used to measure error and variance explanation. They are not predictive models.",
    "models_comparison": [
        {"model": "Linear Regression", "mae": 1391.99, "rmse": 2242.86, "r2": 0.9008},
        {"model": "Tuned Ridge", "mae": 1388.15, "rmse": 2237.00, "r2": 0.9013},
        {"model": "Tuned Lasso", "mae": 1391.99, "rmse": 2242.86, "r2": 0.9008},
        {"model": "Tuned Support Vector Regressor (SVR)", "mae": 1185.16, "rmse": 2218.30, "r2": 0.9030},
        {"model": "Tuned Random Forest (Selected)", "mae": 556.44, "rmse": 1479.31, "r2": 0.9568},
    ],
    "final_test_evaluation": {
        "model": "Random Forest Regressor Pipeline",
        "test_dataset": "Unseen test split records (dates >= 2020-06-12 21:30, 978 records)",
        "mae": 583.88,
        "rmse": 1582.85,
        "r2_score": 0.9499,
        "explanation": "Continuous solar generation curve matching sunlight intensity and panel thermal effects using 5 environmental and cyclic time features, achieving 94.99% variance explanation.",
        "features": [
            "TIME_SIN (Cyclic time feature: sin(2*pi*min/1440))",
            "TIME_COS (Cyclic time feature: cos(2*pi*min/1440))",
            "AMBIENT_TEMPERATURE (Deg C)",
            "MODULE_TEMPERATURE (Deg C, estimated via regression for live forecast)",
            "IRRADIATION (kW/m2, converted from API W/m2)",
        ],
        "hyperparameters": {
            "n_estimators": 150,
            "max_depth": 15,
            "min_samples_split": 2,
            "min_samples_leaf": 2,
            "max_features": "sqrt",
            "random_state": 42,
        },
    },
}


def get_model():
    global _model
    if _model is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Model file not found at {MODEL_PATH}")
        _model = joblib.load(MODEL_PATH)
    return _model


def parse_time_str(time_str, default_h=12, default_m=0):
    if time_str and ":" in str(time_str):
        parts = str(time_str).strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        return h, m
    return default_h, default_m


def to_kw_per_m2(irrad_val):
    val = float(irrad_val)
    return val / 1000.0 if val > 5.0 else val


def is_nighttime(hour, minute=0):
    return (hour < 6) or (hour == 18 and minute >= 45) or (hour >= 19)


def estimate_module_temperature(ambient_temperature, irradiation):
    if irradiation <= 0.0001:
        return float(ambient_temperature)
    reg = ASSUMPTIONS["module_temp_regression"]
    est = reg["intercept"] + (reg["coef_ambient"] * ambient_temperature) + (reg["coef_irradiation"] * irradiation)
    return max(float(ambient_temperature), float(est))


def predict_ac_power(timestamp, ambient_temperature, module_temperature=None, irradiation=0.0):
    # Predict AC power (kW) using ['TIME_SIN', 'TIME_COS', 'AMBIENT_TEMPERATURE', 'MODULE_TEMPERATURE', 'IRRADIATION'].
    model = get_model()
    hour, minute = timestamp.hour, timestamp.minute
    if is_nighttime(hour, minute) or irradiation <= 0.0001:
        return 0.0

    minutes = hour * 60 + minute
    if module_temperature is None:
        module_temperature = estimate_module_temperature(ambient_temperature, irradiation)

    input_df = pd.DataFrame([{
        "TIME_SIN": math.sin(2.0 * math.pi * minutes / 1440.0),
        "TIME_COS": math.cos(2.0 * math.pi * minutes / 1440.0),
        "AMBIENT_TEMPERATURE": float(ambient_temperature),
        "MODULE_TEMPERATURE": float(module_temperature),
        "IRRADIATION": float(irradiation),
    }])
    return float(max(0.0, model.predict(input_df)[0]))


def calculate_yield_fraction(predicted_ac):
    reference_peak = ASSUMPTIONS.get("reference_peak_ac_kw", 29150.21)
    if reference_peak <= 0:
        return 0.0
    return min(1.0, max(0.0, predicted_ac / reference_peak))


def predict_hourly_forecast(hourly_weather, capacity_kw):
    # Predict next 48-hour generation scaled to target factory capacity.
    predictions = []
    for item in hourly_weather:
        amb_temp = float(item["temperature"])
        irrad = float(item["model_irradiation_kwm2"])
        time_str = item["time"]
        h, m = parse_time_str(time_str.split("T")[1])
        mod_temp = estimate_module_temperature(amb_temp, irrad)
        pred_raw = predict_ac_power(datetime(2020, 6, 15, h, m), amb_temp, mod_temp, irrad)
        yield_frac = calculate_yield_fraction(pred_raw)
        predictions.append({
            "time": time_str,
            "hour": h,
            "ambient_temp": amb_temp,
            "module_temp_estimated": round(mod_temp, 1),
            "irradiation_kwm2": irrad,
            "radiation_wm2": item["radiation_wm2"],
            "yield_fraction_per_kw": round(yield_frac, 4),
            "predicted_kw": round(yield_frac * capacity_kw, 2),
        })
    return predictions


def predict_single_point(ambient_temp, irradiation_raw, hour, minute, capacity_kw, module_temp=None):
    # Predict output for one custom environmental operating point.
    irrad_kwm2 = to_kw_per_m2(irradiation_raw)
    is_night = is_nighttime(hour, minute)
    is_custom_mod = module_temp is not None and str(module_temp).strip() not in {"", "null", "undefined"}

    if is_custom_mod:
        mod_temp = float(module_temp)
    elif is_night or irrad_kwm2 <= 0.0001:
        mod_temp = ambient_temp
    else:
        mod_temp = estimate_module_temperature(ambient_temp, irrad_kwm2)

    if is_night or irrad_kwm2 <= 0.0001:
        irrad_kwm2 = 0.0
        predicted_utility_ac = 0.0
        yield_frac = 0.0
        predicted_system_ac = 0.0
    else:
        predicted_utility_ac = predict_ac_power(datetime(2020, 6, 15, hour, minute), ambient_temp, mod_temp, irrad_kwm2)
        yield_frac = calculate_yield_fraction(predicted_utility_ac)
        predicted_system_ac = round(yield_frac * capacity_kw, 2)

    return {
        "hour": hour,
        "minute": minute,
        "time_str": f"{hour:02d}:{minute:02d}",
        "is_night": is_night,
        "ambient_temp": round(ambient_temp, 1),
        "module_temp": round(mod_temp, 1),
        "is_custom_module_temp": is_custom_mod,
        "irradiation_kwm2": round(irrad_kwm2, 4),
        "irradiation_wm2": round(irrad_kwm2 * 1000.0, 1),
        "capacity_kw": capacity_kw,
        "predicted_system_ac_kw": predicted_system_ac,
        "predicted_utility_ac_kw": round(predicted_utility_ac, 2),
        "yield_fraction_per_kw": round(yield_frac, 4),
    }
