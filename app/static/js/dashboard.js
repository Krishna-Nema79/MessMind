/**
 * MESSMIND — Dashboard Chart.js Analytics & Segmented Tab Workspace
 */

const MM_PALETTE = {
    brand: "#1F5E3B",
    brandFill: "rgba(31, 94, 59, 0.85)",
    brandSoft: "rgba(31, 94, 59, 0.12)",
    accent: "#315B7C",
    accentFill: "rgba(49, 91, 124, 0.80)",
    accentSoft: "rgba(49, 91, 124, 0.10)",
    warning: "#925410",
    warningSoft: "rgba(146, 84, 16, 0.10)",
    danger: "#B42318",
    dangerFill: "rgba(180, 35, 24, 0.72)",
    grid: "#ECECE7",
};

document.addEventListener("DOMContentLoaded", function () {
    let impactChartsPayload = null;
    let activeTabId = "tab-operations";
    const initializedTabs = {
        "tab-operations": true,
        "tab-baseline": false,
        "tab-monthly": false,
    };

    function renderActiveImpactTabIfReady(targetId) {
        if (!impactChartsPayload) return;
        if (targetId === "tab-baseline" && !initializedTabs["tab-baseline"]) {
            initializedTabs["tab-baseline"] = true;
            renderBaselineVsCurrentChart(impactChartsPayload.baseline_vs_current);
            renderWeeklyReductionChart(impactChartsPayload.weekly_reduction);
        } else if (targetId === "tab-monthly" && !initializedTabs["tab-monthly"]) {
            initializedTabs["tab-monthly"] = true;
            renderMonthlyReductionChart(impactChartsPayload.monthly_reduction);
            renderActualVsPredictedChart(impactChartsPayload.actual_vs_predicted);
        }
    }

    // 1. Segmented Chart View Switcher (lazy-initializes hidden Chart.js tabs cleanly)
    const tabButtons = document.querySelectorAll("[data-chart-tab]");
    const tabPanes = document.querySelectorAll(".chart-tab-pane");

    tabButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
            const targetId = this.getAttribute("data-chart-tab");
            activeTabId = targetId;

            tabButtons.forEach(function (b) {
                const isActive = b === btn;
                b.classList.toggle("active", isActive);
                b.setAttribute("aria-selected", isActive ? "true" : "false");
            });

            tabPanes.forEach(function (pane) {
                const isTarget = pane.id === targetId;
                pane.classList.toggle("active", isTarget);
            });

            if (!initializedTabs[targetId] && impactChartsPayload) {
                renderActiveImpactTabIfReady(targetId);
            } else if (typeof Chart !== "undefined") {
                const activePane = document.getElementById(targetId);
                if (activePane) {
                    requestAnimationFrame(function () {
                        activePane.querySelectorAll("canvas").forEach(function (canvas) {
                            const inst = Chart.getChart(canvas);
                            if (inst) inst.resize();
                        });
                    });
                }
            }
        });
    });

    // 2. Fetch Core Operations Chart Data
    fetch("/api/chart-data")
        .then((response) => response.json())
        .then((data) => {
            if (data && data.dates && data.dates.length > 0) {
                renderConsumptionChart(data);
                renderWastePctChart(data);
            }
        })
        .catch((error) => console.error("Error loading core chart data:", error));

    // 3. Fetch Impact & Reduction Visualizations Data (rendered on demand when tab opens)
    const impactParams = window.location.search || "";
    fetch("/api/impact/charts" + impactParams)
        .then((response) => response.json())
        .then((res) => {
            if (res && res.status === "success" && res.charts) {
                impactChartsPayload = res.charts;
                renderActiveImpactTabIfReady(activeTabId);
            }
        })
        .catch((error) => console.error("Error loading impact charts:", error));
});

function baseChartOptions(yTitle) {
    return {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 200 },
        plugins: {
            legend: {
                position: "top",
                align: "end",
                labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "rectRounded", font: { size: 11.5 } },
            },
        },
        scales: {
            y: {
                beginAtZero: true,
                grid: { color: MM_PALETTE.grid },
                border: { display: false },
                title: { display: Boolean(yTitle), text: yTitle, font: { size: 11.5, weight: "500" } },
            },
            x: {
                grid: { display: false },
                border: { display: false },
                ticks: { maxRotation: 0, autoSkip: true, font: { size: 11 } },
            },
        },
    };
}

function renderConsumptionChart(data) {
    const ctx = document.getElementById("consumptionChart");
    if (!ctx) return;

    const opts = baseChartOptions("Meal Portions");
    opts.plugins.tooltip = {
        callbacks: {
            afterLabel: function (context) {
                const idx = context.dataIndex;
                const waste = data.prepared[idx] - data.consumed[idx];
                return `Unconsumed: ${waste} meals (${data.waste_percentages[idx]}%)`;
            },
        },
    };

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: data.dates,
            datasets: [
                {
                    label: "Prepared",
                    data: data.prepared,
                    backgroundColor: MM_PALETTE.accentFill,
                    borderRadius: 3,
                    barPercentage: 0.72,
                },
                {
                    label: "Consumed",
                    data: data.consumed,
                    backgroundColor: MM_PALETTE.brandFill,
                    borderRadius: 3,
                    barPercentage: 0.72,
                },
            ],
        },
        options: opts,
    });
}

function renderWastePctChart(data) {
    const ctx = document.getElementById("wastePctChart");
    if (!ctx) return;

    const opts = baseChartOptions("Waste (%)");
    opts.scales.y.suggestedMax = 25;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.dates,
            datasets: [
                {
                    label: "Waste %",
                    data: data.waste_percentages,
                    borderColor: MM_PALETTE.warning,
                    backgroundColor: MM_PALETTE.warningSoft,
                    borderWidth: 2,
                    fill: true,
                    tension: 0.25,
                    pointRadius: 3,
                    pointHoverRadius: 5,
                },
            ],
        },
        options: opts,
    });
}

function renderBaselineVsCurrentChart(data) {
    const ctx = document.getElementById("baselineVsCurrentChart");
    if (!ctx || !data) return;

    const opts = baseChartOptions("Waste (%)");
    opts.scales.y.suggestedMax = 30;
    opts.plugins.tooltip = {
        callbacks: {
            afterLabel: function (context) {
                const idx = context.dataIndex;
                const kg = context.datasetIndex === 0 ? data.baseline_daily_kg[idx] : data.current_daily_kg[idx];
                return `Daily Average: ${kg} kg`;
            },
        },
    };

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Baseline Rate (%)",
                    data: data.baseline_rates,
                    backgroundColor: MM_PALETTE.dangerFill,
                    borderRadius: 3,
                    barPercentage: 0.65,
                },
                {
                    label: "Current Rate (%)",
                    data: data.current_rates,
                    backgroundColor: MM_PALETTE.brandFill,
                    borderRadius: 3,
                    barPercentage: 0.65,
                },
            ],
        },
        options: opts,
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
                    backgroundColor: MM_PALETTE.brandFill,
                    borderRadius: 3,
                    yAxisID: "y",
                },
                {
                    type: "line",
                    label: "Reduction %",
                    data: data.reduction_percentages,
                    borderColor: MM_PALETTE.accent,
                    backgroundColor: MM_PALETTE.accent,
                    borderWidth: 2,
                    pointRadius: 3,
                    tension: 0.25,
                    yAxisID: "y1",
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: "top",
                    align: "end",
                    labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11.5 } },
                },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    position: "left",
                    title: { display: true, text: "kg Saved", font: { size: 11.5 } },
                    grid: { color: MM_PALETTE.grid },
                    border: { display: false },
                },
                y1: {
                    beginAtZero: true,
                    position: "right",
                    suggestedMax: 100,
                    title: { display: true, text: "Reduction %", font: { size: 11.5 } },
                    grid: { display: false },
                    border: { display: false },
                },
                x: { grid: { display: false }, border: { display: false } },
            },
        },
    });
}

function renderMonthlyReductionChart(data) {
    const ctx = document.getElementById("monthlyReductionChart");
    if (!ctx || !data) return;

    const opts = baseChartOptions("Percentage (%)");
    opts.scales.y.suggestedMax = 60;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Waste Reduction %",
                    data: data.reduction_percentages,
                    borderColor: MM_PALETTE.brand,
                    backgroundColor: MM_PALETTE.brandSoft,
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 3.5,
                    tension: 0.25,
                },
                {
                    label: "Observed Waste %",
                    data: data.waste_rates,
                    borderColor: MM_PALETTE.warning,
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    borderDash: [4, 4],
                    pointRadius: 3,
                    tension: 0.25,
                },
            ],
        },
        options: opts,
    });
}

function renderActualVsPredictedChart(data) {
    const ctx = document.getElementById("actualVsPredictedChart");
    if (!ctx || !data) return;

    const opts = baseChartOptions("Meals");
    opts.scales.y.beginAtZero = false;
    opts.plugins.tooltip = {
        callbacks: {
            afterLabel: function (context) {
                return `Unconsumed: ${data.wasted_meals[context.dataIndex]} meals`;
            },
        },
    };

    new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: "Prepared",
                    data: data.prepared_meals,
                    borderColor: MM_PALETTE.accent,
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    pointRadius: 2.5,
                },
                {
                    label: "Consumed",
                    data: data.consumed_meals,
                    borderColor: MM_PALETTE.brand,
                    backgroundColor: MM_PALETTE.brandSoft,
                    borderWidth: 2,
                    fill: true,
                    pointRadius: 2.5,
                },
                {
                    label: "Wasted",
                    data: data.wasted_meals,
                    borderColor: MM_PALETTE.warning,
                    backgroundColor: "transparent",
                    borderWidth: 1.5,
                    borderDash: [4, 4],
                    pointRadius: 2,
                },
            ],
        },
        options: opts,
    });
}
