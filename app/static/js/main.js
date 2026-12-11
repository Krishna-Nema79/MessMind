/**
 * MESSMIND — Core UI Interactions
 */

document.addEventListener("DOMContentLoaded", function () {
    // 1. Configure shared Chart.js typography and subtle defaults when Chart is present
    if (typeof Chart !== "undefined") {
        Chart.defaults.font.family = '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
        Chart.defaults.font.size = 12;
        Chart.defaults.color = "#525852";
    }

    // 2. Responsive Sidebar Drawer + Backdrop
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("appSidebar") || document.querySelector(".sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove("open");
        if (backdrop) backdrop.classList.remove("active");
    }

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", function () {
            const willOpen = !sidebar.classList.contains("open");
            sidebar.classList.toggle("open", willOpen);
            if (backdrop) backdrop.classList.toggle("active", willOpen);
        });
    }

    if (backdrop) {
        backdrop.addEventListener("click", closeSidebar);
    }

    // Close drawer & active modals on Escape
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
            closeSidebar();
            document.querySelectorAll(".modal-overlay.active").forEach(function (modal) {
                modal.classList.remove("active");
            });
        }
    });

    // 3. Flash Alert Dismissal
    document.querySelectorAll(".flash-close").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const alert = this.closest(".flash-alert");
            if (alert) {
                alert.style.opacity = "0";
                setTimeout(function () {
                    alert.remove();
                }, 180);
            }
        });
    });

    // Auto-dismiss non-error flash messages after 6 seconds
    setTimeout(function () {
        document.querySelectorAll(".flash-alert:not(.flash-danger):not(.flash-error)").forEach(function (alert) {
            alert.style.opacity = "0";
            setTimeout(function () {
                alert.remove();
            }, 250);
        });
    }, 6000);
});
