import { appRoot, networkRoot, settingsRoot } from "../lib/api.js";
import { localTime } from "../lib/format.js";
import type { StatusResponse } from "../models/dashboard";
import type { AuthState } from "./AuthGate.tsx";

interface AppHeaderProps {
  settings?: boolean;
  network?: boolean;
  status?: StatusResponse | null;
  auth: AuthState;
  onLogout: () => void;
}

export default function AppHeader({
  settings = false,
  network = false,
  status = null,
  auth,
  onLogout
}: AppHeaderProps) {
  return (
    <header className="topbar">
      <a className="brand" href={appRoot} aria-label="LAN Watchdog, pagina iniziale">
        <span className="brand-mark" aria-hidden="true"><span /><span /><span /></span>
        <span><strong>LAN WATCHDOG</strong><small>NETWORK OBSERVABILITY</small></span>
      </a>
      {settings || network ? (
        <nav className="header-meta">
          <a className="button button-secondary settings-back" href={appRoot}>Dashboard</a>
          {!network && <a className="button button-secondary settings-back" href={networkRoot}>Network</a>}
          {network && <a className="button button-secondary settings-back" href={settingsRoot}>Impostazioni</a>}
          <span className="signed-in-user">{auth.user}</span>
          <button className="button button-secondary" onClick={onLogout} type="button">Esci</button>
        </nav>
      ) : (
        <nav className="header-meta">
          <div className="service-indicator">
            <span className={`status-dot ${status?.monitoring ? "up" : status?.monitoring_enabled === false ? "neutral" : "down"}`} />
            <span>{status?.monitoring ? "Monitoraggio attivo" : status?.monitoring_enabled === false ? "Ping sospesi" : "Monitoraggio non attivo"}</span>
          </div>
          <time>{localTime(status?.server_time)}</time>
          <a className="button button-secondary settings-link" href={networkRoot}>Network</a>
          <a className="button button-secondary settings-link" href={settingsRoot}>Impostazioni</a>
          <span className="signed-in-user">{auth.user}</span>
          <button className="button button-secondary" onClick={onLogout} type="button">Esci</button>
        </nav>
      )}
    </header>
  );
}
