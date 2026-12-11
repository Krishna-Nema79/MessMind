/**
 * MESSMIND — Analytics Chart Visualizations
 */

const AN_PALETTE = {
    brand: "#1F5E3B",
    brandFill: "rgba(31, 94, 59, 0.85)",
    accent: "#315B7C",
    accentFill: "rgba(49, 91, 124, 0.82)",
    warning: "#925410",
    warningFill: "rgba(146, 84, 16, 0.78)",
    danger: "#B42318",
    dangerSoft: "rgba(180, 35, 24, 0.08)",
    grid: "#ECECE7",
};

document.addEventListener("DOMContentLoaded", function () {
    const queryParams = window.location.search || "";
    fetch("/api/analytics-charts" + queryParams)
        .then((response) => response.json())
        .then((data) => {
            if (!data) return;

            renderMenuWasteChart(data.menu_analysis);
            renderMealDistributionChart(data.meal_distribution);
            renderFullWasteTrendChart(data.trend);
        })
        .catch((error) => console.error("Error loading analytics charts:", error));
});

function renderMenuWasteChart(menuData) {
    const ctx = document.getElementById("menuWasteChart");
    if (!ctx || !menuData) return;

    new Chart(ctx, {
        type: "bar",
        data: {
            labels: menuData.menus,
            datasets: [
                {
                    label: "Avg Wasted Meals / Session",
                    data: menuData.avg_wastes,
                    backgroundColor: AN_PALETTE.warningFill,
                    borderRadius: 3,
                    barThickness: 18,
                },
            ],
        },
        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function (context) {
                            return `Avg Waste: ${context.parsed.x} meals`;
                        },
                    },
                },
            },
            scales: {
                x: {
                    beginAtZero: true,
                    grid: { color: AN_PALETTE.grid },
                    border: { display: false },
                    title: { display: true, text: "Average Meals Wasted", font: { size: 11.5 } },
                },
                y: {
                    grid: { display: false },
                    border: { display: false },
                    ticks: { font: { size: 11 } },
                },
            },
        },
    });
}

function renderMealDistributionChart(mealData) {
    const ctx = document.getElementById("mealDistributionChart");
    if (!ctx || !mealData) return;

    new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: mealData.labels,
            datasets: [
                {
                    data: mealData.values,
                    backgroundColor: [
                        AN_PALETTE.accentFill,
                        AN_PALETTE.brandFill,
                        AN_PALETTE.warningFill,
                    ],
                    borderColor: "#FFFFFF",
                    borderWidth: 2,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 200 },
            cutout: "62%",
            plugins: {
                legend: {
                    position: "right",
                    labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "rectRounded", font: { size: 12 } },
                },
            },
        },
    });
}

function renderFullWasteTrendChart(trendData) {
    const ctx = document.getElementById("fullWasteTrendChart");
    if (!ctx || !trendData) return;

    new Chart(ctx, {
        type: "line",
        data: {
            labels: trendData.dates,
            datasets: [
                {
                    label: "Wasted Meals",
                    data: trendData.wasted_meals,
                    borderColor: AN_PALETTE.danger,
                    backgroundColor: AN_PALETTE.dangerSoft,
                    borderWidth: 2,
                    fill: true,
                    tension: 0.25,
                    pointRadius: 3,
                },
            ],
        },
        options: {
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
                    grid: { color: AN_PALETTE.grid },
                    border: { display: false },
                    title: { display: true, text: "Unconsumed Meals", font: { size: 11.5 } },
                },
                x: {
                    grid: { display: false },
                    border: { display: false },
                },
            },
        },
    });
}
