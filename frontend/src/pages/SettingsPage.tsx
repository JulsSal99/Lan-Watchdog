import { useEffect, useState } from "react";
import AppHeader from "../components/AppHeader.tsx";
import { appRoot, apiRoot, fetchJson } from "../lib/api.js";
import { renderMonitoringState } from "../lib/format.js";
import type {
  MonitoringUpdateResponse,
  NotificationPosition,
  SettingsResponse,
  StatusResponse
} from "../models/dashboard";

export default function SettingsPage() {
  const [notificationPosition, setNotificationPosition] =
    useState<NotificationPosition>("right");
  const [monitorEnabled, setMonitorEnabled] = useState(true);
  const [monitorRunning, setMonitorRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [monitorBusy, setMonitorBusy] = useState(false);
  const [positionBusy, setPositionBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchJson(`${apiRoot}/settings`),
      fetchJson(`${apiRoot}/status`)
    ])
      .then(([settingsResult, statusResult]) => {
        if (!active) return;
        const settings = settingsResult as SettingsResponse;
        const status = statusResult as StatusResponse;
        setNotificationPosition(settings.notification_position);
        setMonitorEnabled(settings.monitoring_enabled);
        setMonitorRunning(status.monitoring);
      })
      .catch((loadError) => {
        if (active) {
          setError(
            loadError instanceof Error && loadError.message
              ? loadError.message
              : "Impossibile caricare le impostazioni."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!error && !saved) return undefined;
    const timeout = window.setTimeout(() => {
      setError("");
      setSaved(false);
    }, 7000);
    return () => window.clearTimeout(timeout);
  }, [error, saved]);

  async function changeMonitoring(enabled: boolean): Promise<void> {
    setMonitorEnabled(enabled);
    setMonitorBusy(true);
    try {
      const result = (await fetchJson(`${apiRoot}/settings/monitoring`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled })
      })) as MonitoringUpdateResponse;
      setMonitorEnabled(result.enabled);
      setMonitorRunning(result.monitoring);
      setError("");
    } catch (requestError) {
      setMonitorEnabled(!enabled);
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile modificare lo stato dei ping."
      );
    } finally {
      setMonitorBusy(false);
    }
  }

  async function changePosition(
    position: NotificationPosition
  ): Promise<void> {
    const previousPosition = notificationPosition;
    setNotificationPosition(position);
    setPositionBusy(true);
    setSaved(false);
    try {
      const result = (await fetchJson(`${apiRoot}/settings`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notification_position: position })
      })) as Pick<SettingsResponse, "notification_position">;
      setNotificationPosition(result.notification_position);
      setError("");
      setSaved(true);
    } catch (requestError) {
      setNotificationPosition(previousPosition);
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile salvare la posizione degli avvisi."
      );
    } finally {
      setPositionBusy(false);
    }
  }

  const monitoring = renderMonitoringState(monitorEnabled, monitorRunning);

  return (
    <div className="app-shell">
      <AppHeader settings />
      <main className="settings-page">
        <section className="page-heading settings-page-heading">
          <div>
            <p className="eyebrow">PREFERENZE APPLICAZIONE</p>
            <h1>Impostazioni</h1>
            <p className="subheading">Controllo monitoraggio e notifiche</p>
          </div>
        </section>

        <section aria-labelledby="monitoringSettingsTitle">
          <div className="section-heading"><div><p className="eyebrow">MONITORAGGIO</p><h2 id="monitoringSettingsTitle">Controllo ping</h2></div></div>
          <div className="panel settings-panel">
            <div><strong>Ping di monitoraggio</strong><p>{loading ? "Caricamento impostazione…" : monitoring.help}</p></div>
            <label className="switch">
              <span className="sr-only">Attiva o sospendi i ping di monitoraggio</span>
              <input
                type="checkbox"
                checked={monitorEnabled}
                disabled={loading || monitorBusy}
                onChange={(event) => changeMonitoring(event.target.checked)}
              />
              <span className="switch-track" aria-hidden="true" />
            </label>
          </div>
        </section>

        <section aria-labelledby="notificationSettingsTitle">
          <div className="section-heading"><div><p className="eyebrow">AVVISI</p><h2 id="notificationSettingsTitle">Dispositivi offline</h2></div></div>
          <div className="panel settings-panel notification-setting-panel">
            <div>
              <strong>Posizione della notifica</strong>
              <p>Gli avvisi compaiono quando un dispositivo risulta offline.</p>
            </div>
            <div className="settings-choice-group" role="radiogroup" aria-label="Posizione delle notifiche">
              {([
                ["left", "Sinistra"],
                ["right", "Destra"]
              ] as const).map(([position, label]) => (
                <label className={`settings-choice ${notificationPosition === position ? "selected" : ""}`} key={position}>
                  <input
                    type="radio"
                    name="notification-position"
                    value={position}
                    checked={notificationPosition === position}
                    disabled={loading || positionBusy}
                    onChange={() => changePosition(position)}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </div>
          <p className="settings-save-state" aria-live="polite">
            {loading ? "Caricamento…" : positionBusy ? "Salvataggio…" : saved ? "Posizione salvata nel database." : ""}
          </p>
        </section>
        {error && <div className="error-notice" role="alert">{error}</div>}
      </main>
      <footer><span>LAN WATCHDOG</span><span>Le impostazioni sono condivise con tutte le sessioni della dashboard</span></footer>
    </div>
  );
}
