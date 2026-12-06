// Model Architecture and Benchmark visualization module.

let maeChart = null;

document.addEventListener("DOMContentLoaded", () => {
    renderNavigation("model");
    loadModelMetrics();
});

async function loadModelMetrics() {
    showPageLoading("Loading model evaluation metrics...");
    try {
        const json = await fetchJson("/api/model-metrics");
        if (json.status === "success" && json.final_test_evaluation) {
            hidePageStatus();
            applyMetrics(json.models_comparison, json.final_test_evaluation);
        }
    } catch (err) {
        console.error("Failed to fetch model metrics", err);
        showPageError("Could not load model benchmark metrics right now.", loadModelMetrics);
        const tbody = document.getElementById("metrics-table-body");
        if (tbody) {
            tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--danger);">Failed to load model metrics. Click Retry above.</td></tr>`;
        }
    }
}

function applyMetrics(comparisonList, testEval) {
    populateMetricsTable(comparisonList);
    renderMAEChart(comparisonList);

    document.getElementById("model-plant-title").textContent = `Selected Model: ${testEval.model || "Random Forest Regressor Pipeline"}`;
    document.getElementById("model-plant-tag").textContent = testEval.test_dataset;
    document.getElementById("model-test-mae").textContent = `${testEval.mae.toFixed(2)} kW`;
    document.getElementById("model-test-rmse").textContent = `${testEval.rmse.toFixed(2)} kW`;
    document.getElementById("model-test-r2").textContent = testEval.r2_score.toFixed(4);
    document.getElementById("model-test-r2-subtext").textContent = `${(testEval.r2_score * 100).toFixed(1)}% of AC power variance explained`;
    document.getElementById("model-plant-explanation").textContent = testEval.explanation || "";
}

function populateMetricsTable(models) {
    const tbody = document.getElementById("metrics-table-body");
    if (!tbody) return;

    tbody.innerHTML = models.map((m) => {
        const isSelected = m.model.includes("Selected");
        return `
        <tr ${isSelected ? 'style="background-color: #ecfdf5; font-weight: 700;"' : ""}>
            <td>${m.model}${isSelected ? '<span class="badge badge-success" style="margin-left: 0.3rem;">Selected</span>' : ""}</td>
            <td>${m.mae.toFixed(2)}</td>
            <td>${m.rmse.toFixed(2)}</td>
            <td style="color: ${isSelected ? "var(--success)" : "var(--text-primary)"};">${m.r2.toFixed(4)}</td>
        </tr>`;
    }).join("");
}

function renderMAEChart(models) {
    const ctx = document.getElementById("model-mae-chart");
    if (!ctx) return;
    if (maeChart) maeChart.destroy();

    maeChart = new Chart(ctx, {
        type: "bar",
        data: {
            labels: models.map((m) => m.model.replace(" (Selected)", "").replace("Tuned ", "")),
            datasets: [
                {
                    label: "MAE (kW)",
                    data: models.map((m) => m.mae),
                    backgroundColor: models.map((m) => m.model.includes("Selected") ? "#059669" : "#0284c7"),
                    borderRadius: 4
                }
            ]
        },
        options: {
            animation: { duration: 150 },
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { ticks: { autoSkip: false, maxRotation: 25, minRotation: 0 } },
                y: { title: { display: true, text: "Mean Absolute Error (kW)" }, beginAtZero: true }
            }
        }
    });
}
