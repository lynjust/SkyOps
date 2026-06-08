/*
 * SkyOps detailed comment: Defines the compact top plugin navigation for the dashboard shell.
 * Navigation uses icon-only buttons with browser tooltips so the workspace stays focused on operational content.
 */
import { BarChart3, ClipboardCheck, FileText, Gauge, History, Plane, Plus, RadioTower, Settings, ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";
import type { PageKey } from "../../types";
import { routes } from "../router";

const icons: Record<PageKey, ReactNode> = {
  dashboard: <BarChart3 size={19} />,
  missions: <Plane size={19} />,
  "mission-create": <Plus size={19} />,
  flight: <RadioTower size={19} />,
  fleet: <Gauge size={19} />,
  analysis: <ShieldAlert size={19} />,
  reports: <FileText size={19} />,
  approvals: <ClipboardCheck size={19} />,
  audit: <History size={19} />,
  settings: <Settings size={19} />,
};

export function Sidebar({ current, onNavigate }: { current: PageKey; onNavigate: (page: PageKey) => void }) {
  return (
    <nav className="flex h-14 items-center gap-2 overflow-x-auto border-b border-line bg-[#17202A] px-4 text-white">
      <div className="mr-2 flex shrink-0 items-center gap-2 pr-3 text-sm font-semibold">
        <span className="h-2.5 w-2.5 rounded-full bg-[#2C7A6B]" />
        <span>SkyOps</span>
      </div>
      {routes.map((route) => (
        <button
          key={route.key}
          onClick={() => onNavigate(route.key)}
          title={route.label}
          aria-label={route.label}
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-md border transition ${
            current === route.key ? "border-[#2C7A6B] bg-[#2C7A6B] text-white" : "border-white/10 text-slate-200 hover:bg-white/10"
          }`}
        >
          {icons[route.key]}
        </button>
      ))}
      <button
        onClick={() => onNavigate("mission-create")}
        title="新建巡检任务"
        aria-label="新建巡检任务"
        className={`ml-auto flex h-10 w-10 shrink-0 items-center justify-center rounded-md border transition ${
          current === "mission-create" ? "border-white bg-white text-ink" : "border-white/20 bg-white/95 text-ink hover:bg-white"
        }`}
      >
        <Plus size={19} />
      </button>
    </nav>
  );
}