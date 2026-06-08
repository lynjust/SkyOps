/*
 * SkyOps detailed comment: Defines a reusable dashboard widget. The component focuses on scan-friendly operational information rather than marketing or chat-first presentation.
 */
import { AlertTriangle } from "lucide-react";

export function SafetyBanner() {
  return (
    <div className="mb-4 flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-[#744210]">
      <AlertTriangle size={17} />
      AI Agent 仅提供规划、分析和建议；安全关键飞行动作必须由授权人员确认。
    </div>
  );
}
