import "@fontsource/mukta/latin-400.css";
import "@fontsource/mukta/latin-600.css";
import "@fontsource/mukta/latin-800.css";
import "@fontsource/mukta/devanagari-400.css";
import "@fontsource/mukta/devanagari-600.css";
import "@fontsource/mukta/devanagari-800.css";
import "./app.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Root } from "./app";

createRoot(document.getElementById("root")!).render(<StrictMode><Root /></StrictMode>);
if (import.meta.env.PROD) void navigator.serviceWorker?.register("/sw.js");
