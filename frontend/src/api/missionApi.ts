/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiPost, apiPostBlob } from "./client";

export function createMission(message: string) {
  return apiPost("/api/missions", { message, site_id: "solar_site_A", user_id: "operator_001" });
}

export async function downloadQgcPlan(plan?: Record<string, unknown>) {
  const payload = plan?.mission_spec
    ? {
      mission_spec: plan.mission_spec,
      waypoints: plan.waypoints,
      geofence: plan.geofence,
      rally_points: plan.rally_points,
    }
    : { site_id: "solar_site_A", mission_id: "manual_review", altitude_m: 80, mission_type: "solar_inspection" };
  const { blob, filename } = await apiPostBlob("/api/missions/qgc-plan/export", payload);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename.endsWith(".plan") ? filename : `${filename}.plan`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
