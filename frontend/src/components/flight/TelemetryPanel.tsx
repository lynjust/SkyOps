/*
 * SkyOps detailed comment: Defines a flight-monitoring UI component. It displays simulated telemetry, risk, alerts, and recommendations while keeping safety-critical actions approval-gated.
 */
export function TelemetryPanel({ telemetry }: { telemetry: Record<string, number> }) {
  return <div className="grid grid-cols-4 gap-3">{Object.entries(telemetry).map(([key, value]) => <div key={key} className="panel p-3"><div className="text-xs text-slate-500">{key}</div><div className="mt-2 text-xl font-semibold">{value}</div></div>)}</div>;
}
