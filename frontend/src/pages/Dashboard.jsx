import { useEffect, useMemo, useRef, useState } from "react";
import AppHeader from "../components/AppHeader.jsx";
import OfflineNotifications from "../components/OfflineNotifications.jsx";
import DeviceSection from "../components/dashboard/DeviceSection.jsx";
import EventsSection from "../components/dashboard/EventsSection.jsx";
import HistorySection from "../components/dashboard/HistorySection.jsx";
import SummarySection from "../components/dashboard/SummarySection.jsx";
import { apiRoot, fetchJson } from "../lib/api.js";
import { palette } from "../lib/constants.js";
import { localTime, statusClass } from "../lib/format.js";

export default function Dashboard() {
  const [status, setStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [history, setHistory] = useState(null);
  const [range, setRange] = useState("1h");
  const [events, setEvents] = useState(null);
  const [eventDevice, setEventDevice] = useState("");
  const [eventPeriod, setEventPeriod] = useState("30d");
  const [page, setPage] = useState(1);
  const [notificationPosition, setNotificationPosition] = useState("right");
  const [notifications, setNotifications] = useState([]);
  const [error, setError] = useState("");
  const previousStatuses = useRef(null);
  const notificationSequence = useRef(0);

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
        const result = await fetchJson(`${apiRoot}/status`);
        if (active) {
          setStatus(result);
          const position = result.notification_position === "left" ? "left" : "right";
          setNotificationPosition(position);
          const oldStatuses = previousStatuses.current;
          const newlyOffline = result.devices.filter(
            (device) =>
              device.current_status === "DOWN" &&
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
          previousStatuses.current = Object.fromEntries(
            result.devices.map((device) => [device.id, device.current_status])
          );
          setError("");
        }
      } catch (loadError) {
        if (active) setError(loadError.message || "Errore di comunicazione con il server.");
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
          fetchJson(`${apiRoot}/summary`),
          fetchJson(`${apiRoot}/history?range=${encodeURIComponent(range)}`)
        ]);
        if (active) {
          setSummary(summaryResult);
          setHistory(historyResult);
          setError("");
        }
      } catch (loadError) {
        if (active) setError(loadError.message || "Errore di comunicazione con il server.");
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
        const result = await fetchJson(`${apiRoot}/events?${params.toString()}`);
        if (active) {
          setEvents(result);
          setError("");
        }
      } catch (loadError) {
        if (active) setError(loadError.message || "Errore di comunicazione con il server.");
      }
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [eventDevice, eventPeriod, page]);

  const devices = status?.devices || [];
  const chartSeries = useMemo(() => {
    if (!history) return [];
    const buckets = [
      ...new Map(
        history.series.map((point) => [point.bucket, point.timestamp])
      )
    ].sort((a, b) => a[0] - b[0]);
    return devices.map((device, index) => {
      const points = new Map(
        history.series
          .filter((point) => point.device_id === device.id)
          .map((point) => [point.bucket, point])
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

  function changeEventDevice(value) {
    setEventDevice(value);
    setPage(1);
  }

  function changeEventPeriod(value) {
    setEventPeriod(value);
    setPage(1);
  }

  const overallLabels = {
    UP: "Tutti i dispositivi UP",
    DOWN: "Problemi rilevati",
    WARNING: "Stato parziale",
    UNKNOWN: "In attesa delle misurazioni"
  };
  const overallStatus = status?.overall_status || "UNKNOWN";
  const overallClass =
    overallStatus === "WARNING" ? "warning" : statusClass(overallStatus);

  return (
    <div className="app-shell">
      <AppHeader status={status} />
      <OfflineNotifications
        notifications={notifications}
        position={notificationPosition}
        onDismiss={(id) =>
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

        <DeviceSection devices={devices} />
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
      <footer><span>LAN WATCHDOG</span><span>Diagnostica indicativa · Nessuna causa viene dedotta con certezza da un ping fallito</span></footer>
    </div>
  );
}
