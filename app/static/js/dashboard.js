/**
 * AI-POWERED FOOD WASTE PREDICTION SYSTEM
 * Module: app/static/js/dashboard.js
 * Description: Interactive Chart.js visual analytics for both Core Operations
 * and the Food Waste Impact & Reduction Tracking Overview.
 */

document.addEventListener("DOMContentLoaded", function () {
    // 1. Fetch Core Operations Chart Data
    fetch("/api/chart-data")
        .then((response) => response.json())
        .then((data) => {
            if (data && data.dates && data.dates.length > 0) {
                renderConsumptionChart(data);
                renderWastePctChart(data);
            }
        })
        .catch((error) => console.error("Error loading core chart data:", error));

    // 2. Fetch Impact & Reduction Visualizations Data
    const impactParams = window.location.search || "";
    fetch("/api/impact/charts" + impactParams)
        .then((response) => response.json())
        .then((res) => {
            if (res && res.status === "success" && res.charts) {
                renderBaselineVsCurrentChart(res.charts.baseline_vs_current);
                renderWeeklyReductionChart(res.charts.weekly_reduction);
                renderMonthlyReductionChart(res.charts.monthly_reduction);
                renderActualVsPredictedChart(res.charts.actual_vs_predicted);
            }
        })
        .catch((error) => console.error("Error loading impact charts:", error));
});

/* ========================================================================= */
/* CORE OPERATIONS CHARTS                                                    */
/* ========================================================================= */

function renderConsumptionChart(data) {
    const ctx = document.getElementById("consumptionChart");
    if (!ctx) return;

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: data.dates,
            datasets: [
                {
                    label: "Prepared Meals",
                    data: data.prepared,
                    backgroundColor: "rgba(2, 136, 209, 0.75)",
                    borderColor: "#0288d1",
                    borderWidth: 1,
                    borderRadius: 4,
                },
                {
                    label: "Consumed Meals",
                    data: data.consumed,
                    backgroundColor: "rgba(46, 125, 50, 0.85)",
                    borderColor: "#2e7d32",
                    borderWidth: 1,
                    borderRadius: 4,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { font: { size: 12 } } },
                tooltip: {
                    callbacks: {
                        afterLabel: function (context) {
                            const index = context.dataIndex;
                            const prep = data.prepared[index];
                            const cons = data.consumed[index];
                            const waste = prep - cons;
                            return `Unconsumed Waste: ${waste} meals (${data.waste_percentages[index]}%)`;
                        },
                    },
                },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: { color: "#f1f5f9" },
                    title: { display: true, text: "Meal Count" },
                },
                x: { grid: { display: false } },
            },
        },
    });
}

function renderWastePctChart(data) {
    const ctx = document.getElementById("wastePctChart");
    if (!ctx) return;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.dates,
            datasets: [
                {
                    label: "Waste Percentage (%)",
                    data: data.waste_percentages,
                    borderColor: "#f57c00",
                    backgroundColor: "rgba(245, 124, 0, 0.1)",
                    borderWidth: 2,
                    fill: true,
                    tension: 0.3,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "top" } },
            scales: {
                y: {
                    beginAtZero: true,
                    suggestedMax: 30,
                    grid: { color: "#f1f5f9" },
                    title: { display: true, text: "Waste % of Prepared" },
                },
                x: { grid: { display: false } },
            },
        },
    });
}

/* ========================================================================= */
/* FOOD WASTE IMPACT & REDUCTION VISUALIZATIONS                              */
/* ========================================================================= */

function renderBaselineVsCurrentChart(data) {
    const ctx = document.getElementById("baselineVsCurrentChart");
    if (!ctx || !data) return;

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Baseline Waste Rate (%)",
                    data: data.baseline_rates,
                    backgroundColor: "rgba(239, 68, 68, 0.75)",
                    borderColor: "#dc2626",
                    borderWidth: 1,
                    borderRadius: 4,
                },
                {
                    label: "Current Waste Rate (%)",
                    data: data.current_rates,
                    backgroundColor: "rgba(34, 197, 94, 0.85)",
                    borderColor: "#16a34a",
                    borderWidth: 1,
                    borderRadius: 4,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
                tooltip: {
                    callbacks: {
                        afterLabel: function (context) {
                            const idx = context.dataIndex;
                            const isBase = context.datasetIndex === 0;
                            const kg = isBase ? data.baseline_daily_kg[idx] : data.current_daily_kg[idx];
                            return `Daily Average: ${kg} kg`;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    suggestedMax: 35,
                    title: { display: true, text: "Waste %" },
                    grid: { color: "#f1f5f9" },
                },
                x: { grid: { display: false } },
            },
        },
    });
}

function renderWeeklyReductionChart(data) {
    const ctx = document.getElementById("weeklyReductionChart");
    if (!ctx || !data) return;

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: data.labels,
            datasets: [
                {
                    type: "bar",
                    label: "Food Saved (kg)",
                    data: data.food_saved_kg,
                    backgroundColor: "rgba(16, 185, 129, 0.8)",
                    borderColor: "#059669",
                    borderWidth: 1,
                    borderRadius: 4,
                    yAxisID: "y",
                },
                {
                    type: "line",
                    label: "Reduction %",
                    data: data.reduction_percentages,
                    borderColor: "#3b82f6",
                    backgroundColor: "#3b82f6",
                    borderWidth: 2,
                    pointRadius: 3,
                    tension: 0.2,
                    yAxisID: "y1",
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    position: "left",
                    title: { display: true, text: "kg Saved" },
                    grid: { color: "#f1f5f9" },
                },
                y1: {
                    beginAtZero: true,
                    position: "right",
                    suggestedMax: 100,
                    title: { display: true, text: "Reduction %" },
                    grid: { display: false },
                },
                x: { grid: { display: false } },
            },
        },
    });
}

function renderMonthlyReductionChart(data) {
    const ctx = document.getElementById("monthlyReductionChart");
    if (!ctx || !data) return;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Waste Reduction %",
                    data: data.reduction_percentages,
                    borderColor: "#10b981",
                    backgroundColor: "rgba(16, 185, 129, 0.15)",
                    fill: true,
                    borderWidth: 2.5,
                    pointRadius: 4,
                    tension: 0.3,
                },
                {
                    label: "Observed Waste %",
                    data: data.waste_rates,
                    borderColor: "#f59e0b",
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    borderDash: [5, 5],
                    pointRadius: 3,
                    tension: 0.3,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    suggestedMax: 60,
                    title: { display: true, text: "Percentage (%)" },
                    grid: { color: "#f1f5f9" },
                },
                x: { grid: { display: false } },
            },
        },
    });
}

function renderActualVsPredictedChart(data) {
    const ctx = document.getElementById("actualVsPredictedChart");
    if (!ctx || !data) return;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Prepared Meals",
                    data: data.prepared_meals,
                    borderColor: "#94a3b8",
                    backgroundColor: "rgba(148, 163, 184, 0.1)",
                    borderWidth: 1.5,
                    borderDash: [4, 4],
                    pointRadius: 2,
                },
                {
                    label: "AI Predicted Demand",
                    data: data.ai_predicted,
                    borderColor: "#3b82f6",
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    pointRadius: 3,
                },
                {
                    label: "Actual Consumed",
                    data: data.actual_consumed,
                    borderColor: "#10b981",
                    backgroundColor: "rgba(16, 185, 129, 0.1)",
                    borderWidth: 2,
                    fill: true,
                    pointRadius: 3,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
                tooltip: {
                    callbacks: {
                        afterLabel: function (context) {
                            const idx = context.dataIndex;
                            const w = data.wasted_meals[idx];
                            return `Unconsumed Surplus: ${w} meals`;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: false,
                    title: { display: true, text: "Meals" },
                    grid: { color: "#f1f5f9" },
                },
                x: { grid: { display: false } },
            },
        },
    });
}
