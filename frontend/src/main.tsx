import React from "react";
import { createRoot } from "react-dom/client";
import "../../static/css/style.css";
import Dashboard from "./pages/Dashboard.tsx";
import SettingsPage from "./pages/SettingsPage.tsx";

const root = document.getElementById("root");
if (!root) throw new Error("Missing React root element");
const page = window.location.pathname.replace(/\/+$/, "").endsWith("/settings")
  ? <SettingsPage />
  : <Dashboard />;
createRoot(root).render(page);
