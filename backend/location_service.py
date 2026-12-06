# Location detection and reverse geocoding service using httpx.

import httpx
from config import API_URLS, HTTP_HEADERS

_location_cache = {}

_IP_PROVIDERS = [
    (API_URLS["ip_geolocation"], "latitude", "longitude", "city", "region", "country_name", True),
    (API_URLS["ip_geolocation_fallback"], "lat", "lon", "city", "regionName", "country", False),
]


def get_location_from_ip():
    # Detect approximate location via free IP geolocation providers, falling back to Hyderabad.
    for url, lat_k, lon_k, city_k, state_k, country_k, send_headers in _IP_PROVIDERS:
        try:
            resp = httpx.get(url, headers=HTTP_HEADERS if send_headers else None, timeout=4.0, follow_redirects=True)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "latitude": float(data.get(lat_k, 17.3850)),
                    "longitude": float(data.get(lon_k, 78.4867)),
                    "city": data.get(city_k, "Hyderabad"),
                    "state": data.get(state_k, "Telangana"),
                    "country": data.get(country_k, "India"),
                    "detection_method": "approximate (IP based)",
                    "source_label": "LIVE API",
                }
        except Exception as e:
            print(f"[Location Notice] IP geolocation failed ({url}): {e}")

    return {
        "latitude": 17.3850,
        "longitude": 78.4867,
        "city": "Hyderabad",
        "state": "Telangana",
        "country": "India",
        "detection_method": "default fallback (Hyderabad)",
        "source_label": "ASSUMPTION",
    }


def reverse_geocode_nominatim(latitude, longitude):
    # Resolve GPS coordinates to city and Indian state name via Nominatim.
    cache_key = f"{round(latitude, 3)},{round(longitude, 3)}"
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
            _location_cache[cache_key] = result
            return result
    except Exception as e:
        print(f"[Location Error] Reverse geocoding failed: {e}")

    return {"city": "Unknown City", "state": "Telangana", "country": "India", "source_label": "ASSUMPTION"}


def search_locations_open_meteo(query_text):
    # Search cities and extract state (admin1) via Open-Meteo Geocoding API.
    try:
        resp = httpx.get(
            API_URLS["geocoding"],
            params={"name": query_text, "count": 8, "language": "en", "format": "json"},
            headers=HTTP_HEADERS,
            timeout=5.0,
        )
        if resp.status_code == 200:
            return [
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
    except Exception as e:
        print(f"[Location Error] Geocoding search failed: {e}")

    return []
