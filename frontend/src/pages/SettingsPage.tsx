import { useEffect, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type { AuthState } from "../components/AuthGate.tsx";
import AppHeader from "../components/AppHeader.tsx";
import { apiRoot, fetchJson, iconRoot } from "../lib/api.js";
import { renderMonitoringState } from "../lib/format.js";
import type {
  MonitoringUpdateResponse,
  NotificationPosition,
  SettingsResponse,
  StatusResponse
} from "../models/dashboard";

interface ConfiguredDevice {
  id: string;
  name: string;
  ip: string;
  category: string;
  sort_order: number;
  active: boolean;
  ping_enabled: boolean;
  ping_interval_seconds: number;
  notifications_enabled: boolean;
}

interface UserRecord {
  id: number;
  username: string;
  is_admin: boolean;
}

interface SettingsPageProps {
  auth: AuthState;
  onLogout: () => void;
}

const deviceCategories = [
  ["router", "Router"],
  ["access-point", "Access point"],
  ["pc", "PC"],
  ["server", "Server"],
  ["laptop", "Laptop"],
  ["pc-fisso", "PC fisso"],
  ["cellulare", "Cellulare"],
  ["generico", "Generico"]
];

export default function SettingsPage({ auth, onLogout }: SettingsPageProps) {
  const [notificationPosition, setNotificationPosition] =
    useState<NotificationPosition>("right");
  const [monitorEnabled, setMonitorEnabled] = useState(true);
  const [monitorRunning, setMonitorRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [monitorBusy, setMonitorBusy] = useState(false);
  const [positionBusy, setPositionBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [devices, setDevices] = useState<ConfiguredDevice[]>([]);
  const [editingDevice, setEditingDevice] = useState<string | null>(null);
  const [deviceFormOpen, setDeviceFormOpen] = useState(false);
  const [deviceName, setDeviceName] = useState("");
  const [deviceIp, setDeviceIp] = useState("");
  const [deviceCategory, setDeviceCategory] = useState("pc");
  const [defaultPingInterval, setDefaultPingInterval] = useState(5);
  const [deviceActive, setDeviceActive] = useState(true);
  const [devicePingEnabled, setDevicePingEnabled] = useState(true);
  const [devicePingInterval, setDevicePingInterval] = useState("5");
  const [deviceNotificationsEnabled, setDeviceNotificationsEnabled] = useState(true);
  const [deviceBusy, setDeviceBusy] = useState(false);
  const [deviceOrderBusy, setDeviceOrderBusy] = useState(false);
  const [configBusy, setConfigBusy] = useState(false);
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [userBusy, setUserBusy] = useState(false);
  const [passwordUserId, setPasswordUserId] = useState<number | null>(null);
  const [resetPassword, setResetPassword] = useState("");
  const [resetPasswordBusy, setResetPasswordBusy] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [ownNewPassword, setOwnNewPassword] = useState("");
  const [ownPasswordBusy, setOwnPasswordBusy] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchJson(`${apiRoot}/settings`),
      fetchJson(`${apiRoot}/status`),
      fetchJson(`${apiRoot}/devices`),
      auth.is_admin ? fetchJson(`${apiRoot}/users`) : Promise.resolve({ users: [] })
    ])
      .then(([settingsResult, statusResult, devicesResult, usersResult]) => {
        if (!active) return;
        const settings = settingsResult as SettingsResponse;
        const status = statusResult as StatusResponse;
        setNotificationPosition(settings.notification_position);
        setMonitorEnabled(settings.monitoring_enabled);
        setMonitorRunning(status.monitoring);
        setDefaultPingInterval(settings.default_ping_interval_seconds);
        setDevicePingInterval(String(settings.default_ping_interval_seconds));
        setDevices((devicesResult as { devices: ConfiguredDevice[] }).devices);
        setUsers((usersResult as { users: UserRecord[] }).users);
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
  }, [auth.is_admin]);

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

  function startEditingDevice(device: ConfiguredDevice): void {
    setDeviceFormOpen(true);
    setEditingDevice(device.id);
    setDeviceName(device.name);
    setDeviceIp(device.ip);
    setDeviceCategory(device.category);
    setDeviceActive(device.active);
    setDevicePingEnabled(device.ping_enabled);
    setDevicePingInterval(String(device.ping_interval_seconds));
    setDeviceNotificationsEnabled(device.notifications_enabled);
  }

  function resetDeviceForm(): void {
    setEditingDevice(null);
    setDeviceFormOpen(false);
    setDeviceName("");
    setDeviceIp("");
    setDeviceCategory("pc");
    setDeviceActive(true);
    setDevicePingEnabled(true);
    setDevicePingInterval(String(defaultPingInterval));
    setDeviceNotificationsEnabled(true);
  }

  function startNewDevice(): void {
    resetDeviceForm();
    setDeviceFormOpen(true);
  }

  async function saveDevice(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setDeviceBusy(true);
    try {
      const url = editingDevice
        ? `${apiRoot}/devices/${encodeURIComponent(editingDevice)}`
        : `${apiRoot}/devices`;
      await fetchJson(url, {
        method: editingDevice ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: deviceName,
          ip: deviceIp,
          category: deviceCategory,
          active: deviceActive,
          ping_enabled: devicePingEnabled,
          ping_interval_seconds: Number(devicePingInterval),
          notifications_enabled: deviceNotificationsEnabled
        })
      });
      const result = (await fetchJson(`${apiRoot}/devices`)) as {
        devices: ConfiguredDevice[];
      };
      setDevices(result.devices);
      resetDeviceForm();
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile salvare il dispositivo."
      );
    } finally {
      setDeviceBusy(false);
    }
  }

  async function removeDevice(device: ConfiguredDevice): Promise<void> {
    if (!window.confirm(`Archiviare "${device.name}"? Lo storico resta disponibile.`)) return;
    try {
      await fetchJson(`${apiRoot}/devices/${encodeURIComponent(device.id)}`, {
        method: "DELETE"
      });
      setDevices((current) =>
        current.map((item) =>
          item.id === device.id ? { ...item, active: false } : item
        )
      );
      if (editingDevice === device.id) resetDeviceForm();
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile rimuovere il dispositivo."
      );
    }
  }

  async function moveDevice(deviceId: string, direction: -1 | 1): Promise<void> {
    if (deviceOrderBusy) return;
    const currentIndex = devices.findIndex((device) => device.id === deviceId);
    const nextIndex = currentIndex + direction;
    if (currentIndex < 0 || nextIndex < 0 || nextIndex >= devices.length) return;

    const previousDevices = devices;
    const reordered = [...devices];
    [reordered[currentIndex], reordered[nextIndex]] = [
      reordered[nextIndex],
      reordered[currentIndex]
    ];
    setDevices(reordered);
    setDeviceOrderBusy(true);
    setSaved(false);
    try {
      const result = (await fetchJson(`${apiRoot}/devices/order`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device_ids: reordered.map((device) => device.id) })
      })) as { devices: ConfiguredDevice[] };
      setDevices(result.devices);
      setError("");
      setSaved(true);
    } catch (requestError) {
      setDevices(previousDevices);
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile salvare l'ordine dei dispositivi."
      );
    } finally {
      setDeviceOrderBusy(false);
    }
  }

  async function importConfig(event: ChangeEvent<HTMLInputElement>): Promise<void> {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    if (!window.confirm(
      "Importare questa configurazione? Sostituirà i dispositivi attuali, non gli utenti né lo storico."
    )) {
      input.value = "";
      return;
    }
    setConfigBusy(true);
    try {
      await fetchJson(`${apiRoot}/config/import`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: await file.text()
      });
      const [deviceResult, settingsResult] = await Promise.all([
        fetchJson(`${apiRoot}/devices`) as Promise<{ devices: ConfiguredDevice[] }>,
        fetchJson(`${apiRoot}/settings`) as Promise<SettingsResponse>
      ]);
      setDevices(deviceResult.devices);
      setNotificationPosition(settingsResult.notification_position);
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile importare la configurazione."
      );
    } finally {
      setConfigBusy(false);
      input.value = "";
    }
  }

  async function addUser(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setUserBusy(true);
    try {
      await fetchJson(`${apiRoot}/users`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: newUsername, password: newPassword })
      });
      const result = (await fetchJson(`${apiRoot}/users`)) as {
        users: UserRecord[];
      };
      setUsers(result.users);
      setNewUsername("");
      setNewPassword("");
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile aggiungere l'utente."
      );
    } finally {
      setUserBusy(false);
    }
  }

  async function removeUser(user: UserRecord): Promise<void> {
    if (!window.confirm(`Eliminare l'utente "${user.username}"?`)) return;
    try {
      await fetchJson(`${apiRoot}/users/${user.id}`, { method: "DELETE" });
      setUsers((current) => current.filter((item) => item.id !== user.id));
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile eliminare l'utente."
      );
    }
  }

  async function changeOwnPassword(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setOwnPasswordBusy(true);
    try {
      await fetchJson(`${apiRoot}/auth/password`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: ownNewPassword
        })
      });
      setCurrentPassword("");
      setOwnNewPassword("");
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile modificare la password."
      );
    } finally {
      setOwnPasswordBusy(false);
    }
  }

  async function resetUserPassword(
    event: FormEvent<HTMLFormElement>,
    userId: number
  ): Promise<void> {
    event.preventDefault();
    setResetPasswordBusy(true);
    try {
      await fetchJson(`${apiRoot}/users/${userId}/password`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: resetPassword })
      });
      setPasswordUserId(null);
      setResetPassword("");
      setError("");
      setSaved(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile modificare la password."
      );
    } finally {
      setResetPasswordBusy(false);
    }
  }

  const monitoring = renderMonitoringState(monitorEnabled, monitorRunning);

  return (
    <div className="app-shell">
      <AppHeader auth={auth} onLogout={onLogout} settings />
      <main className="settings-page">
        <section className="page-heading settings-page-heading">
          <div>
            <p className="eyebrow">CONFIGURAZIONE APPLICAZIONE</p>
            <h1>Impostazioni</h1>
            <p className="subheading">Dispositivi monitorati, utenti e preferenze</p>
          </div>
        </section>

        <section aria-labelledby="configBackupTitle">
          <div className="section-heading">
            <div><p className="eyebrow">BACKUP</p><h2 id="configBackupTitle">Configurazione</h2></div>
          </div>
          <div className="panel config-backup-panel">
            <div>
              <strong>Esporta o ripristina i dispositivi</strong>
              <p>Il file include icone, frequenze ping, opzioni e posizione degli avvisi; non include utenti o password e non modifica lo storico.</p>
            </div>
            <div className="device-form-actions">
              <a className="button button-secondary" href={`${apiRoot}/config/export`}>Esporta configurazione</a>
              <label className="button button-secondary import-config-button">
                {configBusy ? "Importazione…" : "Importa configurazione"}
                <input
                  accept="application/json,.json"
                  disabled={configBusy}
                  onChange={(event) => void importConfig(event)}
                  type="file"
                />
              </label>
            </div>
          </div>
        </section>

        <section aria-labelledby="devicesSettingsTitle">
          <details className="settings-device-details panel">
            <summary className="settings-dropdown-title">
              <strong id="devicesSettingsTitle">Dispositivi monitorati</strong>
              <span className="settings-dropdown-count">{devices.length} configurati</span>
            </summary>
            <div className="settings-device-content">
              <div className="settings-device-actions">
                <button className="button button-primary" onClick={startNewDevice} type="button">
                  + NUOVO MONITORAGGIO
                </button>
              </div>
              {deviceFormOpen && (
            <form className="device-config-form" onSubmit={saveDevice}>
              <label>
                Nome dispositivo
                <input
                  maxLength={80}
                  required
                  value={deviceName}
                  onChange={(event) => setDeviceName(event.target.value)}
                />
              </label>
              <label>
                Indirizzo IP
                <input
                  inputMode="url"
                  placeholder="192.168.1.25"
                  required
                  value={deviceIp}
                  onChange={(event) => setDeviceIp(event.target.value)}
                />
              </label>
              <fieldset className="icon-picker">
                <legend>Icona dispositivo</legend>
                <div className="icon-choice-grid" role="radiogroup" aria-label="Icona dispositivo">
                  {deviceCategories.map(([value, label]) => (
                    <button
                      aria-pressed={deviceCategory === value}
                      className={`icon-choice ${deviceCategory === value ? "selected" : ""}`}
                      key={value}
                      onClick={() => setDeviceCategory(value)}
                      type="button"
                    >
                      <img alt="" src={`${iconRoot}${value}.svg`} />
                      <span>{label}</span>
                    </button>
                  ))}
                </div>
              </fieldset>
              <div className="device-options-grid">
                <label className="settings-checkbox">
                  <input checked={deviceActive} onChange={(event) => setDeviceActive(event.target.checked)} type="checkbox" />
                  <span><strong>Attivo</strong><small>Mostra il dispositivo nella dashboard.</small></span>
                </label>
                <label className="settings-checkbox">
                  <input checked={devicePingEnabled} onChange={(event) => setDevicePingEnabled(event.target.checked)} type="checkbox" />
                  <span><strong>Esegui ping</strong><small>Controlla periodicamente la raggiungibilità.</small></span>
                </label>
                <label className="settings-checkbox">
                  <input checked={deviceNotificationsEnabled} onChange={(event) => setDeviceNotificationsEnabled(event.target.checked)} type="checkbox" />
                  <span><strong>Notifiche attive</strong><small>Avvisa quando questo dispositivo va offline.</small></span>
                </label>
                <label>
                  Intervallo ping (secondi)
                  <input
                    disabled={!devicePingEnabled}
                    max={86400}
                    min={1}
                    required
                    step={1}
                    type="number"
                    value={devicePingInterval}
                    onChange={(event) => setDevicePingInterval(event.target.value)}
                  />
                </label>
              </div>
              <div className="device-form-actions">
                <button className="button button-primary" disabled={deviceBusy || loading} type="submit">
                  {deviceBusy ? "Salvataggio…" : editingDevice ? "Salva modifiche" : "Aggiungi dispositivo"}
                </button>
                {editingDevice && (
                  <button className="button button-secondary" onClick={resetDeviceForm} type="button">Annulla</button>
                )}
              </div>
            </form>
              )}
            <div className="device-config-list">
              {devices.map((device, index) => (
                <div className="device-config-row" key={device.id}>
                  <div>
                    <strong>{device.name}</strong>
                    <span>{device.ip} · {device.active ? "Attivo" : "Disattivato"} · {device.ping_enabled ? `ping ogni ${device.ping_interval_seconds}s` : "ping disattivato"} · notifiche {device.notifications_enabled ? "attive" : "disattivate"}</span>
                  </div>
                  <div className="device-order-controls" aria-label={`Ordine ${index + 1}`}>
                    <span className="device-order-position">{index + 1}</span>
                    <button
                      aria-label={`Sposta ${device.name} su`}
                      className="button button-quiet"
                      disabled={loading || deviceBusy || deviceOrderBusy || index === 0}
                      onClick={() => void moveDevice(device.id, -1)}
                      title="Sposta su"
                      type="button"
                    >
                      ↑
                    </button>
                    <button
                      aria-label={`Sposta ${device.name} giù`}
                      className="button button-quiet"
                      disabled={
                        loading ||
                        deviceBusy ||
                        deviceOrderBusy ||
                        index === devices.length - 1
                      }
                      onClick={() => void moveDevice(device.id, 1)}
                      title="Sposta giù"
                      type="button"
                    >
                      ↓
                    </button>
                  </div>
                  <div className="device-form-actions">
                    <button className="button button-secondary" onClick={() => startEditingDevice(device)} type="button">Modifica</button>
                    {device.active && (
                      <button
                        className="button button-secondary"
                        disabled={devices.filter((item) => item.active).length <= 1}
                        onClick={() => void removeDevice(device)}
                        type="button"
                      >Archivia</button>
                    )}
                  </div>
                </div>
              ))}
              {!devices.length && <p className="muted">Nessun dispositivo configurato.</p>}
            </div>
            <p className="settings-save-state" aria-live="polite">
              {loading
                ? "Caricamento dispositivi…"
                : deviceBusy
                  ? "Salvataggio…"
                  : deviceOrderBusy
                    ? "Salvataggio ordine…"
                    : saved
                      ? "Modifiche salvate."
                      : ""}
            </p>
            </div>
          </details>
        </section>

        <section aria-labelledby="usersSettingsTitle">
          <div className="panel users-settings-panel">
            <div className="users-settings-heading">
              <p className="eyebrow">ACCESSI</p>
              <h2 id="usersSettingsTitle">Utenti</h2>
            </div>
            {auth.is_admin && (
              <>
                <form className="user-config-form" onSubmit={addUser}>
                  <label>
                    Nuovo nome utente
                    <input
                      autoComplete="off"
                      maxLength={32}
                      minLength={3}
                      pattern="[A-Za-z0-9_.-]{3,32}"
                      required
                      value={newUsername}
                      onChange={(event) => setNewUsername(event.target.value)}
                    />
                  </label>
                  <label>
                    Password
                    <input
                      autoComplete="new-password"
                      type="password"
                      value={newPassword}
                      onChange={(event) => setNewPassword(event.target.value)}
                    />
                  </label>
                  <button className="button button-primary" disabled={userBusy} type="submit">
                    {userBusy ? "Aggiunta…" : "Aggiungi utente"}
                  </button>
                </form>
                <div className="user-config-list">
                  {users.map((user) => (
                    <div className="user-config-entry" key={user.id}>
                      <div className="device-config-row">
                        <div>
                          <strong>{user.username}</strong>
                          <span>{user.is_admin ? "Amministratore" : "Utente"}</span>
                        </div>
                        <div className="device-form-actions">
                          <button
                            className="button button-secondary"
                            onClick={() => {
                              setPasswordUserId(
                                passwordUserId === user.id ? null : user.id
                              );
                              setResetPassword("");
                            }}
                            type="button"
                          >
                            Modifica password
                          </button>
                          {!user.is_admin && (
                            <button
                              className="button button-secondary"
                              onClick={() => void removeUser(user)}
                              type="button"
                            >
                              Elimina
                            </button>
                          )}
                        </div>
                      </div>
                      {passwordUserId === user.id && (
                        <form
                          className="user-password-form"
                          onSubmit={(event) => void resetUserPassword(event, user.id)}
                        >
                          <label>
                            Nuova password per {user.username}
                            <input
                              autoComplete="new-password"
                              onChange={(event) => setResetPassword(event.target.value)}
                              type="password"
                              value={resetPassword}
                            />
                          </label>
                          <div className="device-form-actions">
                            <button
                              className="button button-primary"
                              disabled={resetPasswordBusy}
                              type="submit"
                            >
                              {resetPasswordBusy ? "Salvataggio…" : "Salva password"}
                            </button>
                            <button
                              className="button button-secondary"
                              onClick={() => setPasswordUserId(null)}
                              type="button"
                            >
                              Annulla
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  ))}
                </div>
              </>
            )}
            {/* <div className="own-password-panel">
              <h3>Modifica la tua password</h3>
              <form className="own-password-form" onSubmit={changeOwnPassword}>
                <label>
                  Password attuale
                  <input
                    autoComplete="current-password"
                    onChange={(event) => setCurrentPassword(event.target.value)}
                    type="password"
                    value={currentPassword}
                  />
                </label>
                <label>
                  Nuova password
                  <input
                    autoComplete="new-password"
                    onChange={(event) => setOwnNewPassword(event.target.value)}
                    type="password"
                    value={ownNewPassword}
                  />
                </label>
                <button className="button button-primary" disabled={ownPasswordBusy} type="submit">
                  {ownPasswordBusy ? "Salvataggio…" : "Aggiorna password"}
                </button>
              </form>
            </div> */}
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
            {loading ? "Caricamento…" : positionBusy ? "Salvataggio…" : saved ? "Configurazione salvata nel database." : ""}
          </p>
        </section>
        <section aria-labelledby="infoSettingsTitle">
          <details className="settings-device-details panel">
            <summary className="settings-dropdown-title">
              <strong id="infoSettingsTitle">Info</strong>
              <span className="settings-dropdown-count">Installazione app</span>
            </summary>
            <div className="settings-device-content">
              <p>
                LAN Watchdog è installabile come app PWA. Dal menu del browser
                scegli “Installa app” oppure “Aggiungi alla schermata Home”.
              </p>
              <p className="muted">
                Per installarla è necessario aprire LAN Watchdog tramite HTTPS
                (HTTP è consentito solo su localhost). L’interfaccia può essere
                aperta offline, ma i dati richiedono che il Raspberry Pi sia
                raggiungibile.
              </p>
            </div>
          </details>
        </section>
        {error && <div className="error-notice" role="alert">{error}</div>}
      </main>
      <footer><span>LAN WATCHDOG</span><span>Le impostazioni sono condivise con tutte le sessioni della dashboard</span></footer>
    </div>
  );
}
