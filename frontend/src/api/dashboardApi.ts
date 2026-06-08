/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiGet } from "./client";
import type { DashboardSummary } from "../types";

export function getDashboardSummary() {
  return apiGet<DashboardSummary>("/api/dashboard/summary");
}
