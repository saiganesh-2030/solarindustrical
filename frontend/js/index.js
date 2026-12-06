// Solar Dashboard controller: weather, NASA sun hours, forecast, prediction, and deviation analysis.

let forecastChart = null;
let deviationChart = null;
const manualModTemp = { demo: false, dev: false };
let demoPreviewTimer = null;

const DEVIATION_PRESETS = {
    normal: { time: "12:30", irrad: "780", temp: "34.0", actual: "18200" },
    underperformance: { time: "12:30", irrad: "780", temp: "34.0", actual: "14500" },
    overperformance: { time: "12:30", irrad: "780", temp: "34.0", actual: "22000" },
    sensor_fault: { time: "12:30", irrad: "820", temp: "35.0", actual: "15" }
};

document.addEventListener("DOMContentLoaded", async () => {
    renderNavigation("index");
    renderLimitationsPanel();
    showPageLoading("Connecting to solar server and loading dashboard...");

    // Populate local calculations immediately before network calls settle.
    onAmbientOrIrradChange(false);
    syncAutoModTemp("dev", true);

    const loc = await detectLocationAutomatically();
    await loadDashboardData(loc, false);

    window.addEventListener("locationUpdated", (e) => {
        loadDashboardData(e.detail, Boolean(e.detail && e.detail._isUserSearch));
    });
});

async function loadDashboardData(loc, shouldSave = false) {
    showPageLoading("Loading live weather, forecast, and feasibility summary...");

    // Tier 1: load primary above-the-fold cards first. Save to MySQL only on user area search.
    const tier1 = await Promise.allSettled([
        fetchWeatherAndSuitability(loc, shouldSave),
        fetchSolarSunHours(loc, shouldSave),
        fetchPredictionData(loc, false, shouldSave),
        fetchFeasibilitySummary(loc, shouldSave)
    ]);

    const anyOk = tier1.some((r) => r.status === "fulfilled" && r.value === true);
    if (anyOk) {
        hidePageStatus();
    } else {
        showPageError("Could not reach the solar server right now. It may still be waking up.", () => loadDashboardData(loc, shouldSave));
    }

    // Tier 2: load charts, deviation check, and saved history right after main cards.
    await Promise.allSettled([
        loadDeviationReplay(),
        runDeviationCheck(),
        loadStoredHistory()
    ]);
}

// 1. Live Site Weather and Suitability Score
async function fetchWeatherAndSuitability(loc, shouldSave = false) {
    try {
        const json = await fetchJson(`/api/weather?${buildLocationQuery(loc)}&save=${shouldSave ? "1" : "0"}`);
        if (json.status !== "success") return false;

        const curr = json.data.current;
        const suit = json.data.suitability;

        document.getElementById("weather-source-tag").innerHTML = renderSourceTag(json.data.source_label);
        document.getElementById("weather-temp").textContent = `${curr.temperature} °C`;
        document.getElementById("weather-rad").textContent = `${curr.solar_radiation_wm2} W/m²`;
        document.getElementById("weather-irrad").textContent = `${curr.model_irradiation_kwm2} kW/m²`;
        document.getElementById("weather-cloud").textContent = `${curr.cloud_cover} %`;
        document.getElementById("weather-wind").textContent = `Wind: ${curr.wind_speed} km/h`;
        document.getElementById("weather-humidity").textContent = `Humidity: ${curr.humidity} %`;
        document.getElementById("weather-fetched").textContent = `Updated: ${curr.fetched_at}`;

        document.getElementById("suitability-score").textContent = `${suit.score} / 100`;
        document.getElementById("suitability-cat").textContent = suit.category;
        document.getElementById("suitability-summary").textContent = suit.summary;

        let badgeClass = "badge-success";
        if (suit.category === "Good") badgeClass = "badge-info";
        else if (suit.category === "Moderate") badgeClass = "badge-warning";
        else if (suit.category === "Poor") badgeClass = "badge-danger";
        document.getElementById("suitability-badge-wrap").innerHTML = `<span class="badge ${badgeClass}">${suit.category}</span>`;
        return true;
    } catch (err) {
        console.error("Failed to load weather data", err);
        document.getElementById("suitability-cat").textContent = "Unavailable";
        document.getElementById("suitability-summary").textContent = "Weather service did not respond.";
        return false;
    }
}

// 1b. NASA POWER Monthly Peak Sun Hours Average
async function fetchSolarSunHours(loc, shouldSave = false) {
    try {
        const json = await fetchJson(`/api/solar-potential?lat=${loc.latitude}&lon=${loc.longitude}&save=${shouldSave ? "1" : "0"}`);
        if (json.status === "success" && json.data) {
            document.getElementById("weather-psh").textContent = `Avg Sun: ${json.data.annual_average_peak_sun_hours} PSH`;
            return true;
        }
        return false;
    } catch (err) {
        console.error("Failed to load solar potential", err);
        return false;
    }
}

// 2. Next 24-Hour ML Solar Generation Forecast
async function fetchPredictionData(loc, refreshHistory = false, shouldSave = false) {
    const capSelect = document.getElementById("forecast-capacity-select");
    const cap = capSelect ? capSelect.value : 100;

    try {
        const json = await fetchJson(`/api/prediction?${buildLocationQuery(loc)}&capacity=${cap}&save=${shouldSave ? "1" : "0"}`);
        if (json.status !== "success") return false;

        document.getElementById("pred-source-tag").innerHTML = renderSourceTag(json.source_label);
        document.getElementById("total-24h-yield").textContent = `${formatNumber(json.total_predicted_24h_kwh, 1)} kWh`;

        const hourly24 = json.hourly_predictions.slice(0, 24);
        const peakVal = Math.max(...hourly24.map((h) => h.predicted_kw));
        document.getElementById("peak-generation-val").textContent = `${formatNumber(peakVal, 1)} kW`;

        renderForecastChart(hourly24);
        if (refreshHistory) {
            await loadStoredHistory();
        }
        return true;
    } catch (err) {
        console.error("Failed to load prediction data", err);
        return false;
    }
}

function renderForecastChart(hourlyData) {
    const ctx = document.getElementById("generation-forecast-chart");
    if (!ctx) return;
    if (forecastChart) forecastChart.destroy();

    forecastChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: hourlyData.map((h) => `${h.hour}:00`),
            datasets: [
                {
                    label: "Solar Generation (kW)",
                    data: hourlyData.map((h) => h.predicted_kw),
                    borderColor: "#d97706",
                    backgroundColor: "rgba(217, 119, 6, 0.15)",
                    borderWidth: 2,
                    fill: true,
                    tension: 0.35,
                    yAxisID: "y"
                },
                {
                    label: "Solar Radiation (W/m²)",
                    data: hourlyData.map((h) => h.radiation_wm2),
                    borderColor: "#0284c7",
                    borderWidth: 1.5,
                    borderDash: [4, 4],
                    pointRadius: 0,
                    fill: false,
                    yAxisID: "y1"
                }
            ]
        },
        options: {
            animation: { duration: 150 },
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                x: { grid: { display: false } },
                y: { title: { display: true, text: "Generation (kW)" }, beginAtZero: true },
                y1: { title: { display: true, text: "Radiation (W/m²)" }, position: "right", beginAtZero: true, grid: { drawOnChartArea: false } }
            }
        }
    });
}

// 3. Solar Feasibility Summary Card
async function fetchFeasibilitySummary(loc, shouldSave = false) {
    try {
        const json = await fetchJson(`/api/feasibility?${buildLocationQuery(loc)}&save=${shouldSave ? "1" : "0"}`);
        if (json.status !== "success") return false;

        const rec = json.data.recommendation;
        const inputs = json.data.inputs;
        const inter = json.data.intermediate_calculations;
        const isGridOnly = rec.decision === "GRID ONLY";

        document.getElementById("rec-source-tag").innerHTML = renderSourceTag("MODEL PREDICTION");
        document.getElementById("rec-decision").textContent = rec.decision;
        document.getElementById("rec-subtext").textContent = isGridOnly ? "No solar installation recommended" : "Evaluated 25-year solar plan";
        document.getElementById("rec-capacity").textContent = isGridOnly ? "None" : `${formatNumber(rec.recommended_capacity_kw, 1)} kW`;
        document.getElementById("rec-capacity-subtext").textContent = `Default: ${formatNumber(inputs.connected_load_kw, 0)} kW ${inputs.industry_type} load`;
        document.getElementById("rec-savings").textContent = isGridOnly ? "None" : formatINR(rec.annual_savings);
        document.getElementById("rec-payback").textContent = (!isGridOnly && rec.payback_years !== null) ? `${formatNumber(rec.payback_years, 1)} Yrs` : "N/A";
        document.getElementById("rec-roi").textContent = isGridOnly ? "Grid supply optimal" : `ROI: ${formatNumber(rec.roi_percent, 1)}%`;
        document.getElementById("rec-summary-text").textContent = rec.summary;
        document.getElementById("rec-default-note").innerHTML =
            `<strong>How is System Capacity calculated by default?</strong> This overview uses the default <strong>${escapeHtml(inputs.industry_type)}</strong> benchmark (<strong>${formatNumber(inputs.connected_load_kw, 0)} kW</strong> connected load, <strong>${formatNumber(inter.daily_demand_kwh, 0)} kWh/day</strong> demand). Using local NASA Peak Sun Hours (<strong>${inputs.peak_sun_hours}</strong>) and <strong>${Math.round(inputs.performance_ratio * 100)}%</strong> performance ratio, 100% solar size is <code>${formatNumber(inter.daily_demand_kwh, 1)} / (${inputs.peak_sun_hours} * ${inputs.performance_ratio}) = ${formatNumber(inter.base_100pct_capacity_kw, 1)} kW</code>. The system evaluates 25%, 50%, 75%, and 100% sizes and shows the best 25-year savings plan. To test a custom factory load, visit the <a href="feasibility.html">Feasibility</a> page.`;

        document.getElementById("confidence-badge-container").innerHTML = renderConfidenceBadge(rec.confidence);
        return true;
    } catch (err) {
        console.error("Failed to load feasibility summary", err);
        document.getElementById("rec-decision").textContent = "Unavailable";
        document.getElementById("rec-subtext").textContent = "Server request failed";
        return false;
    }
}

// 4. Single-Point Model Demo Helpers
function isNightTime(timeStr) {
    const parts = String(timeStr || "12:00").split(":");
    const hour = parseInt(parts[0], 10);
    const minute = parseInt(parts[1], 10) || 0;
    if (isNaN(hour)) return false;
    return (hour < 6 || (hour === 18 && minute >= 45) || hour >= 19);
}

function estimatePanelTemp(ambient, irradWm2, isNight) {
    if (isNight || irradWm2 <= 0.0001) return Math.round(ambient * 10) / 10;
    const est = -2.1415 + (1.0303 * ambient) + (27.9989 * (irradWm2 / 1000.0));
    return Math.round(Math.max(ambient, est) * 10) / 10;
}

function setModTempBadge(prefix, isCustom) {
    manualModTemp[prefix] = isCustom;
    const badge = document.getElementById(`${prefix}-mod-temp-mode`);
    if (!badge) return;
    badge.textContent = isCustom ? "Custom" : "Auto";
    badge.style.color = isCustom ? "#d97706" : "#059669";
    badge.style.background = isCustom ? "#fffbeb" : "#ecfdf5";
}

function syncAutoModTemp(prefix, force) {
    if (manualModTemp[prefix] && !force) return;
    const temp = parseFloat(document.getElementById(`${prefix}-temp`).value) || 30.0;
    const irrad = Math.max(0.0, parseFloat(document.getElementById(`${prefix}-irrad`).value) || 0.0);
    const isNight = isNightTime(document.getElementById(`${prefix}-time`).value);
    const modInput = document.getElementById(`${prefix}-mod-temp`);
    if (modInput) modInput.value = estimatePanelTemp(temp, irrad, isNight);
}

function scheduleDemoPreview() {
    clearTimeout(demoPreviewTimer);
    demoPreviewTimer = setTimeout(() => runSinglePointDemo(false), 250);
}

function onAmbientOrIrradChange(debouncedPreview = false) {
    syncAutoModTemp("demo", false);
    if (debouncedPreview) {
        scheduleDemoPreview();
    } else {
        runSinglePointDemo(false);
    }
}

function onManualModTemp(prefix) {
    setModTempBadge(prefix, true);
    if (prefix === "demo") scheduleDemoPreview();
    else runDeviationCheck();
}

function resetAutoModTemp(prefix) {
    if (prefix === "demo") clearTimeout(demoPreviewTimer);
    setModTempBadge(prefix, false);
    syncAutoModTemp(prefix, true);
    if (prefix === "demo") runSinglePointDemo(false);
    else runDeviationCheck();
}

function onTimeChange() {
    clearTimeout(demoPreviewTimer);
    if (isNightTime(document.getElementById("demo-time").value)) {
        document.getElementById("demo-irrad").value = 0;
    }
    syncAutoModTemp("demo", false);
    runSinglePointDemo(false);
}

function setDemoPreset(temp, irrad, time) {
    clearTimeout(demoPreviewTimer);
    document.getElementById("demo-temp").value = temp;
    document.getElementById("demo-irrad").value = irrad;
    document.getElementById("demo-time").value = time;
    resetAutoModTemp("demo");
}

async function runSinglePointDemo(shouldSave = false) {
    if (shouldSave) clearTimeout(demoPreviewTimer);
    const temp = parseFloat(document.getElementById("demo-temp").value) || 30.0;
    let irrad = parseFloat(document.getElementById("demo-irrad").value);
    if (isNaN(irrad) || irrad < 0) irrad = 0.0;

    const timeVal = document.getElementById("demo-time").value || "12:00";
    const cap = parseFloat(document.getElementById("demo-capacity").value) || 100.0;
    const modTempVal = document.getElementById("demo-mod-temp").value;
    const isNight = isNightTime(timeVal);

    if (!shouldSave && (isNight || irrad <= 0.0001)) {
        if (isNight) document.getElementById("demo-irrad").value = 0;
        document.getElementById("demo-out-system-kw").textContent = "0.00 kW";
        document.getElementById("demo-out-capacity-subtext").textContent = isNight ? "Nighttime: Zero generation" : `For ${cap} kW system (zero irradiance)`;
        document.getElementById("demo-out-yield-fraction").textContent = "0.0000";
        document.getElementById("demo-out-utility-kw").textContent = "0.0 kW";
        return;
    }

    const modParam = modTempVal !== "" ? `&module_temp=${encodeURIComponent(modTempVal)}` : "";
    const saveParam = shouldSave ? "&save=1" : "&save=0";
    try {
        const json = await fetchJson(`/api/single-predict?ambient_temp=${temp}&irradiation=${irrad}&time_str=${timeVal}&capacity_kw=${cap}${modParam}${saveParam}`);
        if (json.status === "success") {
            document.getElementById("demo-out-system-kw").textContent = `${formatNumber(json.predicted_system_ac_kw, 2)} kW`;
            document.getElementById("demo-out-capacity-subtext").textContent = isNight ? "Nighttime: Zero generation" : `For ${json.capacity_kw} kW system`;
            document.getElementById("demo-out-yield-fraction").textContent = formatNumber(json.yield_fraction_per_kw, 4);
            document.getElementById("demo-out-utility-kw").textContent = `${formatNumber(json.predicted_utility_ac_kw, 1)} kW`;
            if (shouldSave) {
                await loadStoredHistory();
            }
        }
    } catch (err) {
        console.error("Single-point demo prediction failed", err);
    }
}

// 5. Deviation Analysis (Dashboard Only)
async function loadDeviationReplay() {
    try {
        const json = await fetchJson("/api/deviation?limit=60");
        if (json.status !== "success") return;

        const data = json.data;
        document.getElementById("dev-threshold-val").textContent = `${data.threshold_kw.toFixed(1)} kW`;
        document.getElementById("dev-unusual-val").textContent = `${data.summary.total_unusual} / ${data.total_records_replayed}`;
        renderDeviationChart(data.records);
    } catch (err) {
        console.error("Failed to load deviation replay", err);
    }
}

function renderDeviationChart(records) {
    const ctx = document.getElementById("deviation-chart");
    if (!ctx) return;
    if (deviationChart) deviationChart.destroy();

    deviationChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: records.map((r) => r.timestamp.slice(5)),
            datasets: [
                {
                    label: "Actual Generation (kW)",
                    data: records.map((r) => r.actual_kw),
                    borderColor: "#0284c7",
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    pointRadius: (c) => (records[c.dataIndex] && records[c.dataIndex].is_unusual ? 5 : 2),
                    pointBackgroundColor: (c) => (records[c.dataIndex] && records[c.dataIndex].is_unusual ? "#dc2626" : "#0284c7")
                },
                {
                    label: "Predicted Generation (kW)",
                    data: records.map((r) => r.predicted_kw),
                    borderColor: "#d97706",
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    borderDash: [3, 3],
                    pointRadius: 2
                }
            ]
        },
        options: {
            animation: { duration: 150 },
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                x: { ticks: { maxTicksLimit: 12 }, grid: { display: false } },
                y: { title: { display: true, text: "Generation (kW)" }, beginAtZero: true }
            }
        }
    });
}

function onDevInputChange(isTimeChange = false) {
    if (isTimeChange && isNightTime(document.getElementById("dev-time").value)) {
        document.getElementById("dev-irrad").value = 0;
    }
    syncAutoModTemp("dev", false);
    runDeviationCheck();
}

async function runDeviationCheck() {
    const timeStr = document.getElementById("dev-time").value || "12:30";
    const irrad = parseFloat(document.getElementById("dev-irrad").value) || 0.0;
    const temp = parseFloat(document.getElementById("dev-temp").value) || 30.0;
    const actualKw = parseFloat(document.getElementById("dev-actual").value) || 0.0;
    const modTempEl = document.getElementById("dev-mod-temp");
    const modParam = (modTempEl && modTempEl.value !== "") ? `&module_temp=${encodeURIComponent(modTempEl.value)}` : "";

    try {
        const url = `/api/check-deviation?actual_kw=${actualKw}&ambient_temp=${temp}&irradiation=${irrad}&time_str=${encodeURIComponent(timeStr)}${modParam}`;
        const json = await fetchJson(url);
        if (json.status !== "success") return;

        const data = json.data;
        document.getElementById("dev-expected-kw").textContent = `${formatNumber(data.predicted_kw, 1)} kW`;

        const devEl = document.getElementById("dev-deviation-kw");
        devEl.textContent = `${data.deviation_kw >= 0 ? "+" : ""}${formatNumber(data.deviation_kw, 1)} kW`;
        document.getElementById("dev-deviation-pct").textContent = `${data.deviation_percent >= 0 ? "+" : ""}${formatNumber(data.deviation_percent, 1)}% from expected`;

        let color = "var(--primary)";
        let badgeClass = "badge-info";
        if (data.status === "Normal") {
            color = "var(--success)";
            badgeClass = "badge-success";
        } else if (data.status === "Unusual underperformance") {
            color = "var(--warning)";
            badgeClass = "badge-warning";
        } else if (data.status === "Possible sensor issue") {
            color = "var(--danger)";
            badgeClass = "badge-danger";
        }

        devEl.style.color = color;
        document.getElementById("dev-status-wrap").innerHTML = `<span class="badge ${badgeClass}">${data.status}</span>`;
        document.getElementById("dev-status-subtext").textContent = `Threshold: ${data.threshold_kw.toFixed(1)} kW`;
        document.getElementById("dev-explanation-box").innerHTML = `<strong>Evaluation:</strong> ${data.explanation}`;
    } catch (err) {
        console.error("Deviation check failed", err);
    }
}

function loadDeviationPreset(name) {
    const p = DEVIATION_PRESETS[name];
    if (!p) return;
    document.getElementById("dev-time").value = p.time;
    document.getElementById("dev-irrad").value = p.irrad;
    document.getElementById("dev-temp").value = p.temp;
    document.getElementById("dev-actual").value = p.actual;
    resetAutoModTemp("dev");
}

// 6. Saved Database Records Viewer & Delete Actions
let activeHistoryTable = "weather_records";
let cachedHistoryData = null;

const HISTORY_TABLES = {
    weather_records: {
        key: "weather_records",
        headers: ["ID", "Location", "Temp / Solar", "Cloud / Wind", "Saved At", "Action"],
        cells: (r) => [
            `#${r.id}`,
            `${escapeHtml(r.location)}, ${escapeHtml(r.state)}`,
            `${formatNumber(r.temperature, 1)} C / ${formatNumber(r.solar_radiation, 0)} W/m2`,
            `${formatNumber(r.cloud_cover, 0)}% / ${formatNumber(r.wind_speed, 1)} km/h`,
            escapeHtml(r.fetched_at || "--")
        ]
    },
    solar_potential_records: {
        key: "solar_potential_records",
        headers: ["ID", "Coordinates", "Annual PSH", "Source", "Saved At", "Action"],
        cells: (r) => [
            `#${r.id}`,
            `${Number(r.latitude).toFixed(2)}, ${Number(r.longitude).toFixed(2)}`,
            `${formatNumber(r.annual_psh, 2)} kWh/m2/day`,
            escapeHtml(r.source || "--"),
            escapeHtml(r.fetched_at || "--")
        ]
    },
    prediction_logs: {
        key: "prediction_logs",
        headers: ["ID", "Endpoint", "Capacity", "Predicted Output", "Details / Time", "Action"],
        cells: (r) => {
            const unit = r.endpoint === "/api/prediction" ? "kWh (24h)" : "kW";
            return [
                `#${r.id}`,
                escapeHtml(r.endpoint || "--"),
                r.capacity_kw ? `${formatNumber(r.capacity_kw, 0)} kW` : "--",
                `${formatNumber(r.predicted_value, 2)} ${unit}`,
                `${escapeHtml(r.details || "--")} (${escapeHtml(r.created_at || "--")})`
            ];
        }
    },
    energy_analysis: {
        key: "records",
        headers: ["ID", "Location & Industry", "Plan / Size", "Savings / Payback", "Saved At", "Action"],
        cells: (r) => [
            `#${r.id}`,
            `${escapeHtml(r.location)}, ${escapeHtml(r.state)} (${escapeHtml(r.industry_type)})`,
            `${escapeHtml(r.recommendation)} / ${formatNumber(r.recommended_capacity_kw, 1)} kW`,
            `${formatINR(r.annual_savings)} / ${formatNumber(r.payback_years, 1)} yrs`,
            escapeHtml(r.created_at || "--")
        ]
    }
};

function selectHistoryTable(tableName) {
    if (!HISTORY_TABLES[tableName]) return;
    activeHistoryTable = tableName;
    renderHistoryTable();
}

async function loadStoredHistory() {
    try {
        const json = await fetchJson("/api/history?limit=25");
        if (json.status !== "success") return;

        cachedHistoryData = json;
        const badge = document.getElementById("db-backend-badge");
        if (badge) {
            const backendName = json.database_backend || "Unavailable";
            badge.textContent = backendName;
            badge.className = backendName.startsWith("MySQL") ? "badge badge-success" : "badge badge-warning";
        }

        Object.keys(HISTORY_TABLES).forEach((tbl) => {
            const countEl = document.getElementById(`count-${tbl}`);
            const rows = json[HISTORY_TABLES[tbl].key] || [];
            if (countEl) countEl.textContent = rows.length;
        });

        renderHistoryTable();
    } catch (err) {
        console.error("Failed to load database history", err);
        const bodyEl = document.getElementById("history-table-body");
        if (bodyEl) {
            bodyEl.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--danger);">Could not load database records. Click Refresh to try again.</td></tr>`;
        }
    }
}

function renderHistoryTable() {
    document.querySelectorAll(".history-tab-btn").forEach((btn) => {
        const isActive = btn.dataset.table === activeHistoryTable;
        btn.style.backgroundColor = isActive ? "var(--primary)" : "var(--bg-main)";
        btn.style.color = isActive ? "#ffffff" : "var(--text-secondary)";
        btn.style.borderColor = isActive ? "var(--primary)" : "var(--border-color)";
    });

    const headEl = document.getElementById("history-table-head");
    const bodyEl = document.getElementById("history-table-body");
    if (!headEl || !bodyEl) return;

    const meta = HISTORY_TABLES[activeHistoryTable];
    headEl.innerHTML = `<tr>${meta.headers.map((h) => `<th>${h}</th>`).join("")}</tr>`;

    const rows = (cachedHistoryData && cachedHistoryData[meta.key]) ? cachedHistoryData[meta.key] : [];
    if (rows.length === 0) {
        bodyEl.innerHTML = `<tr><td colspan="${meta.headers.length}" style="text-align: center; color: var(--text-muted);">No records stored in this table yet.</td></tr>`;
        return;
    }

    bodyEl.innerHTML = rows.map((row) => {
        const cols = meta.cells(row).map((c) => `<td>${c}</td>`).join("");
        return `<tr>${cols}<td><button class="btn-sm" style="color: var(--danger); border-color: #fecaca;" onclick="removeHistoryRow('${activeHistoryTable}', ${row.id})">Remove</button></td></tr>`;
    }).join("");
}

async function deleteHistoryPath(endpointPath, actionLabel) {
    try {
        const res = await fetch(`${API_BASE}${endpointPath}`, { method: "DELETE" });
        if (res.ok) await loadStoredHistory();
    } catch (err) {
        console.error(`Failed to ${actionLabel}`, err);
    }
}

function removeHistoryRow(tableName, rowId) {
    return deleteHistoryPath(`/api/history/${encodeURIComponent(tableName)}/${rowId}`, "delete record");
}

function clearActiveHistoryTable() {
    if (!window.confirm(`Remove all rows from ${activeHistoryTable}?`)) return;
    return deleteHistoryPath(`/api/history/${encodeURIComponent(activeHistoryTable)}`, "clear table");
}
