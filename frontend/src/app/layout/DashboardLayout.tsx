/*
 * SkyOps detailed comment: Defines a dashboard layout component. The comments explain how navigation, status information, and the right-side Copilot are composed without turning the product into a chat-only UI.
 */
import type { ReactNode } from "react";
import type { DashboardSummary, PageKey } from "../../types";
import { Sidebar } from "./Sidebar";
import { AgentCopilotPanel } from "./AgentCopilotPanel";
import { SafetyBanner } from "../../components/dashboard/SafetyBanner";

type Props = {
  children: ReactNode;
  page: PageKey;
  onNavigate: (page: PageKey) => void;
  summary: DashboardSummary;
  onCopilotResult: (result: Record<string, unknown>) => void;
};

export function DashboardLayout({ children, page, onNavigate, onCopilotResult }: Props) {
  const showCopilot = page === "missions" || page === "mission-create" || page === "flight";

  return (
    <div className="min-h-screen bg-[#eef3f6]">
      <Sidebar current={page} onNavigate={onNavigate} />
      <main className={`grid min-h-[calc(100vh-54px)] gap-4 p-4 ${showCopilot ? "grid-cols-[minmax(0,1fr)_360px]" : "grid-cols-1"}`}>
          <section className="min-w-0">
            {page !== "dashboard" ? <SafetyBanner /> : null}
            {children}
          </section>
          {showCopilot ? <AgentCopilotPanel onNavigate={onNavigate} onResult={onCopilotResult} /> : null}
        </main>
    </div>
  );
}
