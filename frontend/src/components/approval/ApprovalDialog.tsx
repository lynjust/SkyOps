/*
 * SkyOps detailed comment: Displays the safety approval reminder used near
 * guarded actions. It reinforces that upload, return, pause, and landing actions
 * cannot be executed directly by the agent.
 */
export function ApprovalDialog() {
  return <div className="panel border-warning bg-amber-50 p-4 text-sm text-[#744210]"><strong>Approval Prompt</strong><p className="mt-1">Formal route upload, return-to-home, pause, and landing actions must be confirmed by authorized personnel.</p></div>;
}