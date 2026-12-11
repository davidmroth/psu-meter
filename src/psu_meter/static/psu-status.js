(() => {
    const REFRESH_MS = 5000;
    const badge = document.getElementById("status");

    const watts = document.getElementById("watts");

    function paint(data) {
        const online = Boolean(data && data.status === "Online");
        if (badge) {
            badge.textContent = online ? "Online" : "Unavailable";
            badge.className = online ? "status-badge status-online" : "status-badge";
        }
        if (watts) {
            const value = data ? data.current : null;
            watts.textContent = value === null || value === undefined ? "--" : String(value);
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
