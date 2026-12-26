export function localTime(value, includeDate = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(
    "it-IT",
    includeDate
      ? {
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit"
        }
      : { hour: "2-digit", minute: "2-digit", second: "2-digit" }
  ).format(date);
}

export function percent(value) {
  return value === null || value === undefined
    ? "—"
    : `${Number(value).toFixed(2)}%`;
}

export function duration(seconds) {
  if (seconds === null || seconds === undefined) return "—";
  let remaining = Math.max(0, Math.floor(Number(seconds)));
  const days = Math.floor(remaining / 86400);
  remaining %= 86400;
  const hours = Math.floor(remaining / 3600);
  remaining %= 3600;
  const minutes = Math.floor(remaining / 60);
  const secs = remaining % 60;
  if (days) return `${days}g ${hours}h`;
  if (hours) return `${hours}h ${minutes}m`;
  if (minutes) return `${minutes}m ${secs}s`;
  return `${secs}s`;
}

export function statusClass(status) {
  return status === "UP" ? "up" : status === "DOWN" ? "down" : "neutral";
}

export function renderMonitoringState(enabled, running) {
  return {
    enabled,
    running,
    label: running
      ? "Monitoraggio attivo"
      : enabled
        ? "Monitoraggio non attivo"
        : "Ping sospesi",
    help: enabled
      ? "I ping sono attivi per tutti i dispositivi."
      : "Ping sospesi; gli stati mostrati corrispondono all’ultima misurazione."
  };
}
