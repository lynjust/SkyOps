/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiPost } from "./client";

export function createReport() {
  return apiPost("/api/flights/flight_001/reports", {});
}
