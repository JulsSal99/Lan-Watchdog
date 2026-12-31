import { useEffect, useRef, useState } from "react";
import type { Device } from "../../models/dashboard";
import { apiRoot, fetchJson } from "../../lib/api.js";
import { localTime } from "../../lib/format.js";
import DeviceLinkTestPanel from "./DeviceLinkTestPanel.tsx";

interface DeviceDetailsResponse {
  device: Device & {
    daily_uptime_percent: number | null;
  };
  neighbor: {
    mac_address: string | null;
    interface: string | null;
    state: string | null;
    note: string | null;
  };
  traceroute: {
    command: string;
    protocol: TracerouteProtocol;
    output: string;
    duration_seconds: number;
    timed_out: boolean;
    exit_code: number | null;
  };
}

type TracerouteProtocol = "udp" | "icmp" | "tcp";

const protocols: { value: TracerouteProtocol; label: string }[] = [
  { value: "udp", label: "UDP" },
  { value: "icmp", label: "ICMP (-I)" },
  { value: "tcp", label: "TCP (-T)" }
];

interface DeviceDetailsModalProps {
  device: Device;
  onClose: () => void;
}

function percentage(value: number | null): string {
  return value === null ? "Dati insufficienti" : `${value.toFixed(2)}%`;
}

export default function DeviceDetailsModal({
  device,
  onClose
}: DeviceDetailsModalProps) {
  const [details, setDetails] = useState<DeviceDetailsResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [protocol, setProtocol] = useState<TracerouteProtocol>("udp");
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const previousFocus = document.activeElement;
    dialogRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (previousFocus instanceof HTMLElement) previousFocus.focus();
    };
  }, [onClose]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setDetails(null);
    setError("");
    setLoading(true);
    fetchJson(
      `${apiRoot}/devices/${encodeURIComponent(device.id)}/details`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ protocol }),
        signal: controller.signal
      }
    )
      .then((result) => {
        if (active) setDetails(result as DeviceDetailsResponse);
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Impossibile recuperare i dettagli del dispositivo."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [attempt, device.id, protocol]);

  return (
    <div
      className="device-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="device-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="deviceModalTitle"
        tabIndex={-1}
        ref={dialogRef}
      >
        <div className="device-modal-heading">
          <div>
            <p className="eyebrow">DIAGNOSTICA SU RICHIESTA</p>
            <h2 id="deviceModalTitle">{device.name}</h2>
            <span className="device-ip">{device.ip}</span>
          </div>
          <button
            className="device-modal-close"
            type="button"
            onClick={onClose}
            aria-label="Chiudi dettagli"
          >
            ×
          </button>
        </div>
        <div className="device-modal-grid">
          <DeviceLinkTestPanel deviceId={device.id} />
          {loading && (
            <p className="device-modal-message" role="status">
              Esecuzione del traceroute…
            </p>
          )}
          {error && (
            <div className="device-modal-error" role="alert">
              <p>{error}</p>
              <button
                className="button button-secondary"
                type="button"
                onClick={() => setAttempt((current) => current + 1)}
              >
                Riprova
              </button>
            </div>
          )}
          {details && (
            <>
              <section className="device-info-panel" aria-labelledby="deviceInfoTitle">
                <h3 id="deviceInfoTitle">Informazioni dispositivo</h3>
                <div className="device-modal-stats">
                  <div>
                    <span>Stato</span>
                    <strong>{details.device.current_status}</strong>
                  </div>
                  <div>
                    <span>Latenza ultima</span>
                    <strong>
                      {details.device.latency_ms === null
                        ? "—"
                        : `${Number(details.device.latency_ms).toFixed(1)} ms`}
                    </strong>
                  </div>
                  <div>
                    <span>Packet loss</span>
                    <strong>
                      {details.device.packet_loss === null
                        ? "—"
                        : `${Number(details.device.packet_loss).toFixed(1)}%`}
                    </strong>
                  </div>
                  <div>
                    <span>Uptime ultime 24 ore</span>
                    <strong>{percentage(details.device.daily_uptime_percent)}</strong>
                  </div>
                  <div>
                    <span>Ultimo controllo</span>
                    <strong>{localTime(details.device.last_check)}</strong>
                  </div>
                  <div>
                    <span>Ultima risposta valida</span>
                    <strong>{localTime(details.device.last_success)}</strong>
                  </div>
                  <div>
                    <span>MAC address LAN</span>
                    <strong>{details.neighbor.mac_address || "Non rilevato"}</strong>
                  </div>
                  <div>
                    <span>Interfaccia locale</span>
                    <strong>{details.neighbor.interface || "—"}</strong>
                  </div>
                  <div>
                    <span>Stato ARP</span>
                    <strong>{details.neighbor.state || "—"}</strong>
                  </div>
                </div>
                {details.neighbor.note && (
                  <p className="device-modal-note">{details.neighbor.note}</p>
                )}
              </section>
              <section className="traceroute-panel" aria-labelledby="tracerouteTitle">
                <div className="traceroute-heading">
                  <div>
                    <h3 id="tracerouteTitle">
                      Traceroute {details.traceroute.protocol.toUpperCase()}
                    </h3>
                    <span>
                      {details.traceroute.command} · {details.traceroute.duration_seconds}s
                    </span>
                  </div>
                  <button
                    className="button button-quiet"
                    type="button"
                    disabled={loading}
                    onClick={() => setAttempt((current) => current + 1)}
                  >
                    Ripeti
                  </button>
                </div>
                <div className="traceroute-tabs" role="group" aria-label="Protocollo traceroute">
                  {protocols.map((option) => (
                    <button
                      className={`button traceroute-tab${protocol === option.value ? " selected" : ""}`}
                      type="button"
                      key={option.value}
                      aria-pressed={protocol === option.value}
                      disabled={loading}
                      onClick={() => setProtocol(option.value)}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
                {details.traceroute.timed_out && (
                  <p className="traceroute-warning" role="status">
                    Tempo massimo raggiunto; viene mostrato l’output disponibile.
                  </p>
                )}
                {details.traceroute.exit_code !== null &&
                  details.traceroute.exit_code !== 0 && (
                    <p className="traceroute-warning" role="status">
                      Il comando è terminato con codice {details.traceroute.exit_code}.
                    </p>
                  )}
                <pre className="traceroute-output">
                  {details.traceroute.output || "Il comando non ha prodotto output."}
                </pre>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
