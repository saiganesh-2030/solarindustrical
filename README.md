# Industrial Solar Power Prediction and Energy Feasibility Analysis System

An academic project providing automated solar power prediction, live meteorological monitoring, state-level industrial electricity tariff analysis, and 25-year financial feasibility sizing for manufacturing plants in India.

---

## 1. Project Directory Structure

```
industrial-solar-system/
  backend/
    app.py                     # FastAPI REST API server and static file handler
    config.py                  # Database settings, API endpoints, and engineering assumptions
    database.py                # SQLite connection helpers and automatic CSV table seeding
    model_service.py           # ML prediction, temperature regression, and yield scaling
    location_service.py        # Geolocation and reverse geocoding via Nominatim & Open-Meteo
    weather_service.py         # Open-Meteo live weather, 48-hour forecasts, and suitability score
    solar_potential_service.py # NASA POWER climatology integration for Peak Sun Hours
    tariff_service.py          # State-wise industrial electricity tariff lookups
    feasibility_engine.py      # Hourly energy balance simulation, cost lookup, and state ranking
    deviation_service.py       # Historical replay and single-point deviation checker
    audit_system.py            # End-to-end functional, DOM, and text audit test suite
    requirements.txt           # Python dependency specifications
  models/
    random_forest.pkl          # Serialized Random Forest Regressor Pipeline
  data/
    combined_merged.csv        # 15-minute generation and weather dataset
    state_tariffs.csv          # Industrial HT tariffs across 15 Indian states
    industry_benchmarks.csv    # Connected load and 24-hour demand profiles for 6 industries
  notebooks/
    solar_model.ipynb          # Exploratory analysis, feature engineering, and model training
  frontend/
    index.html                 # Dashboard (Location, live weather, NASA PSH, 24h forecast, ML demo)
    feasibility.html           # Custom kW sizing and 25-year financial feasibility
    comparison.html            # Grid vs Hybrid vs Solar-Max lifecycle cost comparisons
    states.html                # Cross-state industrial tariff and payback period ranking
    model.html                 # ML algorithm comparison table and evaluation metrics
    css/
      style.css                # Academic theme stylesheet
    js/
      common.js                # Shared navigation, location detection, and modal logic
      index.js                 # Dashboard controllers
      feasibility.js           # Feasibility workflow controllers
      comparison.js            # Options comparison and cashflow chart controllers
      states.js                # State tariff ranking controllers
      model.js                 # Model benchmark controllers
  docs/
    faculty_notes.md           # Comprehensive faculty viva preparation and formulas reference
  README.md                    # Setup and execution guide
```

---

## 2. Installation and Setup

### Prerequisites
- Python 3.10 or higher
- MySQL 8.0 (`industrial_solar` database auto-created on startup; falls back to built-in SQLite offline)

### Step 1: Create and Activate Virtual Environment
Open PowerShell or your command prompt in the project root:

```powershell
cd industrial-solar-system
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### Step 2: Install Python Dependencies
```powershell
pip install -r backend/requirements.txt
```

---

## 3. MySQL & SQLite Database Storage

The application automatically connects to local MySQL (`localhost:3306`, database `industrial_solar`), creates all required tables (`weather_records`, `solar_potential_records`, `prediction_logs`, `energy_analysis`, `state_tariffs`, `cost_benchmarks`, `industry_benchmarks`), and seeds CSV benchmarks on startup. If MySQL is stopped or unavailable, it falls back seamlessly to local SQLite (`data/industrial_solar.db`).

---

## 4. Running the End-to-End Audit Suite

Run the consolidated system verification suite across all routes, ML predictions, feasibility calculations, and frontend checks:
```powershell
python backend/audit_system.py
```

---

## 5. Starting the Web Application

### One-Click Launch (Windows)
Double-click `start.bat` in either the workspace folder or the `industrial-solar-system` directory. It automatically verifies dependencies, starts the FastAPI server with Uvicorn on port 8000, and opens your default browser at `http://localhost:8000`.

### Manual Terminal Command
```powershell
python -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000
```

Once started, open your web browser and navigate to:
```
http://localhost:8000
```

FastAPI interactive Swagger documentation is available at:
```
http://localhost:8000/docs
```

The application automatically detects your location, queries live weather, loads the applicable state tariff, and evaluates factory solar feasibility.

---

## 6. Live External APIs and Verification Endpoints

The system relies on five live, free external endpoints without requiring commercial API keys:

| API Service | Endpoint URL | Purpose in Project |
| :--- | :--- | :--- |
| Open-Meteo Forecast | `https://api.open-meteo.com/v1/forecast` | Current weather and 48-hour shortwave solar radiation (W/m2) |
| NASA POWER Climatology | `https://power.larc.nasa.gov/api/temporal/climatology/point` | Long-term monthly daily solar radiation (`ALLSKY_SFC_SW_DWN` in kWh/m2/day) |
| OpenStreetMap Nominatim | `https://nominatim.openstreetmap.org/reverse` | Reverse geocoding GPS coordinates to Indian state names |
| Open-Meteo Geocoding | `https://geocoding-api.open-meteo.com/v1/search` | Search cities and extract Indian state from `admin1` |
| IP Geolocation | `https://ipapi.co/json/` | Automatic location fallback when browser GPS is blocked |

### Testing Live APIs Directly via FastAPI Backend:
- Location detection: `http://localhost:8000/api/location`
- Live weather and suitability score: `http://localhost:8000/api/weather?lat=17.385&lon=78.486`
- NASA solar radiation: `http://localhost:8000/api/solar-potential?lat=17.385&lon=78.486`
- Forward 48-hour generation forecast: `http://localhost:8000/api/prediction?lat=17.385&lon=78.486&capacity=100`
- Automated feasibility simulation: `http://localhost:8000/api/feasibility?lat=17.385&lon=78.486&state=Telangana&industry=Light%20Manufacturing`
- Cross-state ranking: `http://localhost:8000/api/states-comparison`
- Dashboard deviation replay: `http://localhost:8000/api/deviation`

---

## 7. Key Project Highlights for Faculty Review

- Industries Only: All load profiles, tariff structures, and sizing equations are built specifically for manufacturing units and commercial parks.
- No Invented Data: Every metric on the interface carries a visible source label (`LIVE API`, `HISTORICAL API`, `MODEL PREDICTION`, `BENCHMARK ESTIMATE`, or `ASSUMPTION`).
- Explainable Physical Equations: Back-of-panel module temperature is calculated via empirical linear regression (`R2 = 0.9709`) to account for thermal derating.
- Automatic Workflow: Coordinates, weather, solar insolation, and state tariffs are resolved automatically without requiring manual parameter typing.
- Academic Rigor: MAE, RMSE, and R2 are treated strictly as evaluation metrics rather than algorithms. Deviations are classified as "unusual deviations" rather than equipment failures.
