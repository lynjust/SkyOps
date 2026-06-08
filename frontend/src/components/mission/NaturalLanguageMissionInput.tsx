/*
 * SkyOps detailed comment: Captures a natural-language mission request and
 * passes it to the backend mission-planning flow. The component collects intent,
 * site, and mission type but does not execute flight actions.
 * 中文说明：任务输入保留中文，贴近无人机地面站操作员的真实使用方式。
 */
import { useState } from "react";
import { Wand2 } from "lucide-react";

export function NaturalLanguageMissionInput({ onSubmit }: { onSubmit: (value: string) => void }) {
  const [value, setValue] = useState("明天上午9点巡检A区光伏板，重点检查热斑和遮挡，飞行高度80米。");
  return (
    <div className="panel p-4">
      <h3 className="mb-3 font-semibold">Natural Language Mission Input</h3>
      <textarea className="h-24 w-full resize-none rounded-md border border-line p-3 text-sm" value={value} onChange={(event) => setValue(event.target.value)} />
      <div className="mt-3 flex items-center gap-3">
        <select className="rounded-md border border-line px-3 py-2 text-sm"><option>A区光伏场站</option><option>B区线路走廊</option></select>
        <select className="rounded-md border border-line px-3 py-2 text-sm"><option>光伏巡检</option><option>应急复核</option></select>
        <button onClick={() => onSubmit(value)} className="flex items-center gap-2 rounded-md bg-skyops px-3 py-2 text-sm font-medium text-white"><Wand2 size={16} />生成规划</button>
      </div>
    </div>
  );
}