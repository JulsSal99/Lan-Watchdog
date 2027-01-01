import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { AuthState } from "../components/AuthGate.tsx";
import AppHeader from "../components/AppHeader.tsx";
import { apiRoot, fetchJson } from "../lib/api.js";

interface NetworkInterface {
  name: string;
  address: string;
  network: string;
  gateway: string | null;
}

interface Neighbor {
  ip: string;
  mac_address: string;
  interface: string | null;
  state: string | null;
  device_name: string | null;
}

interface NetworkSnapshot {
  interfaces: NetworkInterface[];
  neighbors: Neighbor[];
  notes: string[];
  default_gateway: string | null;
  generated_at: string;
}

interface NetworkPageProps {
  auth: AuthState;
  onLogout: () => void;
}

function isIPv4Address(value: string): boolean {
  const octets = value.split(".");
  return octets.length === 4 && octets.every((octet) => {
    if (!/^\d{1,3}$/.test(octet)) return false;
    const number = Number(octet);
    return number >= 0 && number <= 255;
  });
}

function localTime(value: string | undefined): string {
  if (!value) return "Non disponibile";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Non disponibile" : date.toLocaleTimeString();
}

export default function NetworkPage({ auth, onLogout }: NetworkPageProps) {
  const [snapshot, setSnapshot] = useState<NetworkSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [routerIp, setRouterIp] = useState("");
  const [routerLookupAttempted, setRouterLookupAttempted] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchJson(`${apiRoot}/network`)
      .then((result) => {
        if (!active) return;
        const network = result as NetworkSnapshot;
        setSnapshot(network);
        setRouterIp((current) => current || network.default_gateway || "");
        setError("");
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(
            loadError instanceof Error && loadError.message
              ? loadError.message
              : "Impossibile caricare le informazioni di rete."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refresh]);

  function lookupRouter(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    setRouterLookupAttempted(true);
    if (!isIPv4Address(routerIp.trim())) {
      setError("Inserisci un indirizzo IPv4 valido per il router.");
      return;
    }
    setError("");
  }

  const router = snapshot?.neighbors.find(
    (neighbor) => neighbor.ip === routerIp.trim()
  );
  const showRouterResult = routerLookupAttempted && isIPv4Address(routerIp.trim());

  return (
    <div className="app-shell">
      <AppHeader auth={auth} onLogout={onLogout} network />
      <main className="network-page">
        <section className="page-heading network-page-heading">
          <div>
            <p className="eyebrow">ANALISI LOCALE</p>
            <h1>Network</h1>
            <p className="subheading">
              Interfacce, gateway e dispositivi visibili nella cache ARP del server.
            </p>
          </div>
          <button
            className="button button-secondary"
            disabled={loading}
            onClick={() => setRefresh((current) => current + 1)}
            type="button"
          >
            {loading ? "Lettura…" : "Aggiorna dati"}
          </button>
        </section>

        <section className="network-notice" aria-live="polite">
          <span className="diagnosis-icon" aria-hidden="true">i</span>
          <div>
            <strong>Rilevamento passivo</strong>
            <p>
              I dispositivi elencati sono già presenti nella cache di rete del server.
              Non vengono eseguite scansioni della subnet. Questa cache non è la
              tabella ARP del router: leggerla richiede un’integrazione supportata
              dal modello del modem e credenziali autorizzate.
            </p>
          </div>
        </section>

        <section aria-labelledby="networkInterfacesTitle">
          <div className="section-heading">
            <div>
              <p className="eyebrow">CONNESSIONE DEL SERVER</p>
              <h2 id="networkInterfacesTitle">Interfacce e gateway</h2>
            </div>
            <span className="network-count">
              {snapshot?.interfaces.length ?? 0} interfacce
            </span>
          </div>
          <div className="network-interface-grid">
            {snapshot?.interfaces.map((networkInterface) => (
              <article className="panel network-interface-card" key={`${networkInterface.name}-${networkInterface.address}`}>
                <strong>{networkInterface.name}</strong>
                <dl>
                  <div><dt>Indirizzo</dt><dd>{networkInterface.address}</dd></div>
                  <div><dt>Rete</dt><dd>{networkInterface.network}</dd></div>
                  <div><dt>Gateway</dt><dd>{networkInterface.gateway || "Non rilevato"}</dd></div>
                </dl>
              </article>
            ))}
            {!loading && !snapshot?.interfaces.length && (
              <p className="muted network-empty">Nessuna interfaccia IPv4 disponibile.</p>
            )}
          </div>
        </section>

        <section aria-labelledby="routerLookupTitle">
          <div className="section-heading">
            <div>
              <p className="eyebrow">RICERCA NELLA CACHE LOCALE</p>
              <h2 id="routerLookupTitle">Router o modem</h2>
            </div>
          </div>
          <div className="panel network-router-panel">
            <form className="network-router-form" onSubmit={lookupRouter}>
              <label htmlFor="routerIp">Indirizzo IPv4 del router</label>
              <div>
                <input
                  autoComplete="off"
                  id="routerIp"
                  inputMode="decimal"
                  onChange={(event) => {
                    setRouterIp(event.target.value);
                    setRouterLookupAttempted(false);
                    setError("");
                  }}
                  placeholder="192.168.1.1"
                  value={routerIp}
                />
                <button className="button button-primary" type="submit">
                  Cerca nella cache
                </button>
              </div>
            </form>
            {showRouterResult && (
              <div className="router-lookup-result" aria-live="polite">
                {router ? (
                  <>
                    <strong>Voce trovata nella cache locale</strong>
                    <span>{router.ip} · {router.mac_address} · {router.state || "stato non disponibile"}</span>
                  </>
                ) : (
                  <span>
                    Nessuna voce per {routerIp.trim()} nella cache ARP locale.
                    Non è stata interrogata la tabella del router.
                  </span>
                )}
              </div>
            )}
          </div>
        </section>

        <section aria-labelledby="networkNeighborsTitle">
          <div className="section-heading">
            <div>
              <p className="eyebrow">DISPOSITIVI OSSERVATI</p>
              <h2 id="networkNeighborsTitle">Cache ARP / neighbor</h2>
            </div>
            <span className="network-count">
              {snapshot?.neighbors.length ?? 0} voci
            </span>
          </div>
          <div className="panel network-table-panel">
            <div className="network-table-wrap">
              <table className="network-table">
                <thead>
                  <tr>
                    <th>Indirizzo IP</th>
                    <th>MAC</th>
                    <th>Interfaccia</th>
                    <th>Stato cache</th>
                    <th>LAN Watchdog</th>
                  </tr>
                </thead>
                <tbody>
                  {snapshot?.neighbors.map((neighbor) => (
                    <tr key={`${neighbor.ip}-${neighbor.interface}`}>
                      <td>{neighbor.ip}</td>
                      <td>{neighbor.mac_address}</td>
                      <td>{neighbor.interface || "—"}</td>
                      <td>{neighbor.state || "—"}</td>
                      <td>{neighbor.device_name || "Non configurato"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!loading && !snapshot?.neighbors.length && (
              <p className="muted network-empty">
                La cache locale non contiene voci ARP IPv4 al momento.
              </p>
            )}
          </div>
          <p className="network-refresh-time">
            {loading
              ? "Lettura dei dati…"
              : `Ultimo aggiornamento: ${localTime(snapshot?.generated_at)}`}
          </p>
        </section>

        {snapshot?.notes.map((note) => (
          <p className="network-note" key={note}>{note}</p>
        ))}
        {error && <div className="error-notice" role="alert">{error}</div>}
      </main>
      <footer>
        <span>LAN WATCHDOG</span>
        <span>Le informazioni mostrate provengono dal server che ospita l’applicazione</span>
      </footer>
    </div>
  );
}
