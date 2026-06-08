/*
 * SkyOps detailed comment: Presents the current flight risk score and supporting
 * explanation returned by the backend flight monitor copilot.
 */
export function RiskScoreCard({ result }: { result?: Record<string, unknown> }) {
  const risk = String(result?.risk_level ?? "high");
  return <div className="panel p-4"><h3 className="mb-2 font-semibold">Risk Score</h3><div className={risk === "high" ? "text-3xl font-semibold text-danger" : "text-3xl font-semibold text-skyops"}>{risk}</div><p className="mt-2 text-sm text-slate-600">{String(result?.message ?? "Low battery and headwind conditions recommend return-to-home review.")}</p></div>;
}