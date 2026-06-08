/*
 * SkyOps detailed comment: Defines a mission-planning UI component. It presents agent-generated mission details while keeping formal task creation behind operator review.
 */
export function PreflightChecklist() {
  const checks = ["Battery 92%", "GPS good / RTK fixed", "RGB and thermal payload ready", "Wind below threshold"];
  return (
    <div className="panel p-4">
      <h3 className="mb-3 font-semibold">Preflight Checklist Preview</h3>
      <ul className="space-y-2 text-sm">{checks.map((check) => <li key={check} className="rounded-md border border-line px-3 py-2">{check}</li>)}</ul>
    </div>
  );
}
