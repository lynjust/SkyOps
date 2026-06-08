/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiGet } from "./client";

export function getAuditLogs() {
  return apiGet<Array<Record<string, unknown>>>("/api/audit/logs");
}
