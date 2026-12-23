import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles/console.css";
import "./styles/agent-ui.css";
import "./styles/stitch.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
