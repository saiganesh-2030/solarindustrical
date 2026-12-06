// Simple Feasibility Analysis controller with instant load scaling.

const INDUSTRY_DEFAULT_LOADS = {
    "Light Manufacturing": 250,
    "Textile Mill": 500,
    "Food Processing": 300,
    "Cold Storage": 180,
    "IT & Office Park": 400,
    "Large Machining & Fabrication": 750
};

let baseData = null;
let capTimer = null;
let activeController = null;

document.addEventListener("DOMContentLoaded", () => {
    renderNavigation("feasibility");

    const indSelect = document.getElementById("industry-select");
    const capInput = document.getElementById("industry-capacity-input");

    if (indSelect && capInput) {
        capInput.value = INDUSTRY_DEFAULT_LOADS[indSelect.value] || 250;

        indSelect.addEventListener("change", () => {
            capInput.value = INDUSTRY_DEFAULT_LOADS[indSelect.value] || 250;
            loadFeasibilityAnalysis(getCurrentLocation());
        });

        capInput.addEventListener("input", () => {
            applyInstantCapacity();
            clearTimeout(capTimer);
            capTimer = setTimeout(() => loadFeasibilityAnalysis(getCurrentLocation()), 350);
        });

        capInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                triggerReanalysis();
            }
        });
    }

    loadFeasibilityAnalysis(getCurrentLocation(), false);
    window.addEventListener("locationUpdated", (e) => {
        loadFeasibilityAnalysis(e.detail, Boolean(e.detail && e.detail._isUserSearch));
    });
});

function getEnteredCapacity() {
    const val = parseFloat(document.getElementById("industry-capacity-input").value);
    return (!isNaN(val) && val > 0) ? val : null;
}

function applyInstantCapacity() {
    const val = getEnteredCapacity();
    if (val && baseData) {
        renderFeasibilityDetails(scaleFeasibilityData(baseData, val));
    }
}

function triggerReanalysis() {
    clearTimeout(capTimer);
    applyInstantCapacity();
    loadFeasibilityAnalysis(getCurrentLocation());
}

// Rescale solar size, cost, and savings linearly when factory load (kW) changes.
function scaleFeasibilityData(data, newLoadKw) {
    const ratio = newLoadKw / (data.inputs.connected_load_kw || 1);
    const isGridOnly = data.recommendation.decision === "GRID ONLY";

    const scaledSizes = {};
    for (const key of ["25", "50", "75", "100"]) {
        const s = data.system_sizes_evaluated[key];
        scaledSizes[key] = {
            percentage: s.percentage,
            capacity_kw: +(s.capacity_kw * ratio).toFixed(1),
            installation_cost: +(s.installation_cost * ratio).toFixed(2),
            annual_generation_kwh: +(s.annual_generation_kwh * ratio).toFixed(2),
            annual_co2_offset_tonnes: +((s.annual_co2_offset_tonnes || 0) * ratio).toFixed(1),
            annual_savings: +(s.annual_savings * ratio).toFixed(2),
            payback_years: s.payback_years,
            net_25yr_savings: +(s.net_25yr_savings * ratio).toFixed(2)
        };
    }

    const scaled = JSON.parse(JSON.stringify(data));
    scaled.inputs.connected_load_kw = newLoadKw;
    scaled.intermediate_calculations.daily_demand_kwh = +(data.intermediate_calculations.daily_demand_kwh * ratio).toFixed(2);
    scaled.options_comparison.grid_only.annual_cost = +(data.options_comparison.grid_only.annual_cost * ratio).toFixed(2);
    scaled.system_sizes_evaluated = scaledSizes;
    scaled.recommendation.recommended_capacity_kw = isGridOnly ? 0 : +(data.recommendation.recommended_capacity_kw * ratio).toFixed(1);
    scaled.recommendation.annual_savings = isGridOnly ? 0 : +(data.recommendation.annual_savings * ratio).toFixed(2);
    scaled.recommendation.annual_co2_offset_tonnes = isGridOnly ? 0 : +(data.recommendation.annual_co2_offset_tonnes * ratio).toFixed(1);
    return scaled;
}

async function loadFeasibilityAnalysis(loc, shouldSave = false) {
    const industry = document.getElementById("industry-select").value || "Light Manufacturing";
    const capVal = getEnteredCapacity();
    localStorage.setItem("solar_feasibility_prefs", JSON.stringify({ industry, connected_load_kw: capVal }));
    const capParam = capVal ? `&connected_load_kw=${encodeURIComponent(capVal)}` : "";
    const saveParam = `&save=${shouldSave ? "1" : "0"}`;

    if (!baseData) {
        showPageLoading("Calculating solar sizing, savings, and payback...");
    }

    if (activeController) activeController.abort();
    activeController = new AbortController();

    try {
        const url = `/api/feasibility?${buildLocationQuery(loc)}&industry=${encodeURIComponent(industry)}${capParam}${saveParam}`;
        const json = await fetchJson(url, { signal: activeController.signal });
        if (json.status !== "success") return;

        hidePageStatus();
        baseData = json.data;
        const liveCap = getEnteredCapacity();
        if (liveCap && Math.abs(liveCap - baseData.inputs.connected_load_kw) > 0.01) {
            renderFeasibilityDetails(scaleFeasibilityData(baseData, liveCap));
        } else {
            renderFeasibilityDetails(baseData);
        }
    } catch (err) {
        if (err.name === "AbortError") return;
        console.error("Failed to run feasibility analysis", err);
        showPageError("Failed to calculate feasibility analysis right now.", () => loadFeasibilityAnalysis(loc));
        const tbody = document.getElementById("sizes-table-body");
        if (tbody && !baseData) {
            tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--danger);">Could not load sizing options. Click Retry above.</td></tr>`;
        }
    }
}

function renderFeasibilityDetails(data) {
    const inputs = data.inputs;
    const inter = data.intermediate_calculations;
    const sizes = data.system_sizes_evaluated;
    const rec = data.recommendation;

    const isGridOnly = rec.decision === "GRID ONLY";
    const decimals = inputs.connected_load_kw % 1 === 0 ? 0 : 1;
    const loadStr = formatNumber(inputs.connected_load_kw, decimals);

    document.getElementById("tariff-val-display").textContent = `Rs ${inputs.grid_tariff_per_kwh.toFixed(2)} / kWh`;
    document.getElementById("tariff-discom-text").textContent = `State: ${inputs.state} | Rate Source: ${inputs.tariff_source}`;
    document.getElementById("industry-desc-text").textContent = `${inputs.industry_type}: ${inputs.industry_description}. Evaluating for ${loadStr} kW factory load (${formatNumber(inter.daily_demand_kwh, 0)} kWh/day demand).`;
    document.getElementById("daily-demand-badge").textContent = `Daily Demand: ${formatNumber(inter.daily_demand_kwh, 0)} kWh | Grid Bill: ${formatINR(data.options_comparison.grid_only.annual_cost)}/yr`;

    const decBadge = document.getElementById("final-decision-badge");
    decBadge.textContent = rec.decision;
    decBadge.style.color = isGridOnly ? "var(--text-secondary)" : "var(--primary)";

    // Hide solar recommendation KPIs when GRID ONLY is the outcome.
    document.getElementById("final-best-subtext").textContent = isGridOnly ? "No solar installation recommended" : "Highest 25-year net savings";
    document.getElementById("final-kpis-grid").style.gridTemplateColumns = isGridOnly ? "1fr" : "";
    for (const boxId of ["kpi-solar-size", "kpi-solar-savings", "kpi-solar-payback"]) {
        document.getElementById(boxId).style.display = isGridOnly ? "none" : "";
    }

    document.getElementById("final-cap-val").textContent = isGridOnly ? "None" : `${formatNumber(rec.recommended_capacity_kw, 1)} kW`;
    document.getElementById("final-cap-subtext").textContent = `For ${loadStr} kW factory load`;
    document.getElementById("final-savings-val").textContent = isGridOnly ? "None" : formatINR(rec.annual_savings);
    document.getElementById("final-payback-val").textContent = (!isGridOnly && rec.payback_years !== null) ? `${rec.payback_years.toFixed(1)} Yrs` : "N/A";
    document.getElementById("final-co2-subtext").textContent = `CO2 avoided: ${(!isGridOnly && rec.annual_co2_offset_tonnes) ? rec.annual_co2_offset_tonnes.toFixed(1) : "0.0"} t/yr`;
    document.getElementById("final-rec-text").textContent = rec.summary;
    document.getElementById("feas-conf-badge").innerHTML = renderConfidenceBadge(rec.confidence);

    document.getElementById("sizes-table-body").innerHTML = ["25", "50", "75", "100"].map((key) => {
        const s = sizes[key];
        const isRec = !isGridOnly && (rec.recommended_capacity_kw === s.capacity_kw);
        const savColor = s.annual_savings > 0 ? "var(--success)" : "var(--danger)";
        const netColor = s.net_25yr_savings > 0 ? "var(--primary)" : "var(--danger)";
        return `
        <tr ${isRec ? 'style="background-color: #ecfdf5; font-weight: 600;"' : ""}>
            <td><strong>${s.percentage}% Sizing</strong>${isRec ? '<span class="badge badge-success" style="margin-left: 0.35rem;">Recommended</span>' : ""}</td>
            <td>${formatNumber(s.capacity_kw, 1)} kW</td>
            <td>${formatINR(s.installation_cost)}</td>
            <td>${formatNumber(s.annual_generation_kwh, 0)}</td>
            <td style="color: var(--success); font-weight: 600;">${formatNumber(s.annual_co2_offset_tonnes, 1)} t</td>
            <td style="color: ${savColor}; font-weight: 700;">${formatINR(s.annual_savings)}</td>
            <td><strong>${s.payback_years.toFixed(1)} Yrs</strong></td>
            <td style="color: ${netColor}; font-weight: 700;">${formatINR(s.net_25yr_savings)}</td>
        </tr>`;
    }).join("");

    const co2Box = document.getElementById("co2-explanation-box");
    if (co2Box) {
        const refOpt = isGridOnly ? sizes["100"] : (Object.values(sizes).find((s) => s.capacity_kw === rec.recommended_capacity_kw) || sizes["100"]);
        const annualGen = refOpt ? refOpt.annual_generation_kwh : 0;
        const annualCo2 = refOpt ? refOpt.annual_co2_offset_tonnes : 0;
        const life25Co2 = (annualGen * 23.5618 * 0.82) / 1000.0; // 25-year cumulative factor with 0.5%/yr degradation
        const noteIntro = isGridOnly
            ? `No solar installation is currently recommended, so CO2 avoided is 0.0 t/yr. For comparison, a ${formatNumber(refOpt.capacity_kw, 1)} kW (100%) system would generate`
            : `Your recommended <strong>${formatNumber(refOpt.capacity_kw, 1)} kW</strong> solar plant generates`;
        co2Box.innerHTML =
            `<strong>How Solar Panels Reduce CO2 Emissions:</strong> Solar generation directly replaces fossil-fuel grid power (India CEA baseline emission factor: <strong>0.82 kg CO2/kWh</strong>). ${noteIntro} <strong>${formatNumber(annualGen, 0)} kWh/yr</strong>, avoiding <code>(${formatNumber(annualGen, 0)} * 0.82) / 1000 = ${formatNumber(annualCo2, 1)} tonnes/year</code> (about <strong>${formatNumber(life25Co2, 0)} tonnes</strong> of CO2 over 25 years).`;
    }
}
