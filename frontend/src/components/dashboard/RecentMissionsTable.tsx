/*
 * SkyOps detailed comment: Renders a small operational table of recent missions.
 * The table is deliberately dense so the dashboard remains useful for repeated
 * operator review.
 */
export function RecentMissionsTable({ missions }: { missions: Array<Record<string, string>> }) {
  const rows = missions.length ? missions : [
    { id: "mission_001", title: "Area A solar inspection", status: "planning", risk: "medium" },
    { id: "mission_002", title: "Area B line review", status: "completed", risk: "low" },
  ];
  return (
    <div className="panel p-4">
      <h3 className="mb-3 font-semibold">Recent Missions</h3>
      <table className="w-full text-left text-sm">
        <thead className="text-slate-500"><tr><th className="py-2">Mission</th><th>Status</th><th>Risk</th></tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id} className="border-t border-line"><td className="py-2">{row.title}</td><td>{row.status}</td><td>{row.risk}</td></tr>)}</tbody>
      </table>
    </div>
  );
}