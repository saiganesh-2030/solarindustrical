# FastAPI REST API server for the Industrial Solar Power Prediction System.

import os
import sys
from typing import Optional
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import BASE_DIR
from database import clear_history_table, delete_history_row, get_history_snapshot, init_db, insert_row
from deviation_service import evaluate_manual_deviation, run_deviation_replay
from feasibility_engine import compute_states_comparison, run_feasibility_analysis
from location_service import get_location_from_ip, reverse_geocode_nominatim, search_locations_open_meteo
from model_service import MODEL_METRICS, get_model, parse_time_str, predict_hourly_forecast, predict_single_point, to_kw_per_m2
from solar_potential_service import fetch_solar_potential
from weather_service import fetch_weather

FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

app = FastAPI(title="Industrial Solar Power Prediction System")
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_static_cache_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/css/", "/js/")):
        response.headers["Cache-Control"] = "public, max-age=86400"
    return response

try:
    init_db()
except Exception as e:
    print(f"[Startup Notice] Database initialization skipped: {e}")

try:
    get_model()
except Exception as e:
    print(f"[Startup Notice] ML model preload skipped: {e}")


def _should_save(save):
    return str(save or "0").strip().lower() in {"1", "true", "yes"}


@app.get("/api/location")
def api_location(lat: Optional[str] = None, lon: Optional[str] = None, search: Optional[str] = None):
    try:
        if search:
            return {"status": "success", "results": search_locations_open_meteo(search), "source_label": "LIVE API"}

        if lat and lon:
            lat_f, lon_f = float(lat), float(lon)
            rev = reverse_geocode_nominatim(lat_f, lon_f)
            return {
                "status": "success",
                "latitude": lat_f,
                "longitude": lon_f,
                "city": rev.get("city", "Detected Location"),
                "state": rev.get("state", "Telangana"),
                "country": rev.get("country", "India"),
                "detection_method": "Browser GPS / Geolocation",
                "source_label": rev.get("source_label", "LIVE API"),
            }

        return {"status": "success", **get_location_from_ip()}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e), "source_label": "ASSUMPTION"}, status_code=500)


@app.get("/api/weather")
def api_weather(lat: float = 17.3850, lon: float = 78.4867, city: str = "Hyderabad", state: str = "Telangana", save: str = "0"):
    try:
        return {"status": "success", "data": fetch_weather(lat, lon, city, state, log_to_db=_should_save(save))}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e), "source_label": "Data unavailable"}, status_code=500)


@app.get("/api/solar-potential")
def api_solar_potential(lat: float = 17.3850, lon: float = 78.4867, save: str = "0"):
    try:
        return {"status": "success", "data": fetch_solar_potential(lat, lon, log_to_db=_should_save(save))}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e), "source_label": "Data unavailable"}, status_code=500)


@app.get("/api/prediction")
def api_prediction(
    lat: float = 17.3850,
    lon: float = 78.4867,
    city: str = "Hyderabad",
    state: str = "Telangana",
    capacity: float = 100.0,
    save: str = "0",
):
    try:
        weather_res = fetch_weather(lat, lon, city, state, log_to_db=False)
        predictions = predict_hourly_forecast(weather_res.get("hourly", []), capacity)
        total_24h = round(sum(p["predicted_kw"] for p in predictions[:24]), 2)
        total_48h = round(sum(p["predicted_kw"] for p in predictions), 2)

        if _should_save(save):
            insert_row("prediction_logs", {
                "endpoint": "/api/prediction",
                "latitude": lat,
                "longitude": lon,
                "capacity_kw": capacity,
                "predicted_value": total_24h,
                "details": f"{city}, {state} | 48h total: {total_48h} kWh",
            })

        return {
            "status": "success",
            "capacity_kw": capacity,
            "total_predicted_24h_kwh": total_24h,
            "source_label": "MODEL PREDICTION",
            "hourly_predictions": predictions,
        }
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e), "source_label": "Data unavailable"}, status_code=500)


@app.get("/api/feasibility")
def api_feasibility(
    lat: float = 17.3850,
    lon: float = 78.4867,
    city: str = "Hyderabad",
    state: str = "Telangana",
    industry: str = "Light Manufacturing",
    connected_load_kw: Optional[str] = None,
    capacity: Optional[str] = None,
    save: str = "0",
):
    try:
        load_param = connected_load_kw or capacity
        custom_load = float(load_param) if load_param not in (None, "", "null", "undefined") else None
        location_info = {"latitude": lat, "longitude": lon, "city": city, "state": state}
        weather_res = fetch_weather(lat, lon, city, state, log_to_db=False)
        analysis = run_feasibility_analysis(
            location_info, weather_res, industry, connected_load_kw=custom_load, log_to_db=_should_save(save)
        )
        return {"status": "success", "data": analysis}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e), "source_label": "Data unavailable"}, status_code=500)


@app.get("/api/states-comparison")
def api_states_comparison():
    try:
        return {"status": "success", **compute_states_comparison()}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


@app.get("/api/deviation")
def api_deviation(limit: int = 60):
    try:
        return {"status": "success", "data": run_deviation_replay(limit)}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


@app.get("/api/check-deviation")
def api_check_deviation(
    actual_kw: float = 0.0,
    ambient_temp: float = 30.0,
    irradiation: float = 0.75,
    time_str: Optional[str] = None,
    hour: int = 12,
    minute: int = 0,
    module_temp: Optional[str] = None,
):
    try:
        h, m = parse_time_str(time_str, hour, minute)
        mod_temp = float(module_temp) if module_temp is not None and module_temp.strip() != "" else None
        result = evaluate_manual_deviation(actual_kw, ambient_temp, to_kw_per_m2(irradiation), h, m, mod_temp)
        return {"status": "success", "data": result, "source_label": "MODEL EVALUATION"}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


@app.get("/api/single-predict")
def api_single_predict(
    ambient_temp: float = 30.0,
    irradiation: float = 0.75,
    time_str: Optional[str] = None,
    hour: int = 12,
    minute: int = 0,
    capacity_kw: float = 100.0,
    module_temp: Optional[str] = None,
    save: str = "0",
):
    try:
        h, m = parse_time_str(time_str, hour, minute)
        result = predict_single_point(ambient_temp, irradiation, h, m, capacity_kw, module_temp)

        if _should_save(save):
            insert_row("prediction_logs", {
                "endpoint": "/api/single-predict",
                "capacity_kw": capacity_kw,
                "predicted_value": result["predicted_system_ac_kw"],
                "details": f"time={result['time_str']}, temp={result['ambient_temp']}C, irrad={int(round(result['irradiation_wm2']))}W/m2",
            })

        return {"status": "success", **result, "source_label": "MODEL PREDICTION"}
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


@app.get("/api/model-metrics")
def api_model_metrics():
    return {"status": "success", **MODEL_METRICS, "source_label": "MODEL PREDICTION"}


@app.get("/api/history")
def api_history(limit: int = 20):
    return get_history_snapshot(limit=limit)


@app.delete("/api/history/{table_name}/{row_id}")
def api_delete_history_row(table_name: str, row_id: int):
    try:
        removed = delete_history_row(table_name, row_id)
    except ValueError as err:
        return JSONResponse({"status": "error", "message": str(err)}, status_code=400)
    if not removed:
        return JSONResponse({"status": "error", "message": "Record not found"}, status_code=404)
    return {"status": "success", "table": table_name, "deleted_id": row_id}


@app.delete("/api/history/{table_name}")
def api_clear_history_table(table_name: str):
    try:
        deleted_count = clear_history_table(table_name)
    except ValueError as err:
        return JSONResponse({"status": "error", "message": str(err)}, status_code=400)
    return {"status": "success", "table": table_name, "deleted_count": deleted_count}


app.mount("/css", StaticFiles(directory=os.path.join(FRONTEND_DIR, "css")), name="css")
app.mount("/js", StaticFiles(directory=os.path.join(FRONTEND_DIR, "js")), name="js")


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/{path:path}")
def serve_pages(path: str):
    if path == "api" or path.startswith("api/"):
        return JSONResponse({"status": "error", "message": "API endpoint not found"}, status_code=404)

    frontend_root = os.path.abspath(FRONTEND_DIR)
    for candidate in (path, f"{path}.html"):
        resolved = os.path.abspath(os.path.join(FRONTEND_DIR, candidate))
        if resolved.startswith(frontend_root + os.sep) and os.path.isfile(resolved):
            return FileResponse(resolved)

    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    print(f"Starting Industrial Solar System API on port {port}...")
    uvicorn.run(app, host="0.0.0.0", port=port)
