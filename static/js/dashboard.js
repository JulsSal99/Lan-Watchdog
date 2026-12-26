(() => {
  "use strict";

  const palette = ["#4c9aff", "#35c6dc", "#a78bfa", "#f6a94d"];
  const state = { devices: [], history: null, page: 1, pages: 1, errorTimer: null };
  const metaContent = (name) => document.querySelector(`meta[name="${name}"]`)?.content;
  const apiRoot = metaContent("api-root") || "/api";
  const iconRoot = metaContent("icon-root") || `${apiRoot.replace(/\/api$/, "")}/static/icons/`;
  const byId = (id) => document.getElementById(id);

  async function fetchJson(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { Accept: "application/json", ...(options.headers || {}) }
    });
    if (!response.ok) {
      let message = `Richiesta non riuscita (${response.status})`;
      try {
        const body = await response.json();
        if (body.error) message = body.error;
      } catch (_) {
        // Use the HTTP status when the server did not return JSON.
      }
      throw new Error(message);
    }
    return response.json();
  }

  function showError(error) {
    const notice = byId("errorNotice");
    notice.textContent = error.message || "Errore di comunicazione con il server.";
    notice.hidden = false;
    window.clearTimeout(state.errorTimer);
    state.errorTimer = window.setTimeout(() => { notice.hidden = true; }, 7000);
  }
  function clearError() { byId("errorNotice").hidden = true; }

  function localTime(value, includeDate) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";
    return new Intl.DateTimeFormat("it-IT", includeDate
      ? { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }
      : { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(date);
  }
  function percent(value) { return value === null || value === undefined ? "—" : `${Number(value).toFixed(2)}%`; }
  function duration(seconds) {
    if (seconds === null || seconds === undefined) return "—";
    let remaining = Math.max(0, Math.floor(Number(seconds)));
    const days = Math.floor(remaining / 86400); remaining %= 86400;
    const hours = Math.floor(remaining / 3600); remaining %= 3600;
    const minutes = Math.floor(remaining / 60); const secs = remaining % 60;
    if (days) return `${days}g ${hours}h`;
    if (hours) return `${hours}h ${minutes}m`;
    if (minutes) return `${minutes}m ${secs}s`;
    return `${secs}s`;
  }
  function statusClass(status) { return status === "UP" ? "up" : status === "DOWN" ? "down" : "neutral"; }
  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[character]);
  }

  function renderDevices(devices) {
    state.devices = devices;
    byId("deviceGrid").innerHTML = devices.map((device, index) => {
      const css = statusClass(device.current_status);
      const color = palette[index % palette.length];
      const label = device.current_status === "UNKNOWN" ? "IN ATTESA" : device.current_status;
      const latency = device.current_status === "UP" && device.latency_ms !== null
        ? `${Number(device.latency_ms).toFixed(1)}<small> ms</small>` : "—";
      const loss = device.last_check ? `${Number(device.packet_loss || 0).toFixed(1)}%` : "—";
      const category = ["router", "access-point", "pc", "server", "laptop", "pc-fisso", "cellulare", "generico"].includes(device.category)
        ? device.category : "generico";
      return `<article class="device-card ${css}" style="--device-color:${color}">
        <div class="device-card-top"><div class="device-heading"><img class="device-icon" src="${iconRoot}${category}.svg" alt="" loading="lazy"><div><h3 class="device-name">${escapeHtml(device.name)}</h3><span class="device-ip">${escapeHtml(device.ip)}</span></div></div>
          <span class="device-state ${css}"><span class="status-dot ${css}"></span>${label}</span></div>
        <div class="device-latency">${latency}</div>
        <dl class="device-details"><div><dt>Packet loss</dt><dd>${loss}</dd></div>
          <div><dt>Errori consecutivi</dt><dd>${Number(device.consecutive_failures || 0)}</dd></div>
          <div><dt>Ultimo controllo</dt><dd title="${escapeHtml(device.last_check || "")}">${localTime(device.last_check, false)}</dd></div>
          <div><dt>Ultima risposta valida</dt><dd title="${escapeHtml(device.last_success || "")}">${localTime(device.last_success, false)}</dd></div></dl></article>`;
    }).join("");
    updateDeviceFilter(devices);
  }

  function updateDeviceFilter(devices) {
    const select = byId("eventDevice");
    const current = select.value;
    if (select.options.length === devices.length + 1) return;
    select.innerHTML = '<option value="">Tutti i dispositivi</option>' + devices.map((device) =>
      `<option value="${escapeHtml(device.id)}">${escapeHtml(device.name)}</option>`).join("");
    select.value = current;
  }

  function renderMonitoringState(enabled, running) {
    byId("serviceDot").className = `status-dot ${running ? "up" : enabled ? "down" : "neutral"}`;
    byId("serviceLabel").textContent = running
      ? "Monitoraggio attivo" : enabled ? "Monitoraggio non attivo" : "Ping sospesi";
    byId("monitoringToggle").checked = enabled;
    byId("monitoringSettingHelp").textContent = enabled
      ? "I ping sono attivi per tutti i dispositivi."
      : "Ping sospesi; gli stati mostrati corrispondono all’ultima misurazione.";
  }

  function renderStatus(data) {
    const labels = { UP: "Tutti i dispositivi UP", DOWN: "Problemi rilevati", WARNING: "Stato parziale", UNKNOWN: "In attesa delle misurazioni" };
    const css = statusClass(data.overall_status);
    const badgeClass = data.overall_status === "WARNING" ? "warning" : css;
    byId("overallStatus").className = `overall-badge ${badgeClass}`;
    byId("overallStatus").innerHTML = `<span class="status-dot ${badgeClass}"></span><span>${labels[data.overall_status] || labels.UNKNOWN}</span>`;
    const monitoringEnabled = data.monitoring_enabled !== false;
    renderMonitoringState(monitoringEnabled, data.monitoring);
    byId("diagnosis").querySelector("p").textContent = data.diagnosis;
    byId("currentTime").textContent = localTime(data.server_time, false);
    renderDevices(data.devices);
  }

  function drawLineChart(canvas, datasets, fixedRange) {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * ratio); canvas.height = Math.round(rect.height * ratio);
    const ctx = canvas.getContext("2d"); ctx.scale(ratio, ratio);
    const width = rect.width; const height = rect.height;
    const margin = { left: 37, right: 10, top: 12, bottom: 27 };
    const plotWidth = width - margin.left - margin.right; const plotHeight = height - margin.top - margin.bottom;
    const values = datasets.flatMap((series) => series.values.filter((value) => value !== null && Number.isFinite(value)));
    if (!values.length) {
      ctx.fillStyle = "#718096"; ctx.font = "11px system-ui"; ctx.textAlign = "center";
      ctx.fillText("Nessuna misurazione disponibile", width / 2, height / 2); return;
    }
    let min = fixedRange ? 0 : Math.min(0, ...values); let max = fixedRange ? 1 : Math.max(...values);
    if (max === min) max = min + 1;
    ctx.lineWidth = 1; ctx.font = "9px system-ui"; ctx.textAlign = "right";
    for (let i = 0; i <= 4; i += 1) {
      const y = margin.top + (i / 4) * plotHeight; const label = max - (i / 4) * (max - min);
      ctx.strokeStyle = "#263449"; ctx.beginPath(); ctx.moveTo(margin.left, y); ctx.lineTo(width - margin.right, y); ctx.stroke();
      ctx.fillStyle = "#74849a"; ctx.fillText(fixedRange ? (label >= .5 ? "UP" : "DOWN") : label.toFixed(0), margin.left - 7, y + 3);
    }
    const pointCount = Math.max(1, ...datasets.map((series) => series.values.length));
    for (let i = 0; i < 5; i += 1) {
      const index = Math.min(pointCount - 1, Math.round((i / 4) * (pointCount - 1)));
      const x = margin.left + (i / 4) * plotWidth;
      const timestamp = datasets.find((series) => series.timestamps[index])?.timestamps[index];
      ctx.fillStyle = "#74849a"; ctx.textAlign = i === 0 ? "left" : i === 4 ? "right" : "center";
      ctx.fillText(timestamp ? new Intl.DateTimeFormat("it-IT", { hour: "2-digit", minute: "2-digit" }).format(new Date(timestamp)) : "", x, height - 7);
    }
    datasets.forEach((series, seriesIndex) => {
      ctx.strokeStyle = series.color || palette[seriesIndex % palette.length]; ctx.lineWidth = fixedRange ? 1.8 : 2;
      ctx.beginPath(); let drawing = false;
      series.values.forEach((value, index) => {
        if (value === null || !Number.isFinite(value)) { drawing = false; return; }
        const x = margin.left + (index / Math.max(1, pointCount - 1)) * plotWidth;
        const y = margin.top + ((max - value) / (max - min)) * plotHeight;
        if (!drawing) { ctx.moveTo(x, y); drawing = true; } else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
  }

  function drawComparison(series) {
    const canvas = byId("comparisonChart"); const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * ratio); canvas.height = Math.round(rect.height * ratio);
    const ctx = canvas.getContext("2d"); ctx.scale(ratio, ratio);
    const width = rect.width; const height = rect.height; const margin = { left: 38, right: 12, top: 12, bottom: 25 };
    const values = series.map((item) => {
      const valid = item.values.filter((value) => value !== null && Number.isFinite(value));
      return valid.length ? valid.reduce((sum, value) => sum + value, 0) / valid.length : null;
    });
    const max = Math.max(1, ...values.filter((value) => value !== null)) * 1.15;
    ctx.font = "9px system-ui";
    for (let i = 0; i <= 3; i += 1) {
      const y = margin.top + (i / 3) * (height - margin.top - margin.bottom);
      ctx.strokeStyle = "#263449"; ctx.beginPath(); ctx.moveTo(margin.left, y); ctx.lineTo(width - margin.right, y); ctx.stroke();
      ctx.fillStyle = "#74849a"; ctx.textAlign = "right"; ctx.fillText((max * (1 - i / 3)).toFixed(0), margin.left - 7, y + 3);
    }
    const step = (width - margin.left - margin.right) / Math.max(1, series.length);
    series.forEach((item, index) => {
      const value = values[index]; const x = margin.left + step * (index + .5);
      const barHeight = value === null ? 0 : (value / max) * (height - margin.top - margin.bottom);
      ctx.fillStyle = item.color;
      if (barHeight) ctx.fillRect(x - Math.min(18, step * .24), height - margin.bottom - barHeight, Math.min(36, step * .48), barHeight);
      ctx.fillStyle = "#98a8bc"; ctx.textAlign = "center";
      ctx.fillText(item.device.name.length > 12 ? `${item.device.name.slice(0, 11)}…` : item.device.name, x, height - 7);
      if (value !== null) { ctx.fillStyle = "#d7e2ef"; ctx.fillText(value.toFixed(1), x, height - margin.bottom - barHeight - 5); }
    });
    if (!values.some((value) => value !== null)) {
      ctx.fillStyle = "#718096"; ctx.textAlign = "center"; ctx.fillText("Nessuna misurazione disponibile", width / 2, height / 2);
    }
  }

  function renderHistory(data) {
    state.history = data;
    const buckets = [...new Map(data.series.map((point) => [point.bucket, point.timestamp]))].sort((a, b) => a[0] - b[0]);
    const series = state.devices.map((device, index) => {
      const points = new Map(data.series.filter((point) => point.device_id === device.id).map((point) => [point.bucket, point]));
      return {
        device, color: palette[index % palette.length],
        timestamps: buckets.map(([, timestamp]) => timestamp),
        values: buckets.map(([bucket]) => { const point = points.get(bucket); return point && point.latency_ms !== null ? Number(point.latency_ms) : null; }),
        states: buckets.map(([bucket]) => { const point = points.get(bucket); return !point || point.status === "UNKNOWN" ? null : point.status === "UP" ? 1 : 0; })
      };
    });
    drawLineChart(byId("latencyChart"), series, false);
    drawLineChart(byId("stateChart"), series.map((item) => ({ ...item, values: item.states })), true);
    byId("latencyLegend").innerHTML = series.map((item) =>
      `<span class="legend-item"><i class="legend-swatch" style="background:${item.color}"></i>${escapeHtml(item.device.name)}</span>`).join("");
    drawComparison(series);
  }

  function renderSummary(data) {
    byId("dailyUptime").textContent = percent(data.daily_uptime_percent);
    byId("monthlyUptime").textContent = percent(data.monthly_uptime_percent);
    byId("dailyDisconnects").textContent = String(data.daily_disconnections);
    byId("dailyDowntime").textContent = data.daily_observed_seconds > 0 ? duration(data.daily_interruption_seconds) : "—";
    if (data.last_event) {
      byId("lastEvent").textContent = `${data.last_event.device_name} · ${data.last_event.event_type}`;
      byId("lastEventTime").textContent = localTime(data.last_event.started_at, true);
    } else { byId("lastEvent").textContent = "Nessun evento"; byId("lastEventTime").textContent = "—"; }
  }

  function renderEvents(data) {
    state.page = data.page; state.pages = Math.max(1, data.pages);
    byId("eventCount").textContent = `${data.total} eventi`;
    byId("pageLabel").textContent = `${data.page} / ${state.pages}`;
    byId("prevPage").disabled = data.page <= 1; byId("nextPage").disabled = data.page >= state.pages;
    if (!data.events.length) {
      byId("eventsBody").innerHTML = '<tr><td colspan="6" class="empty-state">Nessun evento nel periodo selezionato.</td></tr>'; return;
    }
    byId("eventsBody").innerHTML = data.events.map((event) => {
      const down = event.event_type === "DOWN"; const open = down && !event.ended_at;
      return `<tr><td><span class="event-type ${down ? "down" : "up"}"><span class="status-dot ${down ? "down" : "up"}"></span>${down ? "DOWN" : "UP"}</span></td>
        <td>${escapeHtml(event.device_name)} <span class="device-ip">· ${escapeHtml(event.ip)}</span></td>
        <td>${localTime(event.started_at, true)}</td><td>${event.ended_at ? localTime(event.ended_at, true) : "—"}</td>
        <td>${open ? duration((Date.now() - new Date(event.started_at).getTime()) / 1000) : duration(event.duration_seconds)}</td>
        <td><span class="event-chip ${open ? "open" : ""}">${open ? "APERTO" : down ? "CHIUSO" : "RIPRISTINATO"}</span></td></tr>`;
    }).join("");
  }

  async function loadStatus() { renderStatus(await fetchJson(`${apiRoot}/status`)); }
  async function loadSummary() { renderSummary(await fetchJson(`${apiRoot}/summary`)); }
  async function loadHistory() { renderHistory(await fetchJson(`${apiRoot}/history?range=${encodeURIComponent(byId("historyRange").value)}`)); }
  async function loadEvents() {
    const params = new URLSearchParams({ device: byId("eventDevice").value, period: byId("eventPeriod").value, page: String(state.page), per_page: "20" });
    renderEvents(await fetchJson(`${apiRoot}/events?${params.toString()}`));
  }
  async function setMonitoringEnabled(enabled) {
    const toggle = byId("monitoringToggle");
    toggle.disabled = true;
    try {
      const result = await fetchJson(`${apiRoot}/settings/monitoring`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled })
      });
      toggle.checked = result.enabled;
      renderMonitoringState(result.enabled, result.monitoring);
      clearError();
    } catch (error) {
      toggle.checked = !enabled;
      showError(error);
    } finally {
      toggle.disabled = false;
    }
  }
  async function refreshStatus() { try { await loadStatus(); clearError(); } catch (error) { showError(error); } }
  async function refreshSecondary() {
    try { await Promise.all([loadSummary(), loadHistory()]); clearError(); }
    catch (error) { showError(error); }
  }

  byId("historyRange").addEventListener("change", () => { loadHistory().catch(showError); });
  byId("monitoringToggle").addEventListener("change", (event) => {
    setMonitoringEnabled(event.currentTarget.checked);
  });
  byId("eventDevice").addEventListener("change", () => { state.page = 1; loadEvents().catch(showError); });
  byId("eventPeriod").addEventListener("change", () => { state.page = 1; loadEvents().catch(showError); });
  byId("prevPage").addEventListener("click", () => { if (state.page > 1) { state.page -= 1; loadEvents().catch(showError); } });
  byId("nextPage").addEventListener("click", () => { if (state.page < state.pages) { state.page += 1; loadEvents().catch(showError); } });
  window.addEventListener("resize", () => { if (state.history) renderHistory(state.history); });
  refreshStatus(); refreshSecondary(); loadEvents().catch(showError);
  window.setInterval(refreshStatus, 5000);
  window.setInterval(refreshSecondary, 30000);
  window.setInterval(() => loadEvents().catch(showError), 60000);
})();