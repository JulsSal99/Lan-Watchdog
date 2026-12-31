import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AppHeader from "../components/AppHeader.tsx";
import OfflineNotifications from "../components/OfflineNotifications.tsx";
import DeviceDetailsModal from "../components/dashboard/DeviceDetailsModal.tsx";
import DeviceSection from "../components/dashboard/DeviceSection.tsx";
import EventsSection from "../components/dashboard/EventsSection.tsx";
import HistorySection from "../components/dashboard/HistorySection.tsx";
import SummarySection from "../components/dashboard/SummarySection.tsx";
import type { AuthState } from "../components/AuthGate.tsx";
import { apiRoot, fetchJson } from "../lib/api.js";
import { palette } from "../lib/constants.js";
import { localTime, statusClass } from "../lib/format.js";
import type {
  ChartSeries,
  DeviceState,
  EventPeriod,
  EventsResponse,
  HistoryPoint,
  HistoryRange,
  HistoryResponse,
  NotificationPosition,
  OfflineNotification,
  OverallState,
  StatusResponse,
  SummaryResponse
} from "../models/dashboard";

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

interface DashboardProps {
  auth: AuthState;
  onLogout: () => void;
}

export default function Dashboard({ auth, onLogout }: DashboardProps) {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [history, setHistory] = useState<HistoryResponse | null>(null);
  const [range, setRange] = useState<HistoryRange>("1h");
  const [events, setEvents] = useState<EventsResponse | null>(null);
  const [eventDevice, setEventDevice] = useState("");
  const [eventPeriod, setEventPeriod] = useState<EventPeriod>("30d");
  const [page, setPage] = useState<number>(1);
  const [notificationPosition, setNotificationPosition] =
    useState<NotificationPosition>("right");
  const [notifications, setNotifications] = useState<OfflineNotification[]>([]);
  const [detailsDevice, setDetailsDevice] =
    useState<StatusResponse["devices"][number] | null>(null);
  const [error, setError] = useState("");
  const previousStatuses = useRef<Record<string, DeviceState> | null>(null);
  const notificationSequence = useRef<number>(0);
  const closeDetails = useCallback(() => setDetailsDevice(null), []);

  useEffect(() => {
    if (!error) return undefined;
    const timeout = window.setTimeout(() => setError(""), 7000);
    return () => window.clearTimeout(timeout);
  }, [error]);

  useEffect(() => {
    const timers = notifications.map((notification) =>
      window.setTimeout(() => {
        setNotifications((current) =>
          current.filter((item) => item.id !== notification.id)
        );
      }, 8000)
    );
    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [notifications]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = (await fetchJson(`${apiRoot}/status`)) as StatusResponse;
        if (active) {
          setStatus(result);
          const position = result.notification_position === "left" ? "left" : "right";
          setNotificationPosition(position);
          const oldStatuses = previousStatuses.current;
          const newlyOffline = result.devices.filter(
            (device) =>
              device.current_status === "DOWN" &&
              device.notifications_enabled &&
              (oldStatuses === null || oldStatuses[device.id] !== "DOWN")
          );
          if (newlyOffline.length) {
            setNotifications((current) => [
              ...current,
              ...newlyOffline.map((device) => ({
                id: ++notificationSequence.current,
                name: device.name,
                ip: device.ip
              }))
            ]);
          }
          previousStatuses.current = result.devices.reduce<
            Record<string, DeviceState>
          >((statuses, device) => {
            statuses[device.id] = device.current_status;
            return statuses;
          }, {});
          setError("");
        }
      } catch (loadError) {
        if (active) {
          setError(
            errorMessage(loadError, "Errore di comunicazione con il server.")
          );
        }
      }
    };
    load();
    const timer = window.setInterval(load, 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [summaryResult, historyResult] = await Promise.all([
          fetchJson(`${apiRoot}/summary`) as Promise<SummaryResponse>,
          fetchJson(
            `${apiRoot}/history?range=${encodeURIComponent(range)}`
          ) as Promise<HistoryResponse>
        ]);
        if (active) {
          setSummary(summaryResult);
          setHistory(historyResult);
          setError("");
        }
      } catch (loadError) {
        if (active) {
          setError(
            errorMessage(loadError, "Errore di comunicazione con il server.")
          );
        }
      }
    };
    load();
    const timer = window.setInterval(load, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [range]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      const params = new URLSearchParams({
        device: eventDevice,
        period: eventPeriod,
        page: String(page),
        per_page: "20"
      });
      try {
        const result = (await fetchJson(
          `${apiRoot}/events?${params.toString()}`
        )) as EventsResponse;
        if (active) {
          setEvents(result);
          setError("");
        }
      } catch (loadError) {
        if (active) {
          setError(
            errorMessage(loadError, "Errore di comunicazione con il server.")
          );
        }
      }
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [eventDevice, eventPeriod, page]);

  const devices = status?.devices ?? [];
  const chartSeries = useMemo<ChartSeries[]>(() => {
    if (!history) return [];
    const buckets = [...new Map<number, string>(
      history.series.map((point) => [point.bucket, point.timestamp] as const)
    )].sort(([left], [right]) => left - right);
    return devices.map((device, index) => {
      const points = new Map<number, HistoryPoint>(
        history.series
          .filter((point) => point.device_id === device.id)
          .map((point) => [point.bucket, point] as const)
      );
      return {
        device,
        color: palette[index % palette.length],
        timestamps: buckets.map(([, timestamp]) => timestamp),
        values: buckets.map(([bucket]) => {
          const point = points.get(bucket);
          return point && point.latency_ms !== null
            ? Number(point.latency_ms)
            : null;
        }),
        states: buckets.map(([bucket]) => {
          const point = points.get(bucket);
          return !point || point.status === "UNKNOWN"
            ? null
            : point.status === "UP"
              ? 1
              : 0;
        })
      };
    });
  }, [devices, history]);

  function changeEventDevice(value: string): void {
    setEventDevice(value);
    setPage(1);
  }

  function changeEventPeriod(value: EventPeriod): void {
    setEventPeriod(value);
    setPage(1);
  }

  const overallLabels: Record<OverallState, string> = {
    UP: "Tutti i dispositivi UP",
    DOWN: "Problemi rilevati",
    WARNING: "Stato parziale",
    UNKNOWN: "In attesa delle misurazioni"
  };
  const overallStatus = status?.overall_status ?? "UNKNOWN";
  const overallClass =
    overallStatus === "WARNING" ? "warning" : statusClass(overallStatus);

  return (
    <div className="app-shell">
      <AppHeader auth={auth} onLogout={onLogout} status={status} />
      <OfflineNotifications
        notifications={notifications}
        position={notificationPosition}
        onDismiss={(id: number) =>
          setNotifications((current) =>
            current.filter((item) => item.id !== id)
          )
        }
      />
      <main>
        <section className="page-heading">
          <div>
            <p className="eyebrow">PANORAMICA INFRASTRUTTURA</p>
            <h1>Stato della rete</h1>
            <p className="subheading">Controllo della connettività locale e Internet</p>
          </div>
          <div className={`overall-badge ${overallClass}`}>
            <span className={`status-dot ${overallClass}`} />
            <span>{overallLabels[overallStatus] || overallLabels.UNKNOWN}</span>
          </div>
        </section>

        <section className="diagnosis-panel" aria-live="polite">
          <span className="diagnosis-icon" aria-hidden="true">i</span>
          <div><strong>Diagnosi indicativa</strong><p>{status?.diagnosis || "In attesa delle prime misurazioni: nessuna diagnosi disponibile."}</p></div>
        </section>

        <DeviceSection devices={devices} onShowDetails={setDetailsDevice} />
        <SummarySection summary={summary} />
        <HistorySection
          chartSeries={chartSeries}
          range={range}
          onRangeChange={setRange}
        />
        <EventsSection
          devices={devices}
          events={events}
          eventDevice={eventDevice}
          eventPeriod={eventPeriod}
          page={page}
          onDeviceChange={changeEventDevice}
          onPeriodChange={changeEventPeriod}
          onPageChange={setPage}
        />
        {error && <div className="error-notice" role="status">{error}</div>}
      </main>
      {detailsDevice && (
        <DeviceDetailsModal
          device={detailsDevice}
          onClose={closeDetails}
        />
      )}
      <footer><span>LAN WATCHDOG</span><span>Diagnostica indicativa · Nessuna causa viene dedotta con certezza da un ping fallito</span></footer>
    </div>
  );
}
