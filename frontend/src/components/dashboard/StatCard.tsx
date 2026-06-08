/*
 * SkyOps detailed comment: Defines a reusable dashboard widget. The component focuses on scan-friendly operational information rather than marketing or chat-first presentation.
 */
import type { ReactNode } from "react";

export function StatCard({ label, value, icon, tone = "normal" }: { label: string; value: string | number; icon: ReactNode; tone?: "normal" | "danger" }) {
  return (
    <div className="panel p-4">
      <div className="flex items-center justify-between">
        <span className="text-sm text-slate-500">{label}</span>
        <span className={tone === "danger" ? "text-danger" : "text-skyops"}>{icon}</span>
      </div>
      <div className="mt-3 text-3xl font-semibold">{value}</div>
    </div>
  );
}
