// Shared navigation, automatic location detection, and formatting helpers.

const API_BASE = (typeof window !== "undefined" && (window.location.protocol === "file:" || (window.location.port !== "8000" && window.location.port !== "")))
    ? "http://localhost:8000"
    : "";

const DEFAULT_LOCATION = {
    latitude: 17.3850,
    longitude: 78.4867,
    city: "Hyderabad",
    state: "Telangana",
    country: "India",
    detection_method: "default fallback",
    source_label: "ASSUMPTION"
};

function getCurrentLocation() {
    const saved = localStorage.getItem("solar_location");
    if (saved) {
        try {
            return JSON.parse(saved);
        } catch (e) {
            console.error("Failed to parse saved location", e);
        }
    }
    return DEFAULT_LOCATION;
}

function saveLocation(loc, isUserSearch = false) {
    localStorage.setItem("solar_location", JSON.stringify(loc));
    updateLocationDisplay();
    window.dispatchEvent(new CustomEvent("locationUpdated", {
        detail: { ...loc, _isUserSearch: isUserSearch }
    }));
}

async function fetchJson(path, options) {
    const res = await fetch(`${API_BASE}${path}`, options);
    let data = null;
    try {
        data = await res.json();
    } catch (e) {
        data = null;
    }
    if (!res.ok) {
        throw new Error((data && data.message) ? data.message : `Request failed (HTTP ${res.status})`);
    }
    if (!data) {
        throw new Error("Invalid server response");
    }
    return data;
}

function getStatusBanner() {
    let banner = document.getElementById("page-status-banner");
    if (banner) return banner;
    const main = document.querySelector("main.main-container");
    if (!main) return null;
    banner = document.createElement("div");
    banner.id = "page-status-banner";
    banner.className = "status-banner hidden";
    banner.setAttribute("role", "status");
    main.insertBefore(banner, main.firstChild);
    return banner;
}

function showPageLoading(message = "Loading solar dashboard data...") {
    const banner = getStatusBanner();
    if (!banner) return;
    banner.className = "status-banner";
    banner.innerHTML = `<span class="loading-spinner" aria-hidden="true"></span><span>${escapeHtml(message)}</span>`;
}

function hidePageStatus() {
    const banner = document.getElementById("page-status-banner");
    if (banner) banner.className = "status-banner hidden";
}

function showPageError(message, onRetry) {
    const banner = getStatusBanner();
    if (!banner) return;
    banner.className = "status-banner error";
    banner.innerHTML = `<span>${escapeHtml(message)}</span>`;
    if (typeof onRetry === "function") {
        const btn = document.createElement("button");
        btn.className = "btn-sm";
        btn.textContent = "Retry";
        btn.style.marginLeft = "auto";
        btn.addEventListener("click", onRetry);
        banner.appendChild(btn);
    }
}

function buildLocationQuery(loc) {
    const city = encodeURIComponent(loc.city || "Hyderabad");
    const state = encodeURIComponent(loc.state || "Telangana");
    return `lat=${loc.latitude}&lon=${loc.longitude}&city=${city}&state=${state}`;
}

function escapeHtml(text) {
    return String(text || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function renderConfidenceBadge(confidence) {
    let badgeClass = "badge-success";
    if (confidence === "Medium") badgeClass = "badge-info";
    else if (confidence === "Low") badgeClass = "badge-warning";
    return `<span class="badge ${badgeClass}">Confidence: ${escapeHtml(confidence)}</span>`;
}

function requestBrowserPosition(timeoutMs = 2500) {
    return new Promise((resolve, reject) => {
        if (!("geolocation" in navigator)) {
            reject(new Error("Browser geolocation unavailable"));
            return;
        }
        navigator.geolocation.getCurrentPosition(resolve, reject, {
            timeout: timeoutMs,
            maximumAge: 300000
        });
    });
}

async function resolveAndSaveGps(pos, isUserSearch = false) {
    const lat = pos.coords.latitude;
    const lon = pos.coords.longitude;
    const data = await fetchJson(`/api/location?lat=${lat}&lon=${lon}`);
    if (data.status !== "success") throw new Error("Location lookup failed");

    const loc = {
        latitude: lat,
        longitude: lon,
        city: data.city || "Detected City",
        state: data.state || "Telangana",
        country: data.country || "India",
        detection_method: "Browser GPS",
        source_label: data.source_label || "LIVE API"
    };
    saveLocation(loc, isUserSearch);
    return loc;
}

async function detectLocationAutomatically() {
    if (localStorage.getItem("solar_location")) {
        return getCurrentLocation();
    }

    try {
        const pos = await requestBrowserPosition();
        return await resolveAndSaveGps(pos);
    } catch (err) {
        // Fall back to IP geolocation if GPS is unavailable or denied.
    }

    try {
        const data = await fetchJson("/api/location");
        if (data.status === "success") {
            const loc = {
                latitude: data.latitude,
                longitude: data.longitude,
                city: data.city,
                state: data.state,
                country: data.country || "India",
                detection_method: data.detection_method,
                source_label: data.source_label
            };
            saveLocation(loc);
            return loc;
        }
    } catch (e) {
        console.warn("IP geolocation fallback failed", e);
    }

    saveLocation(DEFAULT_LOCATION);
    return DEFAULT_LOCATION;
}

function updateLocationDisplay() {
    const loc = getCurrentLocation();
    const cityEl = document.getElementById("header-city");
    const stateEl = document.getElementById("header-state");
    const barEl = document.getElementById("location-bar");

    if (cityEl) cityEl.textContent = loc.city;
    if (stateEl) stateEl.textContent = loc.state;
    if (barEl && loc.detection_method) {
        barEl.setAttribute("title", `Source: ${loc.detection_method}`);
    }
}

function renderNavigation(activePage) {
    const navContainer = document.getElementById("navbar-container");
    if (!navContainer) return;

    navContainer.innerHTML = `
    <nav class="navbar">
        <a href="index.html" class="nav-brand">
            <svg class="brand-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="5"></circle>
                <line x1="12" y1="1" x2="12" y2="3"></line>
                <line x1="12" y1="21" x2="12" y2="23"></line>
                <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
                <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
                <line x1="1" y1="12" x2="3" y2="12"></line>
                <line x1="21" y1="12" x2="23" y2="12"></line>
                <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
                <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
            </svg>
            <span>SolarIndustrial</span>
        </a>
        <ul class="nav-links">
            <li><a href="index.html" class="${activePage === 'index' ? 'active' : ''}">Dashboard</a></li>
            <li><a href="feasibility.html" class="${activePage === 'feasibility' ? 'active' : ''}">Feasibility</a></li>
            <li><a href="comparison.html" class="${activePage === 'comparison' ? 'active' : ''}">Comparison</a></li>
            <li><a href="states.html" class="${activePage === 'states' ? 'active' : ''}">Tariffs</a></li>
            <li><a href="model.html" class="${activePage === 'model' ? 'active' : ''}">Model</a></li>
        </ul>
    </nav>
    <div class="subbar">
        <div class="location-display" id="location-bar">
            <svg class="location-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path>
                <circle cx="12" cy="10" r="3"></circle>
            </svg>
            <span class="location-text">
                <strong id="header-city">Detecting...</strong>, <span id="header-state">...</span>
            </span>
        </div>
        <button class="btn-location" onclick="openLocationModal()">Change Location</button>
    </div>
    `;
    updateLocationDisplay();
}

function renderLimitationsPanel(containerId = "limitations-container") {
    const container = document.getElementById(containerId);
    if (!container) return;

    container.innerHTML = `
    <details class="limitations-panel" style="cursor: pointer;">
        <summary style="font-weight: 600; color: var(--text-primary); font-size: 0.88rem; outline: none;">
            Data Sources &amp; Methodology Notes (Click to view)
        </summary>
        <ul style="margin-top: 0.65rem;">
            <li><strong>Weather &amp; Sunlight:</strong> Live forecasts use Open-Meteo and monthly solar averages use NASA POWER.</li>
            <li><strong>ML Prediction:</strong> Random Forest predicts AC generation using weather, panel temperature, and time of day.</li>
            <li><strong>Tariffs &amp; Loads:</strong> Uses SERC state electricity schedules and standard industry load curves unless custom capacity is entered.</li>
            <li><strong>Deviation Analysis:</strong> Dashboard replay compares unseen test records rather than live factory meters.</li>
        </ul>
    </details>
    `;
}

function setupLocationModal() {
    let modal = document.getElementById("location-modal");
    if (modal) return;

    modal = document.createElement("div");
    modal.id = "location-modal";
    modal.className = "modal-overlay";
    modal.innerHTML = `
    <div class="modal-content">
        <div class="modal-header">
            <h3 style="font-size: 1.1rem; font-weight: 600;">Select Industrial Location</h3>
            <button class="modal-close" onclick="closeLocationModal()">&times;</button>
        </div>
        <div class="form-group">
            <label>Search Indian City or Industrial District</label>
            <div style="display: flex; gap: 0.5rem;">
                <input type="text" id="city-search-input" class="form-control" placeholder="e.g. Hyderabad, Pune, Surat, Chennai">
                <button class="btn-primary" onclick="searchLocation()">Search</button>
            </div>
        </div>
        <div id="search-results-list" style="max-height: 200px; overflow-y: auto; margin-bottom: 1rem;"></div>
        <div style="border-top: 1px solid var(--border-color); padding-top: 0.75rem; display: flex; justify-content: space-between;">
            <button class="btn-sm" onclick="useBrowserGPS()">Use Device GPS</button>
            <button class="btn-sm" onclick="closeLocationModal()">Close</button>
        </div>
    </div>
    `;
    document.body.appendChild(modal);
}

function openLocationModal() {
    setupLocationModal();
    document.getElementById("location-modal").style.display = "flex";
}

function closeLocationModal() {
    const modal = document.getElementById("location-modal");
    if (modal) modal.style.display = "none";
}

async function searchLocation() {
    const input = document.getElementById("city-search-input");
    const query = input ? input.value.trim() : "";
    if (!query) return;

    const list = document.getElementById("search-results-list");
    list.innerHTML = `<div style="padding: 0.5rem; font-size: 0.85rem; color: var(--text-muted);">Searching...</div>`;

    try {
        const data = await fetchJson(`/api/location?search=${encodeURIComponent(query)}`);
        const results = data.results || [];
        if (results.length === 0) {
            list.innerHTML = `<div style="padding: 0.5rem; font-size: 0.85rem; color: var(--text-muted);">No matching locations found.</div>`;
            return;
        }

        list.innerHTML = results.map((item, idx) => `
            <div class="search-result-item" data-idx="${idx}"
                 style="padding: 0.5rem; border-bottom: 1px solid #f1f5f9; cursor: pointer; font-size: 0.85rem;"
                 onmouseover="this.style.backgroundColor='#f8fafc'" onmouseout="this.style.backgroundColor='transparent'">
                <strong>${escapeHtml(item.name)}</strong>, <span style="color: var(--text-secondary);">${escapeHtml(item.state)} (${escapeHtml(item.country)})</span>
            </div>`
        ).join("");

        list.querySelectorAll(".search-result-item").forEach((rowEl) => {
            rowEl.addEventListener("click", () => {
                const chosen = results[Number(rowEl.dataset.idx)];
                selectSearchedLocation(chosen.latitude, chosen.longitude, chosen.name, chosen.state);
            });
        });
    } catch (err) {
        list.innerHTML = `<div style="padding: 0.5rem; font-size: 0.85rem; color: var(--danger);">Search error. Please try again.</div>`;
    }
}

function selectSearchedLocation(lat, lon, city, state) {
    saveLocation({
        latitude: lat,
        longitude: lon,
        city: city,
        state: state,
        country: "India",
        detection_method: "User Search",
        source_label: "LIVE API"
    }, true);
    closeLocationModal();
}

async function useBrowserGPS() {
    try {
        const pos = await requestBrowserPosition(5000);
        await resolveAndSaveGps(pos, true);
        closeLocationModal();
    } catch (err) {
        alert(err.code === 1 ? "Location permission denied." : "Could not resolve GPS location.");
    }
}

function formatINR(val) {
    if (val === null || val === undefined || isNaN(val)) return "N/A";
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);
}

function formatNumber(val, decimals = 1) {
    if (val === null || val === undefined || isNaN(val)) return "N/A";
    return Number(val).toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function renderSourceTag(type) {
    const safeType = (type || "ASSUMPTION").toUpperCase();
    let cssClass = "assumption";
    if (safeType.includes("LIVE")) cssClass = "live-api";
    else if (safeType.includes("HISTORICAL")) cssClass = "historical-api";
    else if (safeType.includes("MODEL")) cssClass = "model-prediction";
    else if (safeType.includes("BENCHMARK")) cssClass = "benchmark-estimate";

    return `<span class="source-tag ${cssClass}">${type || "ASSUMPTION"}</span>`;
}
