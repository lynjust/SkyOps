/*
 * SkyOps detailed comment: Shows the newest agent recommendations in compact
 * cards so operators can scan suggested next steps without opening a chat view.
 */
export function LatestAgentRecommendations({ items }: { items: Array<Record<string, string>> }) {
  const rows = items.length ? items : [{ agent: "MissionPlanningAgent", text: "Area A route draft is ready for review.", risk: "medium" }];
  return (
    <div className="panel p-4">
      <h3 className="mb-3 font-semibold">Latest Agent Recommendations</h3>
      <div className="space-y-2">{rows.map((item, index) => <div key={index} className="rounded-md border border-line p-3 text-sm"><strong>{item.agent}</strong><p className="mt-1 text-slate-600">{item.text}</p></div>)}</div>
    </div>
  );
}