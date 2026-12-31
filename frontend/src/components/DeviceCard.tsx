import type { CSSProperties } from "react";
import { categories, palette } from "../lib/constants.js";
import { localTime, statusClass } from "../lib/format.js";
import { iconRoot } from "../lib/api.js";
import type { Device } from "../models/dashboard";

interface DeviceCardProps {
  device: Device;
  index: number;
  onShowDetails: (device: Device) => void;
}

export default function DeviceCard({
  device,
  index,
  onShowDetails
}: DeviceCardProps) {
  const color = palette[index % palette.length] ?? "#4c9aff";
  const css = statusClass(device.current_status);
  const label = !device.ping_enabled
    ? "PING SOSPESO"
    : device.current_status === "UNKNOWN"
      ? "IN ATTESA"
      : device.current_status;
  const latency =
    device.current_status === "UP" && device.latency_ms !== null
      ? Number(device.latency_ms).toFixed(1)
      : null;
  const loss = device.last_check
    ? `${Number(device.packet_loss || 0).toFixed(1)}%`
    : "—";
  const category = device.category && categories.has(device.category)
    ? device.category
    : "generico";
  const cardStyle: CSSProperties & { "--device-color": string } = {
    "--device-color": color
  };
  return (
    <article className={`device-card ${css}`} style={cardStyle}>
      <div className="device-card-top">
        <div className="device-heading">
          <img
            className="device-icon"
            title={categories.get(category)?.label || "Generico"}
            src={`${iconRoot}${category}.svg`}
            alt=""
            loading="lazy"
          />
          <div>
            <h3 className="device-name">{device.name}</h3>
            <span className="device-ip">{device.ip}</span>
          </div>
        </div>
        <span className={`device-state ${css}`}>
          <span className={`status-dot ${css}`} />
          {label}
        </span>
      </div>
      <div className="device-latency">
        {latency === null ? "—" : <>{latency}<small> ms</small></>}
      </div>
      <dl className="device-details">
        <div><dt>Packet loss</dt><dd>{loss}</dd></div>
        <div><dt>Errori consecutivi</dt><dd>{Number(device.consecutive_failures || 0)}</dd></div>
        <div><dt>Ultimo controllo</dt><dd title={device.last_check || ""}>{localTime(device.last_check)}</dd></div>
        <div><dt>Ultima risposta valida</dt><dd title={device.last_success || ""}>{localTime(device.last_success)}</dd></div>
      </dl>
      <button
        className="button button-secondary device-details-button"
        type="button"
        onClick={() => onShowDetails(device)}
      >
        Dettagli rete
      </button>
    </article>
  );
}
