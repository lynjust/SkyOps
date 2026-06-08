/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
import { FindingCard } from "./FindingCard";

export function FindingList() {
  return <div className="panel p-4"><h3 className="mb-3 font-semibold">FindingList</h3><div className="space-y-2"><FindingCard type="hotspot" risk="high" /><FindingCard type="shadow_occlusion" risk="medium" /></div></div>;
}
