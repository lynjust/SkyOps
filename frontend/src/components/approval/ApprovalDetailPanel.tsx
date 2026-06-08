/*
 * SkyOps detailed comment: Defines an approval workflow component. The UI makes the human-in-the-loop boundary explicit before any guarded or safety-critical action can proceed.
 */
import { approve, reject } from "../../api/approvalApi";

export function ApprovalDetailPanel({ item }: { item?: Record<string, unknown> }) {
  const id = String(item?.approval_id ?? "appr_001");
  return <div className="panel p-4"><h3 className="mb-2 font-semibold">Approval Detail Panel</h3><p className="text-sm">Risk Explanation: {String(item?.risk_level ?? "high")} action requires human confirmation.</p><p className="mt-2 text-sm">Tool Call Summary: {String(item?.tool_name ?? "drone.execute_guarded_command")}</p><div className="mt-4 flex gap-2"><button onClick={() => approve(id)} className="rounded-md bg-skyops px-3 py-2 text-sm text-white">Approve</button><button onClick={() => reject(id)} className="rounded-md border border-line px-3 py-2 text-sm">Reject</button></div></div>;
}
