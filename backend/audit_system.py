# Comprehensive End-to-End Audit Script for Industrial Solar Feasibility System

import os
import sys
import glob

# Add backend directory to sys.path
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.append(BACKEND_DIR)

from fastapi.testclient import TestClient
from app import app

def run_comprehensive_audit():
    print("=================================================================")
    print("      COMPREHENSIVE END-TO-END INDUSTRIAL SOLAR SYSTEM AUDIT     ")
    print("=================================================================")

    client = TestClient(app)
    passed = 0
    total = 0

    def assert_test(name, condition, details=""):
        nonlocal passed, total
        total += 1
        if condition:
            passed += 1
            print(f"[PASS] {name} {details}")
        else:
            print(f"[FAIL] {name} {details}")

    # 1. Static HTML Pages Routing Test
    print("\n--- 1. Static HTML Pages Routing ---")
    pages = [
        "/",
        "/index.html",
        "/feasibility.html",
        "/comparison.html",
        "/states.html",
        "/model.html"
    ]
    for p in pages:
        res = client.get(p)
        assert_test(f"Page Route: {p}", res.status_code == 200, f"(HTTP {res.status_code})")

    # 2. Location API
    print("\n--- 2. Location API ---")
    res_loc = client.get("/api/location")
    d_loc = res_loc.json()
    assert_test("Default Location API", d_loc.get("status") == "success", f"City: {d_loc.get('city')}, State: {d_loc.get('state')}")

    # 3. Weather API
    print("\n--- 3. Weather API ---")
    res_w = client.get("/api/weather?lat=17.385&lon=78.4867")
    d_w = res_w.json()
    assert_test("Weather Forecast API", d_w.get("status") == "success", f"Temp: {d_w['data']['current']['temperature']} C, Suitability: {d_w['data']['suitability']['score']}/100")

    # 4. Solar Potential API
    print("\n--- 4. Solar Potential (NASA POWER) API ---")
    res_sp = client.get("/api/solar-potential?lat=17.385&lon=78.4867")
    d_sp = res_sp.json()
    assert_test("Solar Potential API", d_sp.get("status") == "success", f"Annual Average PSH: {d_sp['data']['annual_average_peak_sun_hours']}")

    # 5. Prediction API (Default Reference Array)
    print("\n--- 5. Prediction API ---")
    res_pred1 = client.get("/api/prediction?lat=17.385&lon=78.4867&capacity=100")
    d_pred1 = res_pred1.json()
    y24_p1 = d_pred1.get("total_predicted_24h_kwh", 0)
    assert_test("Prediction API (Default Array)", d_pred1.get("status") == "success" and y24_p1 > 0, f"24h Yield: {y24_p1} kWh")
    assert_test("No plant_id_referenced exposed in Prediction API", "plant_id_referenced" not in d_pred1)

    # 6. Feasibility API
    print("\n--- 6. Feasibility API ---")
    res_feas1 = client.get("/api/feasibility?lat=17.385&lon=78.4867&state=Telangana&industry=Light%20Manufacturing")
    d_feas1_full = res_feas1.json()["data"]
    d_feas1 = d_feas1_full["recommendation"]
    assert_test("Feasibility API", res_feas1.status_code == 200 and d_feas1["annual_savings"] > 0, f"Savings: Rs {d_feas1['annual_savings']:,.0f}, Payback: {d_feas1['payback_years']} yrs")
    assert_test("No plant_id exposed in Feasibility inputs", "plant_id" not in d_feas1_full.get("inputs", {}))
    res_feas_cust = client.get("/api/feasibility?lat=17.385&lon=78.4867&state=Telangana&industry=Light%20Manufacturing&connected_load_kw=500")
    d_feas_cust = res_feas_cust.json()["data"]
    assert_test("Feasibility Custom Capacity API (500 kW)", d_feas_cust["inputs"]["connected_load_kw"] == 500.0 and d_feas_cust["recommendation"]["annual_savings"] > d_feas1["annual_savings"], f"Savings 500kW: Rs {d_feas_cust['recommendation']['annual_savings']:,.0f}")

    # 6b. Grid Only Non-Recommendation Behavior
    from feasibility_engine import run_feasibility_analysis
    zero_weather = {"hourly": [{"temperature": 25.0, "model_irradiation_kwm2": 0.0, "time": f"2026-11-30T{h:02d}:00"} for h in range(24)], "source_label": "LIVE API"}
    grid_only_res = run_feasibility_analysis({"city": "Test", "state": "Telangana"}, weather_data=zero_weather, industry_type="Light Manufacturing")
    g_rec = grid_only_res["recommendation"]
    assert_test(
        "Grid Only Recommends No Solar Plan",
        g_rec["decision"] == "GRID ONLY" and g_rec["recommended_capacity_kw"] == 0.0 and g_rec["annual_savings"] == 0.0 and g_rec["payback_years"] is None,
        f"(Decision: {g_rec['decision']}, Cap: {g_rec['recommended_capacity_kw']} kW)"
    )

    # 7. State Tariffs & Payback Comparison API
    print("\n--- 7. State Comparison API ---")
    res_st1 = client.get("/api/states-comparison")
    d_st1 = res_st1.json()["ranked_states"][0]
    assert_test("States Ranking API", res_st1.status_code == 200 and d_st1["annual_solar_yield_per_kw"] > 0, f"Top State: {d_st1['state']}, Payback: {d_st1['payback_years']} yrs")

    # 8. Dashboard Deviation Analysis APIs
    print("\n--- 8. Dashboard Deviation Analysis APIs ---")
    res_dev = client.get("/api/deviation?limit=60")
    d_dev = res_dev.json()["data"]
    assert_test("Deviation Replay Timeline API", len(d_dev["records"]) == 60, f"Threshold: {d_dev['threshold_kw']} kW, Outliers: {d_dev['summary']['total_unusual']}")

    res_cdev = client.get("/api/check-deviation?actual_kw=18200&ambient_temp=34&irradiation=780&time_str=12:30")
    d_cdev = res_cdev.json()["data"]
    assert_test("Check Deviation Normal", d_cdev["status"] == "Normal", f"Expected: {d_cdev['predicted_kw']} kW, Deviation: {d_cdev['deviation_kw']} kW")

    # 8b. Dashboard Prediction API
    print("\n--- 8b. Dashboard Prediction API ---")
    res_spred = client.get("/api/single-predict?ambient_temp=32&irradiation=750&time_str=12:30&capacity_kw=100")
    d_spred = res_spred.json()
    assert_test("Single-Predict Demo API", d_spred.get("status") == "success" and "plant_id" not in d_spred, f"System Output: {d_spred.get('predicted_system_ac_kw')} kW, Module Temp: {d_spred.get('module_temp')} C")

    # 8b. Verification of Nighttime Generation = 0 kW and Custom Module Temp
    res_night = client.get("/api/single-predict?ambient_temp=24&irradiation=0&time_str=22:00&capacity_kw=100")
    d_night = res_night.json()
    assert_test("Night Power Zero Check", d_night.get("predicted_system_ac_kw") == 0.0 and d_night.get("predicted_utility_ac_kw") == 0.0, f"Output at 22:00: {d_night.get('predicted_system_ac_kw')} kW")

    res_custom = client.get("/api/single-predict?ambient_temp=32&irradiation=750&time_str=12:30&capacity_kw=100&module_temp=60.0")
    d_custom = res_custom.json()
    assert_test("Custom Module Temp Check", d_custom.get("is_custom_module_temp") == True and d_custom.get("predicted_system_ac_kw") != d_spred.get("predicted_system_ac_kw"), f"Entered 60 C output: {d_custom.get('predicted_system_ac_kw')} kW vs auto: {d_spred.get('predicted_system_ac_kw')} kW")

    # 9. Model Metrics API
    print("\n--- 9. Model Metrics API ---")
    res_m1 = client.get("/api/model-metrics")
    d_m1 = res_m1.json()["final_test_evaluation"]
    assert_test("Model Metrics Default R2", d_m1["r2_score"] == 0.9499 and "PLANT_ID" not in str(d_m1.get("features", [])) and "Plant 1" not in d_m1.get("explanation", ""), f"(R2 = {d_m1['r2_score']}, MAE = {d_m1['mae']} kW)")

    # 10. Frontend UI & Zero Plant Labels Audit
    print("\n--- 10. Frontend Zero Plant 1/Plant 2 Labels & IDs Audit ---")
    frontend_dir = os.path.join(PROJECT_ROOT, "frontend")
    frontend_files = glob.glob(os.path.join(frontend_dir, "*.html")) + glob.glob(os.path.join(frontend_dir, "js", "*.js"))
    leaked_ui = []
    for ff in frontend_files:
        with open(ff, "r", encoding="utf-8") as fh:
            txt = fh.read()
        for pat in ["Plant 1", "Plant 2", "4135001", "4136001"]:
            if pat in txt:
                leaked_ui.append(f"{os.path.basename(ff)}:{pat}")
    assert_test("Zero Plant 1/Plant 2 Labels or IDs in Frontend", len(leaked_ui) == 0, f"(Leaks: {leaked_ui})")

    with open(os.path.join(frontend_dir, "index.html"), "r", encoding="utf-8") as fh:
        idx_html = fh.read()
    assert_test("Single Module Temp Input & Raw AC Explanation", "Module Temp Applied" not in idx_html and "What is Utility Plant Raw AC?" in idx_html)
    assert_test("Prediction Renamed & Deviation On Dashboard Only", "Single-Point Model Demo" not in idx_html and "Deviation Analysis" in idx_html and "deviation-chart" in idx_html)
    assert_test("Dashboard NASA PSH & Capacity Scaler", "weather-psh" in idx_html and "forecast-capacity-select" in idx_html)

    other_pages = [f for f in glob.glob(os.path.join(frontend_dir, "*.html")) if not f.endswith("index.html")]
    dev_leaks = [os.path.basename(f) for f in other_pages if "deviation-chart" in open(f, encoding="utf-8").read()]
    assert_test("Deviation Chart Only On Dashboard", len(dev_leaks) == 0, f"(Leaks: {dev_leaks})")

    # 11d. Methodology Notes Placement & Clean State Payback UI Audit
    print("\n--- 11d. Notes Placement & Clean Tariff Status Audit ---")
    non_dash_html = [f for f in glob.glob(os.path.join(frontend_dir, "*.html")) if not f.endswith("index.html")]
    non_dash_js = [f for f in glob.glob(os.path.join(frontend_dir, "js", "*.js")) if not f.endswith(("index.js", "common.js"))]
    extra_notes = []
    for f in non_dash_html:
        with open(f, "r", encoding="utf-8") as fh:
            if "limitations-container" in fh.read():
                extra_notes.append(os.path.basename(f))
    for f in non_dash_js:
        with open(f, "r", encoding="utf-8") as fh:
            if "renderLimitationsPanel" in fh.read():
                extra_notes.append(os.path.basename(f))

    with open(os.path.join(frontend_dir, "js", "index.js"), "r", encoding="utf-8") as fh:
        idx_js = fh.read()
    assert_test(
        "Methodology Notes Only On Dashboard",
        "limitations-container" in idx_html and "renderLimitationsPanel" in idx_js and len(extra_notes) == 0,
        f"(Extra occurrences: {extra_notes})"
    )

    with open(os.path.join(frontend_dir, "states.html"), "r", encoding="utf-8") as fh:
        states_html = fh.read()
    unverified_leaks = []
    for ff in frontend_files:
        with open(ff, "r", encoding="utf-8") as fh:
            txt = fh.read()
        if "Not yet verified" in txt or "Unverified Tariff" in txt:
            unverified_leaks.append(os.path.basename(ff))
    assert_test(
        "No Unverified Status Badges in Frontend",
        "<th>Status</th>" not in states_html and len(unverified_leaks) == 0 and d_feas1["confidence"] in ["Medium", "High"],
        f"(Feasibility confidence: {d_feas1['confidence']}, Leaks: {unverified_leaks})"
    )

    # 12. Frontend JS Syntax & Bracket Balancing
    print("\n--- 12. Frontend JavaScript Syntax Audit ---")
    js_files = glob.glob(os.path.join(frontend_dir, "js", "*.js"))
    for jf in js_files:
        with open(jf, "r", encoding="utf-8") as fh:
            text = fh.read()
        opens = text.count("{")
        closes = text.count("}")
        open_p = text.count("(")
        close_p = text.count(")")
        open_b = text.count("[")
        close_b = text.count("]")
        is_balanced = (opens == closes) and (open_p == close_p) and (open_b == close_b)
        assert_test(f"JS Brackets: {os.path.basename(jf)}", is_balanced, f"({opens}/{closes})")

    # 13. Humanizer Rules Audit across all application source files
    print("\n--- 13. Humanizer Compliance Audit ---")
    em_dash = chr(8212)
    en_dash = chr(8211)
    buzzwords = ["delve", "testament", "pivotal", "robust", "vibrant", "tapestry", "crucial", "bolstered", "interplay"]
    
    # Check application files (exclude test/audit scripts that hold the blacklist strings)
    app_html = glob.glob(os.path.join(frontend_dir, "*.html"))
    app_js = glob.glob(os.path.join(frontend_dir, "js", "*.js"))
    app_py = [p for p in glob.glob(os.path.join(BACKEND_DIR, "*.py")) if "audit_" not in p]
    all_files = app_html + app_js + app_py
    
    dash_count = 0
    buzz_count = 0
    for f in all_files:
        with open(f, "r", encoding="utf-8") as fh:
            content = fh.read()
        if em_dash in content or en_dash in content:
            dash_count += 1
            print(f"[FAIL] Dash found in {f}")
        for b in buzzwords:
            if b in content.lower():
                buzz_count += 1
                print(f"[FAIL] Buzzword '{b}' found in {f}")
    
    assert_test("Zero Em-dashes or En-dashes in App", dash_count == 0, f"({dash_count} found)")
    assert_test("Zero AI Buzzwords in App", buzz_count == 0, f"({buzz_count} found)")

    # Final Summary
    print("\n=================================================================")
    print(f"       AUDIT RESULT: {passed} / {total} CHECKS PASSED ({(passed/total)*100:.1f}%)")
    print("=================================================================")
    return passed == total

if __name__ == "__main__":
    success = run_comprehensive_audit()
    sys.exit(0 if success else 1)
