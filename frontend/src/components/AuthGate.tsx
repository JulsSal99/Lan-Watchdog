import { useState } from "react";
import type { FormEvent } from "react";
import { apiRoot, fetchJson } from "../lib/api.js";

interface AuthState {
  configured: boolean;
  authenticated: boolean;
  user: string | null;
  is_admin: boolean;
}

interface AuthGateProps {
  configured: boolean;
  onAuthenticated: () => void;
}

export default function AuthGate({
  configured,
  onAuthenticated
}: AuthGateProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await fetchJson(`${apiRoot}/auth/${configured ? "login" : "setup"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password })
      });
      onAuthenticated();
    } catch (requestError) {
      setError(
        requestError instanceof Error && requestError.message
          ? requestError.message
          : "Impossibile completare l'accesso."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell auth-shell">
      <main className="auth-page">
        <section className="page-heading">
          <div>
            <p className="eyebrow">LAN WATCHDOG</p>
            <h1>{configured ? "Accedi" : "Configurazione iniziale"}</h1>
            <p className="subheading">
              {configured
                ? "Accedi per visualizzare e configurare la rete."
                : "Crea l'account amministratore per iniziare a usare LAN Watchdog."}
            </p>
          </div>
        </section>
        <form className="panel auth-panel" onSubmit={submit}>
          <label>
            Nome utente
            <input
              autoComplete="username"
              maxLength={32}
              minLength={3}
              pattern="[A-Za-z0-9_.-]{3,32}"
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </label>
          <label>
            Password
            <input
              autoComplete={configured ? "current-password" : "new-password"}
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error && <div className="error-notice" role="alert">{error}</div>}
          <button className="button button-primary" disabled={busy} type="submit">
            {busy
              ? "Attendere…"
              : configured
                ? "Accedi"
                : "Crea account amministratore"}
          </button>
        </form>
        <footer><span>LAN WATCHDOG</span><span>Accesso richiesto</span></footer>
      </main>
    </div>
  );
}

export type { AuthState };
