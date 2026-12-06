// Options Comparison visualization logic.

let costChart = null;
let cumulativeChart = null;

document.addEventListener("DOMContentLoaded", () => {
    renderNavigation("comparison");
    loadComparison(getCurrentLocation());

    window.addEventListener("locationUpdated", (e) => {
        loadComparison(e.detail);
    });
});

async function loadComparison(loc) {
    showPageLoading("Loading 25-year solar comparison...");
    try {
        let extraParams = "";
        try {
            const saved = JSON.parse(localStorage.getItem("solar_feasibility_prefs") || "null");
            if (saved && saved.industry) {
                extraParams += `&industry=${encodeURIComponent(saved.industry)}`;
                if (saved.connected_load_kw) extraParams += `&connected_load_kw=${encodeURIComponent(saved.connected_load_kw)}`;
            }
        } catch (e) {}

        const json = await fetchJson(`/api/feasibility?${buildLocationQuery(loc)}${extraParams}&save=0`);
        if (json.status !== "success") return;
        hidePageStatus();

        const data = json.data;
        const grid = data.options_comparison.grid_only;
        const hybrid = data.options_comparison.hybrid;
        const smax = data.options_comparison.solar_max;

        // Card 1: Grid Only
        document.getElementById("grid-cost-val").textContent = formatINR(grid.annual_cost);
        document.getElementById("grid-rate-val").textContent = `Rs ${grid.cost_per_kwh.toFixed(2)} / kWh`;

        // Card 2: Hybrid
        const hybridBadge = document.getElementById("hybrid-opt-badge");
        const isGridOnly = data.recommendation && data.recommendation.decision === "GRID ONLY";
        hybridBadge.className = `badge ${isGridOnly ? "badge-info" : "badge-success"}`;
        hybridBadge.textContent = isGridOnly ? "OPTIONAL" : "OPTIMAL";

        document.getElementById("hybrid-title").textContent = `Option 2: ${hybrid.name}`;
        document.getElementById("hybrid-cost-val").textContent = formatINR(hybrid.annual_cost);
        document.getElementById("hybrid-capex-val").textContent = formatINR(hybrid.installation_cost);
        document.getElementById("hybrid-payback-val").textContent = `${hybrid.payback_years.toFixed(1)} Yrs (${formatINR(hybrid.annual_savings)}/yr)`;

        // Card 3: Solar-Max
        document.getElementById("solarmax-cost-val").textContent = formatINR(smax.annual_cost);
        document.getElementById("solarmax-capex-val").textContent = formatINR(smax.installation_cost);
        document.getElementById("solarmax-payback-val").textContent = `${smax.payback_years.toFixed(1)} Yrs (${formatINR(smax.annual_savings)}/yr)`;

        renderCostBarChart(grid, hybrid, smax);
        renderCumulativeChart(hybrid, smax);
    } catch (err) {
        console.error("Failed to load options comparison", err);
        showPageError("Could not load options comparison right now.", () => loadComparison(loc));
    }
}

function renderCostBarChart(grid, hybrid, smax) {
    const ctx = document.getElementById("annual-cost-chart");
    if (!ctx) return;
    if (costChart) costChart.destroy();

    costChart = new Chart(ctx, {
        type: "bar",
        data: {
            labels: ["Grid Only (Baseline)", hybrid.name, "Solar-Max (100%)"],
            datasets: [
                {
                    label: "Annual Energy Bill (INR)",
                    data: [grid.annual_cost, hybrid.annual_cost, smax.annual_cost],
                    backgroundColor: ["#94a3b8", "#0284c7", "#d97706"],
                    borderRadius: 4
                }
            ]
        },
        options: {
            animation: { duration: 150 },
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: {
                    title: { display: true, text: "Annual Cost (INR)" },
                    beginAtZero: true,
                    ticks: { callback: (v) => "Rs " + (v / 100000).toFixed(1) + " L" }
                }
            }
        }
    });
}

function renderCumulativeChart(hybrid, smax) {
    const ctx = document.getElementById("cumulative-savings-chart");
    if (!ctx) return;

    const years = Array.from({ length: 26 }, (_, i) => `Yr ${i}`);
    const hybridCurve = hybrid.cashflow_25yr || [];
    const smaxCurve = smax.cashflow_25yr || [];

    if (cumulativeChart) cumulativeChart.destroy();

    cumulativeChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: years,
            datasets: [
                {
                    label: hybrid.name,
                    data: hybridCurve,
                    borderColor: "#0284c7",
                    backgroundColor: "rgba(2, 132, 199, 0.1)",
                    borderWidth: 2,
                    tension: 0.25,
                    fill: false
                },
                {
                    label: "Solar-Max (100%)",
                    data: smaxCurve,
                    borderColor: "#d97706",
                    backgroundColor: "rgba(217, 119, 6, 0.1)",
                    borderWidth: 2,
                    tension: 0.25,
                    fill: false
                }
            ]
        },
        options: {
            animation: { duration: 150 },
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                y: {
                    title: { display: true, text: "Cumulative Net Cashflow (INR)" },
                    ticks: { callback: (v) => "Rs " + (v / 100000).toFixed(1) + " L" }
                }
            }
        }
    });
}
