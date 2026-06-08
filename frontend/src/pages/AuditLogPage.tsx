/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { useEffect, useState } from "react";
import { getAuditLogs } from "../api/auditApi";
import { AuditLogTable } from "../components/audit/AuditLogTable";

export function AuditLogPage() {
  const [logs, setLogs] = useState<Array<Record<string, unknown>>>([]);
  useEffect(() => { getAuditLogs().then(setLogs).catch(() => setLogs([])); }, []);
  return <div className="space-y-4"><div className="panel p-4"><select className="rounded-md border border-line px-3 py-2 text-sm"><option>Filter by Agent / Tool / Status</option></select></div><AuditLogTable logs={logs} /><div className="grid grid-cols-3 gap-4 text-sm"><div className="panel p-4">Tool Call Logs</div><div className="panel p-4">Safety Block Logs</div><div className="panel p-4">Approval Logs</div></div></div>;
}
