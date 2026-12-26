import { appRoot, settingsRoot } from "../lib/api.js";
import { localTime } from "../lib/format.js";
import type { StatusResponse } from "../models/dashboard";

interface AppHeaderProps {
  settings?: boolean;
  status?: StatusResponse | null;
}

export default function AppHeader({
  settings = false,
  status = null
}: AppHeaderProps) {
  return (
    <header className="topbar">
      <a className="brand" href={appRoot} aria-label="LAN Watchdog, pagina iniziale">
        <span className="brand-mark" aria-hidden="true"><span /><span /><span /></span>
        <span><strong>LAN WATCHDOG</strong><small>NETWORK OBSERVABILITY</small></span>
      </a>
      {settings ? (
        <nav className="header-meta">
          <a className="button button-secondary settings-back" href={appRoot}>← Dashboard</a>
        </nav>
      ) : (
        <nav className="header-meta">
          <div className="service-indicator">
            <span className={`status-dot ${status?.monitoring ? "up" : status?.monitoring_enabled === false ? "neutral" : "down"}`} />
            <span>{status?.monitoring ? "Monitoraggio attivo" : status?.monitoring_enabled === false ? "Ping sospesi" : "Monitoraggio non attivo"}</span>
          </div>
          <time>{localTime(status?.server_time)}</time>
          <a className="button button-secondary settings-link" href={settingsRoot}>Impostazioni</a>
        </nav>
      )}
    </header>
  );
}
