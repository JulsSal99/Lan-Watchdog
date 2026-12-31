import { useEffect, useRef, useState } from "react";
import { apiRoot, fetchJson } from "../../lib/api.js";
import type { LinkTestResponse, LinkTestSample } from "../../models/dashboard";
import LinkQualityChart from "./LinkQualityChart.tsx";

interface DeviceLinkTestPanelProps {
  deviceId: string;
}

const MAX_SAMPLES = 60;
const SAMPLE_INTERVAL_MS = 1000;

export default function DeviceLinkTestPanel({
  deviceId
}: DeviceLinkTestPanelProps) {
  const [samples, setSamples] = useState<LinkTestSample[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(true);
  const sequence = useRef(0);

  useEffect(() => {
    setSamples([]);
    setError("");
    setLoading(true);
    sequence.current = 0;
  }, [deviceId]);

  useEffect(() => {
    if (!running) return;

    let active = true;
    const controller = new AbortController();
    setError("");
    let timeout: number | undefined;

    const poll = async () => {
      try {
        const response = await fetchJson(
          `${apiRoot}/devices/${encodeURIComponent(deviceId)}/link-test`,
          {
            method: "POST",
            signal: controller.signal
          }
        ) as LinkTestResponse;
        if (active) {
          const packetLoss = response.packet_loss;
          if (packetLoss.available) {
            const newSamples = packetLoss.samples.map((sample) => ({
              ...sample,
              sequence: ++sequence.current
            }));
            setSamples((current) =>
              [...current, ...newSamples].slice(-MAX_SAMPLES)
            );
            setError("");
          } else {
            setError(packetLoss.error);
          }
        }
      } catch (loadError: unknown) {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Impossibile misurare il collegamento."
          );
        }
      } finally {
        if (active) {
          setLoading(false);
          timeout = window.setTimeout(() => void poll(), SAMPLE_INTERVAL_MS);
        }
      }
    };

    void poll();
    return () => {
      active = false;
      if (timeout !== undefined) window.clearTimeout(timeout);
      controller.abort();
    };
  }, [deviceId, running]);

  const receivedSamples = samples.flatMap((sample) =>
    sample.latency_ms === null ? [] : [sample.latency_ms]
  );
  const lostCount = samples.length - receivedSamples.length;
  const packetLossPercent = samples.length
    ? (lostCount * 100) / samples.length
    : null;
  const averageLatency = receivedSamples.length
    ? receivedSamples.reduce((sum, latency) => sum + latency, 0) /
    receivedSamples.length
    : null;
  const jitterSamples = samples.flatMap((sample, index) => {
    const previous = samples[index - 1];
    return index > 0 &&
      sample.latency_ms !== null &&
      previous?.latency_ms !== null
      ? [Math.abs(sample.latency_ms - previous.latency_ms)]
      : [];
  });
  const averageJitter = jitterSamples.length
    ? jitterSamples.reduce((sum, jitter) => sum + jitter, 0) /
    jitterSamples.length
    : null;

  return (
    <section className="link-test-panel" aria-labelledby="linkTestTitle">
      <div className="traceroute-heading">
        <div>
          <h3 id="linkTestTitle">Qualità del collegamento</h3>
          <span>Ping ICMP in tempo reale · ultimi {MAX_SAMPLES} campioni</span>
        </div>
        <div className="link-test-controls">
          {running ? (
            <button
              className="button button-secondary"
              type="button"
              disabled={!running}
              onClick={() => {
                setLoading(false);
                setRunning(false);
              }}
            >
              Sospendi
            </button>
          ) : (
            <button
              className="button button-primary"
              type="button"
              disabled={running}
              onClick={() => {
                setLoading(true);
                setRunning(true);
              }}
            >
              Avvia
            </button>
          )}
        </div>
      </div>
      <p className="device-modal-message" role="status">
        {running
          ? loading
            ? "Avvio del monitoraggio…"
            : "Monitoraggio in tempo reale attivo."
          : "Monitoraggio sospeso."}
      </p>
      {error && <p className="link-test-error" role="alert">{error}</p>}
      {samples.length > 0 && (
        <>
          <div className="link-test-stats">
            <div>
              <span>Perdita pacchetti</span>
              <strong>
                {packetLossPercent === null
                  ? "—"
                  : `${packetLossPercent.toFixed(1)}%`}
              </strong>
              <small>
                {receivedSamples.length}/{samples.length} ping ricevuti
              </small>
            </div>
            <div>
              <span>Latenza media</span>
              <strong>
                {averageLatency === null
                  ? "—"
                  : `${averageLatency.toFixed(2)} ms`}
              </strong>
              {receivedSamples.length > 0 && (
                <small>
                  Min {Math.min(...receivedSamples).toFixed(2)} /
                  Max {Math.max(...receivedSamples).toFixed(2)} ms
                </small>
              )}
            </div>
            <div>
              <span>Jitter medio</span>
              <strong>
                {averageJitter === null
                  ? "—"
                  : `${averageJitter.toFixed(2)} ms`}
              </strong>
              <small>Variazione tra ping consecutivi</small>
            </div>
          </div>
          <LinkQualityChart samples={samples} />
        </>
      )}
    </section>
  );
}
