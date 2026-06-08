/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { MissionPlanCard } from "../components/mission/MissionPlanCard";

export function MissionDetailPage() {
  return <MissionPlanCard />;
}
