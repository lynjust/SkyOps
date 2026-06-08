/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiGet, apiPost } from "./client";

export function getPendingApprovals() {
  return apiGet<Array<Record<string, unknown>>>("/api/approvals/pending");
}

export function approve(id: string) {
  return apiPost(`/api/approvals/${id}/approve`, {});
}

export function reject(id: string) {
  return apiPost(`/api/approvals/${id}/reject`, {});
}
