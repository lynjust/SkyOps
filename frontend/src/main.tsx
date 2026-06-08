/*
 * SkyOps detailed comment: SkyOps source module with comments describing its role in the MVP dashboard, agent orchestration, mock-tool safety model, or operator workflow.
 */
import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./app/App";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
