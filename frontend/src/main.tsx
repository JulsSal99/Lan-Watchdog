import React, { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles/global.css";
import "./styles/dashboard.css";
import "./styles/device-details.css";
import "./styles/auth.css";
import "./styles/settings.css";
import "./styles/network.css";
import AuthGate, { type AuthState } from "./components/AuthGate.tsx";
import { apiRoot, appRoot, fetchJson } from "./lib/api.js";
import Dashboard from "./pages/Dashboard.tsx";
import NetworkPage from "./pages/NetworkPage.tsx";
import SettingsPage from "./pages/SettingsPage.tsx";

const root = document.getElementById("root");
if (!root) throw new Error("Missing React root element");

if ("serviceWorker" in navigator && window.isSecureContext) {
  void navigator.serviceWorker
    .register(`${appRoot}service-worker.js`, { scope: appRoot })
    .catch((registrationError: unknown) => {
      console.error("Service worker registration failed", registrationError);
    });
}

function Application() {
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAuth = useCallback(async () => {
    setLoading(true);
    try {
      setAuth((await fetchJson(`${apiRoot}/auth`)) as AuthState);
      setError("");
    } catch (loadError) {
      setError(
        loadError instanceof Error && loadError.message
          ? loadError.message
          : "Impossibile verificare l'accesso."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAuth();
  }, [loadAuth]);

  async function logout() {
    try {
      await fetchJson(`${apiRoot}/auth/logout`, { method: "POST" });
      setAuth((current) =>
        current ? { ...current, authenticated: false, user: null } : current
      );
      setError("");
    } catch (logoutError) {
      setError(
        logoutError instanceof Error && logoutError.message
          ? logoutError.message
          : "Impossibile terminare la sessione."
      );
    }
  }

  if (loading) {
    return <main className="auth-page"><p className="muted">Verifica accesso…</p></main>;
  }
  if (error && !auth) {
    return (
      <main className="auth-page">
        <div className="error-notice" role="alert">{error}</div>
        <button className="button button-secondary" onClick={() => void loadAuth()}>
          Riprova
        </button>
      </main>
    );
  }
  if (!auth) return null;
  if (!auth.authenticated) {
    return <AuthGate configured={auth.configured} onAuthenticated={() => void loadAuth()} />;
  }

  const isSettings = window.location.pathname.replace(/\/+$/, "").endsWith("/settings");
  const isNetwork = window.location.pathname.replace(/\/+$/, "").endsWith("/network");
  return (
    <>
      {error && <div className="error-notice auth-error" role="alert">{error}</div>}
      {isSettings ? (
        <SettingsPage auth={auth} onLogout={logout} />
      ) : isNetwork ? (
        <NetworkPage auth={auth} onLogout={logout} />
      ) : (
        <Dashboard auth={auth} onLogout={logout} />
      )}
    </>
  );
}

createRoot(root).render(<Application />);
