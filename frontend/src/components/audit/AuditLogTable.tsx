/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function AuditLogTable({ logs }: { logs: Array<Record<string, unknown>> }) {
  const rows = logs.length ? logs : [{ tool_call_id: "call_001", agent_name: "mission_planning_agent", tool_name: "mission.generate_coverage_route", permission_level: "L2_DRAFT" }];
  return <div className="panel p-4"><h3 className="mb-3 font-semibold">AuditLogTable</h3><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-2">Agent</th><th>Tool</th><th>Status</th><th>Permission</th></tr></thead><tbody>{rows.map((log) => <tr key={String(log.tool_call_id)} className="border-t border-line"><td className="py-2">{String(log.agent_name)}</td><td>{String(log.tool_name)}</td><td>{String(log.result_summary ?? "success")}</td><td>{String(log.permission_level)}</td></tr>)}</tbody></table></div>;
}
