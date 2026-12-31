import { useEffect, useState } from "react";
import { apiRoot, fetchJson } from "../../lib/api.js";
import type { LinkTestResponse } from "../../models/dashboard";
import LinkQualityChart from "./LinkQualityChart.tsx";

interface DeviceLinkTestPanelProps {
  deviceId: string;
}

export default function DeviceLinkTestPanel({
  deviceId
}: DeviceLinkTestPanelProps) {
  const [result, setResult] = useState<LinkTestResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setResult(null);
    setError("");
    setLoading(true);
    fetchJson(`${apiRoot}/devices/${encodeURIComponent(deviceId)}/link-test`, {
      method: "POST",
      signal: controller.signal
    })
      .then((response) => {
        if (active) setResult(response as LinkTestResponse);
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Impossibile misurare il collegamento."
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
  }, [attempt, deviceId]);

  return (
    <section className="link-test-panel" aria-labelledby="linkTestTitle">
      <div className="traceroute-heading">
        <div>
          <h3 id="linkTestTitle">Qualità del collegamento</h3>
          <span>Statistiche ICMP · nessun servizio richiesto sul dispositivo</span>
        </div>
        <button
          className="button button-quiet"
          type="button"
          disabled={loading}
          onClick={() => setAttempt((current) => current + 1)}
        >
          {loading ? "In corso…" : "Ripeti test"}
        </button>
      </div>
      {loading && (
        <p className="device-modal-message" role="status">
          Esecuzione di 8 ping ICMP…
        </p>
      )}
      {error && <p className="link-test-error" role="alert">{error}</p>}
      {result && (
        <>
          <div className="link-test-stats">
            <div>
              <span>Perdita pacchetti</span>
              <strong>
                {result.packet_loss.available
                  ? `${result.packet_loss.packet_loss_percent.toFixed(1)}%`
                  : "N/D"}
              </strong>
              {result.packet_loss.available && (
                <small>
                  {result.packet_loss.received_count}/
                  {result.packet_loss.sample_count} ricevuti
                </small>
              )}
            </div>
            <div>
              <span>Latenza media</span>
              <strong>
                {!result.packet_loss.available ||
                result.packet_loss.average_latency_ms === null
                  ? "—"
                  : `${result.packet_loss.average_latency_ms.toFixed(2)} ms`}
              </strong>
              {result.packet_loss.available && (
                <small>
                  Min {result.packet_loss.minimum_latency_ms ?? "—"} /
                  Max {result.packet_loss.maximum_latency_ms ?? "—"} ms
                </small>
              )}
            </div>
          </div>
          {!result.packet_loss.available && (
            <p className="link-test-error" role="alert">
              {result.packet_loss.error}
            </p>
          )}
          {result.packet_loss.available && (
            <>
              <LinkQualityChart samples={result.packet_loss.samples} />
              {result.packet_loss.timed_out && (
                <p className="traceroute-warning" role="status">
                  Il test ping ha raggiunto il timeout; i valori mostrati sono
                  parziali.
                </p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
