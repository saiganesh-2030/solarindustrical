# Location detection and reverse geocoding service using httpx.

import threading
import time
import httpx
from config import API_URLS, HTTP_HEADERS

IP_CACHE_TTL_SECONDS = 600
_location_lock = threading.Lock()
_location_cache = {}
_search_cache = {}
_ip_location_cache = None
_ip_location_expires_at = 0.0

_IP_PROVIDERS = [
    (API_URLS["ip_geolocation"], "latitude", "longitude", "city", "region", "country_name", True),
    (API_URLS["ip_geolocation_fallback"], "lat", "lon", "city", "regionName", "country", False),
]


def get_location_from_ip():
    # Detect approximate location via free IP geolocation providers, falling back to Hyderabad.
    global _ip_location_cache, _ip_location_expires_at
    now = time.monotonic()
    with _location_lock:
        if _ip_location_cache is not None and now < _ip_location_expires_at:
            return dict(_ip_location_cache)

    result = None
    for url, lat_k, lon_k, city_k, state_k, country_k, send_headers in _IP_PROVIDERS:
        try:
            resp = httpx.get(url, headers=HTTP_HEADERS if send_headers else None, timeout=4.0, follow_redirects=True)
            if resp.status_code == 200:
                data = resp.json()
                result = {
                    "latitude": float(data.get(lat_k, 17.3850)),
                    "longitude": float(data.get(lon_k, 78.4867)),
                    "city": data.get(city_k, "Hyderabad"),
                    "state": data.get(state_k, "Telangana"),
                    "country": data.get(country_k, "India"),
                    "detection_method": "approximate (IP based)",
                    "source_label": "LIVE API",
                }
                break
        except Exception as e:
            print(f"[Location Notice] IP geolocation failed ({url}): {e}")

    if result is None:
        result = {
            "latitude": 17.3850,
            "longitude": 78.4867,
            "city": "Hyderabad",
            "state": "Telangana",
            "country": "India",
            "detection_method": "default fallback (Hyderabad)",
            "source_label": "ASSUMPTION",
        }

    ttl = IP_CACHE_TTL_SECONDS if result["source_label"] == "LIVE API" else 60
    with _location_lock:
        _ip_location_cache = result
        _ip_location_expires_at = time.monotonic() + ttl
    return dict(result)


def reverse_geocode_nominatim(latitude, longitude):
    # Resolve GPS coordinates to city and Indian state name via Nominatim.
    cache_key = f"{round(latitude, 3)},{round(longitude, 3)}"
    with _location_lock:
        if cache_key in _location_cache:
            return _location_cache[cache_key]

    try:
        resp = httpx.get(
            API_URLS["nominatim_reverse"],
            params={"lat": latitude, "lon": longitude, "format": "jsonv2", "addressdetails": 1},
            headers=HTTP_HEADERS,
            timeout=5.0,
        )
        if resp.status_code == 200:
            address = resp.json().get("address", {})
            result = {
                "city": (
                    address.get("city")
                    or address.get("town")
                    or address.get("municipality")
                    or address.get("county")
                    or "Detected Industrial Hub"
                ),
                "state": address.get("state") or address.get("province") or "Telangana",
                "country": address.get("country", "India"),
                "source_label": "LIVE API",
            }
            with _location_lock:
                _location_cache[cache_key] = result
            return result
    except Exception as e:
        print(f"[Location Error] Reverse geocoding failed: {e}")

    return {"city": "Unknown City", "state": "Telangana", "country": "India", "source_label": "ASSUMPTION"}


def search_locations_open_meteo(query_text):
    # Search cities and extract state (admin1) via Open-Meteo Geocoding API.
    query_key = str(query_text or "").strip().lower()
    if not query_key:
        return []

    with _location_lock:
        if query_key in _search_cache:
            return list(_search_cache[query_key])

    try:
        resp = httpx.get(
            API_URLS["geocoding"],
            params={"name": query_text, "count": 8, "language": "en", "format": "json"},
            headers=HTTP_HEADERS,
            timeout=5.0,
        )
        if resp.status_code == 200:
            results = [
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "latitude": item.get("latitude"),
                    "longitude": item.get("longitude"),
                    "state": item.get("admin1") or item.get("country") or "Unknown State",
                    "country": item.get("country", "India"),
                }
                for item in resp.json().get("results", [])
            ]
            with _location_lock:
                _search_cache[query_key] = results
            return list(results)
    except Exception as e:
        print(f"[Location Error] Geocoding search failed: {e}")

    return []
