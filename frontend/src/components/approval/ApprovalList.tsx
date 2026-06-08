/*
 * SkyOps detailed comment: Defines an approval workflow component. The UI makes the human-in-the-loop boundary explicit before any guarded or safety-critical action can proceed.
 */
export function ApprovalList({ items, onSelect }: { items: Array<Record<string, unknown>>; onSelect: (item: Record<string, unknown>) => void }) {
  const rows = items.length ? items : [{ approval_id: "appr_001", tool_name: "drone.execute_guarded_command", risk_level: "high", action_summary: "return to home" }];
  return <div className="panel p-4"><h3 className="mb-3 font-semibold">Pending Approval List</h3><div className="space-y-2">{rows.map((item) => <button key={String(item.approval_id)} onClick={() => onSelect(item)} className="w-full rounded-md border border-line p-3 text-left text-sm"><strong>{String(item.tool_name)}</strong><div>{String(item.risk_level)} / {String(item.action_summary)}</div></button>)}</div></div>;
}
