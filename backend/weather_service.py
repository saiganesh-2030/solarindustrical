# Live weather and 48-hour forecast service using Open-Meteo API.

from datetime import datetime
import httpx
from config import API_URLS, HTTP_HEADERS
from database import fetch_one, insert_row

_latest_weather_cache = None
_WEATHER_FIELDS = [
    "temperature_2m",
    "relative_humidity_2m",
    "cloud_cover",
    "wind_speed_10m",
    "precipitation",
    "shortwave_radiation",
]


def compute_suitability_score(avg_temp, avg_cloud, total_rain, avg_radiation):
    # Compute solar weather suitability score (0 to 100) across radiation, clouds, rain, and temperature.
    rad_pts = min(40.0, (avg_radiation / 800.0) * 40.0)
    cloud_pts = max(0.0, 30.0 - (avg_cloud / 100.0 * 30.0))
    rain_pts = max(0.0, 15.0 - min(total_rain, 15.0))

    if 20.0 <= avg_temp <= 30.0:
        temp_pts = 15.0
    elif avg_temp < 20.0:
        temp_pts = max(5.0, 15.0 - (20.0 - avg_temp) * 0.5)
    else:
        temp_pts = max(3.0, 15.0 - (avg_temp - 30.0) * 0.8)

    total_score = round(rad_pts + cloud_pts + rain_pts + temp_pts, 1)

    if total_score >= 80:
        category, summary = "Excellent", "Clear skies with strong solar irradiance and favorable operating temperatures."
    elif total_score >= 60:
        category, summary = "Good", "Moderate sunshine with minor cloud interference; solid generation expected."
    elif total_score >= 40:
        category, summary = "Moderate", "High cloud cover or elevated heat derating; reduced output expected."
    else:
        category, summary = "Poor", "Heavy cloudiness or rainfall substantially limiting panel generation."

    return {
        "score": total_score,
        "category": category,
        "summary": summary,
    }


def _build_synthetic_hourly(base_temp):
    today = datetime.now().strftime("%Y-%m-%d")
    hourly = []
    for h in range(24):
        rad_wm2 = round(850.0 * max(0.0, 1.0 - abs(h - 12.5) / 6.0), 1) if 6 <= h <= 18 else 0.0
        hourly.append({
            "time": f"{today}T{h:02d}:00",
            "temperature": round(base_temp - 4.0 + (rad_wm2 / 850.0 * 6.0), 1),
            "humidity": 50.0,
            "cloud_cover": 15.0,
            "wind_speed": 3.0,
            "precipitation": 0.0,
            "radiation_wm2": rad_wm2,
            "model_irradiation_kwm2": round(rad_wm2 / 1000.0, 4),
        })
    return hourly


def fetch_weather(latitude, longitude, location_name="Detected Location", state_name="Telangana", log_to_db=True):
    global _latest_weather_cache
    location_name = str(location_name or "Detected Location")
    state_name = str(state_name or "Telangana")

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": _WEATHER_FIELDS,
        "hourly": _WEATHER_FIELDS,
        "timezone": "auto",
        "forecast_days": 2,
    }

    try:
        resp = httpx.get(API_URLS["weather_forecast"], params=params, headers=HTTP_HEADERS, timeout=6.0)
        if resp.status_code == 200:
            raw = resp.json()
            curr = raw.get("current", {})
            hourly = raw.get("hourly", {})
            times = hourly.get("time", [])[:48]

            hourly_list = []
            for i, ts in enumerate(times):
                rad_wm2 = float(hourly.get("shortwave_radiation", [0])[i] or 0.0)
                hourly_list.append({
                    "time": ts,
                    "temperature": float(hourly.get("temperature_2m", [0])[i] or 0.0),
                    "humidity": float(hourly.get("relative_humidity_2m", [0])[i] or 0.0),
                    "cloud_cover": float(hourly.get("cloud_cover", [0])[i] or 0.0),
                    "wind_speed": float(hourly.get("wind_speed_10m", [0])[i] or 0.0),
                    "precipitation": float(hourly.get("precipitation", [0])[i] or 0.0),
                    "radiation_wm2": rad_wm2,
                    "model_irradiation_kwm2": round(rad_wm2 / 1000.0, 4),
                })

            current_rad_wm2 = float(curr.get("shortwave_radiation", 0.0) or 0.0)
            current_weather = {
                "temperature": float(curr.get("temperature_2m", 28.0)),
                "humidity": float(curr.get("relative_humidity_2m", 50.0)),
                "cloud_cover": float(curr.get("cloud_cover", 20.0)),
                "wind_speed": float(curr.get("wind_speed_10m", 3.5)),
                "precipitation": float(curr.get("precipitation", 0.0)),
                "solar_radiation_wm2": current_rad_wm2,
                "model_irradiation_kwm2": round(current_rad_wm2 / 1000.0, 4),
                "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "source": "Open-Meteo API",
                "source_label": "LIVE API",
            }

            daytime = [h for h in hourly_list[:24] if h["radiation_wm2"] > 10.0]
            if daytime:
                avg_temp = sum(h["temperature"] for h in daytime) / len(daytime)
                avg_cloud = sum(h["cloud_cover"] for h in daytime) / len(daytime)
                avg_rad = sum(h["radiation_wm2"] for h in daytime) / len(daytime)
                tot_rain = sum(h["precipitation"] for h in hourly_list[:24])
            else:
                avg_temp = current_weather["temperature"]
                avg_cloud = current_weather["cloud_cover"]
                avg_rad = max(350.0, current_weather["solar_radiation_wm2"])
                tot_rain = current_weather["precipitation"]

            result = {
                "location": location_name,
                "state": state_name,
                "latitude": latitude,
                "longitude": longitude,
                "current": current_weather,
                "hourly": hourly_list,
                "suitability": compute_suitability_score(avg_temp, avg_cloud, tot_rain, avg_rad),
                "source_label": "LIVE API",
            }
            _latest_weather_cache = result

            if log_to_db:
                insert_row("weather_records", {
                    "location": location_name[:150],
                    "state": state_name[:100],
                    "latitude": latitude,
                    "longitude": longitude,
                    "temperature": current_weather["temperature"],
                    "humidity": current_weather["humidity"],
                    "cloud_cover": current_weather["cloud_cover"],
                    "wind_speed": current_weather["wind_speed"],
                    "precipitation": current_weather["precipitation"],
                    "solar_radiation": current_weather["solar_radiation_wm2"],
                    "source": "Open-Meteo API",
                    "fetched_at": datetime.now(),
                })
            return result
    except Exception as e:
        print(f"[Weather Warning] Live weather API request failed: {e}")

    cached_db = fetch_one(
        "SELECT * FROM weather_records WHERE state = ? ORDER BY fetched_at DESC LIMIT 1",
        (state_name,),
    )
    if cached_db:
        fetch_time = str(cached_db.get("fetched_at", "recent"))
        temp_val = float(cached_db.get("temperature", 28.0))
        rad_val = float(cached_db.get("solar_radiation", 500.0))
        return {
            "location": cached_db.get("location", location_name),
            "state": cached_db.get("state", state_name),
            "latitude": float(cached_db.get("latitude", latitude)),
            "longitude": float(cached_db.get("longitude", longitude)),
            "current": {
                "temperature": temp_val,
                "humidity": float(cached_db.get("humidity", 50.0)),
                "cloud_cover": float(cached_db.get("cloud_cover", 20.0)),
                "wind_speed": float(cached_db.get("wind_speed", 3.0)),
                "precipitation": float(cached_db.get("precipitation", 0.0)),
                "solar_radiation_wm2": rad_val,
                "model_irradiation_kwm2": round(rad_val / 1000.0, 4),
                "fetched_at": fetch_time,
                "source": "Cached Database Record",
                "source_label": f"cached at {fetch_time}",
            },
            "hourly": _build_synthetic_hourly(temp_val),
            "suitability": compute_suitability_score(28.0, 20.0, 0.0, 500.0),
            "source_label": f"cached at {fetch_time}",
        }

    if _latest_weather_cache:
        cached_result = dict(_latest_weather_cache)
        cached_result["source_label"] = "cached from memory"
        return cached_result

    return {
        "location": location_name,
        "state": state_name,
        "latitude": latitude,
        "longitude": longitude,
        "current": {
            "temperature": 30.0,
            "humidity": 45.0,
            "cloud_cover": 15.0,
            "wind_speed": 3.2,
            "precipitation": 0.0,
            "solar_radiation_wm2": 650.0,
            "model_irradiation_kwm2": 0.650,
            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": "Offline Baseline",
            "source_label": "ASSUMPTION",
        },
        "hourly": _build_synthetic_hourly(30.0),
        "suitability": compute_suitability_score(30.0, 15.0, 0.0, 650.0),
        "source_label": "ASSUMPTION",
    }
