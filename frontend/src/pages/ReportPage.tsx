/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { useState } from "react";
import { createReport } from "../api/reportApi";
import { ExportButtons } from "../components/report/ExportButtons";
import { ReportPreview } from "../components/report/ReportPreview";
import { ReportSummaryCard } from "../components/report/ReportSummaryCard";

export function ReportPage() {
  const [report, setReport] = useState<Record<string, unknown>>();
  return (
    <div className="space-y-4">
      <button onClick={() => createReport().then((data) => setReport(data as Record<string, unknown>))} className="rounded-md bg-skyops px-3 py-2 text-sm text-white">
        生成报告草稿
      </button>
      <ReportSummaryCard />
      <ReportPreview report={report} />
      <ExportButtons />
    </div>
  );
}
