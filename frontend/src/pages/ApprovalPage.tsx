/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { useEffect, useState } from "react";
import { getPendingApprovals } from "../api/approvalApi";
import { ApprovalDetailPanel } from "../components/approval/ApprovalDetailPanel";
import { ApprovalList } from "../components/approval/ApprovalList";

export function ApprovalPage() {
  const [items, setItems] = useState<Array<Record<string, unknown>>>([]);
  const [selected, setSelected] = useState<Record<string, unknown>>();
  useEffect(() => { getPendingApprovals().then(setItems).catch(() => setItems([])); }, []);
  return <div className="grid grid-cols-[360px_minmax(0,1fr)] gap-4"><ApprovalList items={items} onSelect={setSelected} /><ApprovalDetailPanel item={selected ?? items[0]} /></div>;
}
