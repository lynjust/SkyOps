/*
 * SkyOps detailed comment: Defines a reusable dashboard widget. The component focuses on scan-friendly operational information rather than marketing or chat-first presentation.
 */
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const data = [
  { name: "规划", count: 3 },
  { name: "飞行", count: 2 },
  { name: "分析", count: 4 },
  { name: "完成", count: 7 },
];

export function MissionStatusChart() {
  return (
    <div className="panel h-72 p-4">
      <h3 className="mb-3 font-semibold">Mission Status Chart</h3>
      <ResponsiveContainer width="100%" height="85%">
        <BarChart data={data}>
          <XAxis dataKey="name" />
          <YAxis allowDecimals={false} />
          <Tooltip />
          <Bar dataKey="count" fill="#246B5F" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
