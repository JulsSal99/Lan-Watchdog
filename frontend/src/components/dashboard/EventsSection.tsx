import type { Dispatch, SetStateAction } from "react";
import { apiRoot } from "../../lib/api.js";
import { duration, localTime } from "../../lib/format.js";
import type {
  Device,
  EventPeriod,
  EventsResponse
} from "../../models/dashboard";

interface EventsSectionProps {
  devices: Device[];
  events: EventsResponse | null;
  eventDevice: string;
  eventPeriod: EventPeriod;
  page: number;
  onDeviceChange: (deviceId: string) => void;
  onPeriodChange: (period: EventPeriod) => void;
  onPageChange: Dispatch<SetStateAction<number>>;
}

export default function EventsSection({
  devices,
  events,
  eventDevice,
  eventPeriod,
  page,
  onDeviceChange,
  onPeriodChange,
  onPageChange
}: EventsSectionProps) {
  return (
    <section aria-labelledby="eventsTitle">
      <div className="section-heading events-heading">
        <div><p className="eyebrow">REGISTRO</p><h2 id="eventsTitle">Storico eventi</h2></div>
        <a className="button button-secondary export-button" href={`${apiRoot}/export/csv`}>Esporta CSV <span aria-hidden="true">↓</span></a>
      </div>
      <div className="panel event-panel">
        <div className="event-toolbar">
          <label className="select-wrap">
            <span className="sr-only">Filtra per dispositivo</span>
            <select value={eventDevice} onChange={(event) => onDeviceChange(event.target.value)}>
              <option value="">Tutti i dispositivi</option>
              {devices.map((device) => <option key={device.id} value={device.id}>{device.name}</option>)}
            </select>
          </label>
          <label className="select-wrap">
            <span className="sr-only">Filtra per periodo</span>
            <select value={eventPeriod} onChange={(event) => onPeriodChange(event.target.value as EventPeriod)}>
              <option value="24h">Ultime 24 ore</option>
              <option value="7d">Ultimi 7 giorni</option>
              <option value="30d">Ultimi 30 giorni</option>
              <option value="all">Tutto lo storico</option>
            </select>
          </label>
        </div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Evento</th><th>Dispositivo</th><th>Inizio</th><th>Fine</th><th>Durata</th><th>Stato</th></tr></thead>
            <tbody>
              {!events?.events.length ? (
                <tr><td colSpan={6} className="empty-state">{events ? "Nessun evento nel periodo selezionato." : "Caricamento eventi…"}</td></tr>
              ) : events.events.map((event) => {
                const down = event.event_type === "DOWN";
                const open = down && !event.ended_at;
                return (
                  <tr key={event.id}>
                    <td><span className={`event-type ${down ? "down" : "up"}`}><span className={`status-dot ${down ? "down" : "up"}`} />{down ? "DOWN" : "UP"}</span></td>
                    <td>{event.device_name} <span className="device-ip">· {event.ip}</span></td>
                    <td>{localTime(event.started_at, true)}</td>
                    <td>{event.ended_at ? localTime(event.ended_at, true) : "—"}</td>
                    <td>{open ? duration((Date.now() - new Date(event.started_at).getTime()) / 1000) : duration(event.duration_seconds)}</td>
                    <td><span className={`event-chip ${open ? "open" : ""}`}>{open ? "APERTO" : down ? "CHIUSO" : "RIPRISTINATO"}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="pagination">
          <span>{events ? `${events.total} eventi` : "—"}</span>
          <div>
            <button className="button button-quiet" type="button" disabled={!events || page <= 1} onClick={() => onPageChange((value) => value - 1)}>← Precedente</button>
            <span>{events ? `${events.page} / ${Math.max(1, events.pages)}` : "1 / 1"}</span>
            <button className="button button-quiet" type="button" disabled={!events || page >= events.pages} onClick={() => onPageChange((value) => value + 1)}>Successiva →</button>
          </div>
        </div>
      </div>
    </section>
  );
}
