/*
 * SkyOps detailed comment: Shows the action recommended by the flight monitor
 * copilot. The text reminds operators that recommendations are not execution.
 */
export function FlightActionRecommendation({ result }: { result?: Record<string, unknown> }) {
  return <div className="panel p-4"><h3 className="mb-2 font-semibold">Agent Recommendation</h3><p className="text-sm">{String(result?.recommended_action ?? "return_to_home")}</p><p className="mt-2 text-xs text-slate-500">Recommendation only. Execution requires approval.</p></div>;
}