/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
import { Download } from "lucide-react";

export function ExportButtons() {
  return <div className="flex gap-2"><button className="flex items-center gap-2 rounded-md border border-line bg-white px-3 py-2 text-sm"><Download size={16} />PDF</button><button className="flex items-center gap-2 rounded-md border border-line bg-white px-3 py-2 text-sm"><Download size={16} />CSV</button></div>;
}
