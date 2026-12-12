(() => {
    const REFRESH_MS = 5000;
    const badge = document.getElementById("status");
    const watts = document.getElementById("watts");
    const unit = document.querySelector(".meter-now__unit");
    const wattsFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });

    function paint(data) {
        const online = Boolean(data && data.status === "Online");
        if (badge) {
            badge.textContent = online ? "Online" : "Unavailable";
            badge.className = online ? "status-badge status-online" : "status-badge";
        }
        if (watts) {
            const value = data ? data.current : null;
            const valid = typeof value === "number" && Number.isFinite(value);
            watts.textContent = valid ? wattsFormat.format(value) : "no reading";
            if (unit) unit.hidden = !valid;
        }
    }

    function refresh() {
        fetch("/data")
            .then((response) => {
                if (!response.ok) throw new Error("status unavailable");
                return response.json();
            })
            .then(paint)
            .catch(() => paint(null));
    }

    refresh();
    setInterval(refresh, REFRESH_MS);
})();
