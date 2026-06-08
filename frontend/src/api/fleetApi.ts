/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiGet, apiPost } from "./client";

export function getFleetStatus() {
  return apiGet("/api/fleet/status");
}

export function createDispatchPlan() {
  return apiPost("/api/fleet/dispatch-plan", { task_id: "task_001" });
}
