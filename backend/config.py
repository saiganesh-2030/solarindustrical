# Configuration settings and engineering assumptions for the solar system.
import os

# Base paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODELS_DIR = os.path.join(BASE_DIR, "models")

# Load optional .env file from project root without external dependencies
_env_path = os.path.join(BASE_DIR, ".env")
if os.path.exists(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

# Database configuration: uses MySQL / TiDB Cloud primarily and falls back to SQLite locally.
DB_PATH = os.path.join(DATA_DIR, "industrial_solar.db")


def resolve_ca_bundle():
    # Use explicit DB_SSL_CA if provided, else certifi bundle, else Linux system CA bundle.
    explicit = os.environ.get("DB_SSL_CA", "").strip()
    if explicit:
        return explicit
    try:
        import certifi
        ca_path = certifi.where()
        if ca_path and os.path.exists(ca_path):
            return ca_path
    except ImportError:
        pass
    linux_ca = "/etc/ssl/certs/ca-certificates.crt"
    return linux_ca if os.path.exists(linux_ca) else ""


_db_host = (os.environ.get("DB_HOST") or "localhost").strip() or "localhost"
_db_port = int((os.environ.get("DB_PORT") or "3306").strip() or 3306)
_is_remote_db = _db_host.lower() not in {"localhost", "127.0.0.1", "::1"}
_use_tls = (
    _is_remote_db
    or _db_port == 4000
    or bool(os.environ.get("DB_SSL_CA", "").strip())
)

MYSQL_CONFIG = {
    "host": _db_host,
    "port": _db_port,
    "user": (os.environ.get("DB_USER") or "root").strip(),
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": (os.environ.get("DB_NAME") or "industrial_solar").strip(),
    "connect_timeout": int((os.environ.get("DB_CONNECT_TIMEOUT") or "10").strip() or 10),
    "pool_size": int((os.environ.get("DB_POOL_SIZE") or "8").strip() or 8),
    "is_remote": _is_remote_db,
    "use_tls": _use_tls,
    "ssl_ca": resolve_ca_bundle() if _use_tls else "",
}

# External API endpoints
API_URLS = {
    # Open-Meteo weather forecast (no API key required)
    "weather_forecast": "https://api.open-meteo.com/v1/forecast",
    # Open-Meteo city and coordinates lookup
    "geocoding": "https://geocoding-api.open-meteo.com/v1/search",
    # OpenStreetMap Nominatim reverse geocoder
    "nominatim_reverse": "https://nominatim.openstreetmap.org/reverse",
    # NASA POWER climatology API for long-term daily solar radiation
    "nasa_power": "https://power.larc.nasa.gov/api/temporal/climatology/point",
    # IP Geolocation primary endpoint
    "ip_geolocation": "https://ipapi.co/json/",
    # IP Geolocation fallback endpoint
    "ip_geolocation_fallback": "http://ip-api.com/json/"
}

# HTTP request headers
HTTP_HEADERS = {
    "User-Agent": "IndustrialSolarFeasibility/1.0 (academic college project; contact: student@college.edu)"
}

# Solar and economic assumptions
ASSUMPTIONS = {
    # System performance ratio (PR): accounts for inverter conversion loss,
    # wiring drop, dust deposition, and thermal loss.
    "performance_ratio": 0.75,

    # Annual PV module degradation: silicon panels lose roughly 0.5% output per year.
    "annual_degradation_rate": 0.005,

    # Operations and maintenance (O&M): budgeted at 1% of initial capital cost annually.
    "annual_om_rate_of_capex": 0.01,

    # Economic evaluation lifespan for industrial tier-1 solar panels.
    "system_life_years": 25,

    # Fallback capital cost in INR per kW for turnkey industrial solar installations.
    "default_cost_per_kw": 42000.0,

    # Fallback industrial electricity tariff in INR per kWh if state tariff is missing.
    "default_tariff_per_kwh": 7.50,

    # Central Electricity Authority (CEA) standard baseline grid emission factor for India (kg CO2 / kWh).
    "co2_emission_factor_kg_per_kwh": 0.82,

    # Combined dataset observed peak AC power in kW (max AC_POWER across combined_merged.csv,
    # used as a single consistent denominator to normalize predictions into yield fraction 0..1)
    "reference_peak_ac_kw": 29150.21,

    # Linear regression coefficients for module temperature estimation
    # Equation: MODULE_TEMPERATURE = intercept + (coef_ambient * AMBIENT) + (coef_irrad * IRRADIATION)
    "module_temp_regression": {
        "intercept": -2.1415,
        "coef_ambient": 1.0303,
        "coef_irradiation": 27.9989,
    },

    # Combined statistical deviation threshold in kW (Q3 + 1.5 * IQR on validation split)
    "deviation_threshold_kw": 1321.80
}
