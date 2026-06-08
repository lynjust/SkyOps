/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { EvidenceImagePlaceholder } from "../components/analysis/EvidenceImagePlaceholder";
import { FindingList } from "../components/analysis/FindingList";
import { RiskFilter } from "../components/analysis/RiskFilter";

export function AnalysisPage() {
  return <div className="space-y-4"><div className="grid grid-cols-3 gap-3"><div className="panel p-4">Findings: 2</div><div className="panel p-4">High Risk: 1</div><div className="panel p-4">Human Review: pending</div></div><RiskFilter /><div className="grid grid-cols-2 gap-4"><FindingList /><EvidenceImagePlaceholder /></div></div>;
}
