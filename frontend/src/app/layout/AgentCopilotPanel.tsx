/*
 * SkyOps detailed comment: Defines the right-side Copilot panel.
 * The panel keeps a conversation_id after the first turn so the backend can
 * maintain Redis/in-memory hierarchical memory across multi-turn dialogue.
 * It also displays route-debug telemetry so operators can test which specialist
 * agent handled an input and how long each orchestration stage took.
 */
import { useState } from "react";
import { Boxes, Gauge, GitBranch, Send, ShieldCheck } from "lucide-react";
import { sendAgentMessage } from "../../api/agentApi";
import type { PageKey } from "../../types";

type RouteDebugState = {
  routedAgent: string;
  source: string;
  confidence: string;
  reason: string;
  llmRoute: string;
  llmCost: string;
  routeCost: string;
  agentCost: string;
  memoryCost: string;
  totalCost: string;
};

const emptyRouteDebug: RouteDebugState = {
  routedAgent: "unknown",
  source: "unknown",
  confidence: "-",
  reason: "No route decision yet.",
  llmRoute: "-",
  llmCost: "-",
  routeCost: "-",
  agentCost: "-",
  memoryCost: "-",
  totalCost: "-",
};

function asRecord(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return {};
}

function formatMs(value: unknown) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric.toFixed(2)} ms` : "-";
}

function formatPercent(value: unknown) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${(numeric * 100).toFixed(1)}%` : "-";
}

export function AgentCopilotPanel({ onNavigate, onResult }: { onNavigate: (page: PageKey) => void; onResult: (result: Record<string, unknown>) => void }) {
  const [message, setMessage] = useState("Inspect Area A solar panels tomorrow at 09:00, focus on hotspots and occlusion, altitude 80m.");
  const [reply, setReply] = useState("Waiting for an operator request.");
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [memoryHint, setMemoryHint] = useState("No conversation memory yet.");
  const [routeDebug, setRouteDebug] = useState<RouteDebugState>(emptyRouteDebug);
  const [dagSummary, setDagSummary] = useState("No route-specific TaskGraph planned yet.");
  const [artifactSummary, setArtifactSummary] = useState("No artifacts yet.");
  const [promptChainSummary, setPromptChainSummary] = useState("No prompt chain yet.");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    try {
      const result = (await sendAgentMessage(message, conversationId)) as Record<string, unknown>;
      setReply(String(result.message ?? "Recommendation generated."));

      const nextConversationId = String(result.conversation_id ?? "");
      if (nextConversationId) setConversationId(nextConversationId);

      const structured = asRecord(result.structured_result);
      const route = asRecord(structured.route);
      const debug = asRecord(structured.debug ?? structured.route_debug);
      const timing = asRecord(debug.timing_ms);
      const memory = asRecord(structured.memory);
      const working = asRecord(memory.working_memory);
      const orchestration = asRecord(structured.orchestration);
      const taskGraph = asRecord(orchestration.task_graph);
      const nodes = Array.isArray(taskGraph.nodes) ? taskGraph.nodes.map(asRecord) : [];
      const agentResults = Array.isArray(structured._agent_results) ? structured._agent_results.map(asRecord) : [];
      const promptChain = asRecord(structured.prompt_chain);
      const promptStages = Array.isArray(promptChain.stages) ? promptChain.stages.map(asRecord) : [];
      setMemoryHint(`Route: ${String(route.route ?? "unknown")} | Working route: ${String(working.active_route ?? "none")}`);
      setPromptChainSummary(
        promptStages.length
          ? promptStages.map((stage) => {
            const gate = asRecord(stage.gate);
            return `${String(stage.id ?? stage.name)}:${String(gate.status ?? stage.status ?? "-")}`;
          }).join(" -> ")
          : "No prompt chain yet.",
      );
      setDagSummary(nodes.length ? nodes.map((node) => `${String(asRecord(node.agent_card).name ?? node.agent)}:${String(node.id)}:${String(node.status ?? "pending")}`).join(" -> ") : "No route-specific TaskGraph planned yet.");
      setArtifactSummary(
        agentResults.length
          ? agentResults.map((item) => {
            const approvals = Array.isArray(item.approval_ids) ? item.approval_ids.length : 0;
            const blocked = item.blocked === true ? " blocked" : "";
            return `${String(item.agent)}:${Object.keys(asRecord(item.artifacts)).join(",") || "-"}${approvals ? ` approvals=${approvals}` : ""}${blocked}`;
          }).join(" | ")
          : "No artifacts yet.",
      );
      setRouteDebug({
        routedAgent: String(debug.routed_agent ?? route.route ?? "unknown"),
        source: String(debug.route_source ?? route.source ?? "unknown"),
        confidence: formatPercent(debug.route_confidence ?? route.confidence),
        reason: String(debug.route_reason ?? route.reason ?? "No route reason returned."),
        llmRoute: String(debug.llm_route ?? route.llm_route ?? "-"),
        llmCost: formatMs(debug.llm_cost_ms),
        routeCost: formatMs(timing.agent_route),
        agentCost: formatMs(timing.routed_agent),
        memoryCost: formatMs(timing.memory_load),
        totalCost: formatMs(timing.total),
      });

      onResult(result);
      onNavigate("mission-create");
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="panel sticky top-20 h-[calc(100vh-96px)] overflow-auto p-4">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-base font-semibold">Agent Copilot</h2>
        <ShieldCheck className="text-skyops" size={20} />
      </div>
      <textarea value={message} onChange={(event) => setMessage(event.target.value)} className="h-28 w-full resize-none rounded-md border border-line p-3 text-sm" />
      <button onClick={submit} disabled={busy} className="mt-3 flex w-full items-center justify-center gap-2 rounded-md bg-skyops px-3 py-2 text-sm font-medium text-white disabled:opacity-60">
        <Send size={16} />
        {busy ? "Generating" : "Generate Mission Plan"}
      </button>
      <div className="mt-5 space-y-3">
        <div className="rounded-md border border-line p-3">
          <div className="mb-1 text-xs font-semibold uppercase text-slate-500">Agent Response</div>
          <p className="text-sm leading-6">{reply}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase text-slate-500">Route Debug</div>
            <Gauge size={16} className="text-slate-500" />
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs text-slate-600">
            <div>
              <div className="font-medium text-slate-500">Agent</div>
              <div className="break-words text-slate-900">{routeDebug.routedAgent}</div>
            </div>
            <div>
              <div className="font-medium text-slate-500">Source</div>
              <div className="text-slate-900">{routeDebug.source}</div>
            </div>
            <div>
              <div className="font-medium text-slate-500">Confidence</div>
              <div className="text-slate-900">{routeDebug.confidence}</div>
            </div>
            <div>
              <div className="font-medium text-slate-500">LLM route</div>
              <div className="break-words text-slate-900">{routeDebug.llmRoute}</div>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-600">
            <div>Route: <span className="font-medium text-slate-900">{routeDebug.routeCost}</span></div>
            <div>Agent: <span className="font-medium text-slate-900">{routeDebug.agentCost}</span></div>
            <div>Memory: <span className="font-medium text-slate-900">{routeDebug.memoryCost}</span></div>
            <div>Total: <span className="font-medium text-slate-900">{routeDebug.totalCost}</span></div>
            <div className="col-span-2">LLM: <span className="font-medium text-slate-900">{routeDebug.llmCost}</span></div>
          </div>
          <p className="mt-3 text-xs leading-5 text-slate-600">{routeDebug.reason}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-1 text-xs font-semibold uppercase text-slate-500">Conversation Memory</div>
          <p className="text-xs leading-5 text-slate-600">{conversationId ? `ID: ${conversationId}` : "New conversation"}</p>
          <p className="text-xs leading-5 text-slate-600">{memoryHint}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase text-slate-500">Prompt Chain</div>
            <GitBranch size={16} className="text-slate-500" />
          </div>
          <p className="text-xs leading-5 text-slate-600">{promptChainSummary}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase text-slate-500">Route-specific TaskGraph Planner</div>
            <GitBranch size={16} className="text-slate-500" />
          </div>
          <p className="text-xs leading-5 text-slate-600">{dagSummary}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase text-slate-500">Agent Artifacts</div>
            <Boxes size={16} className="text-slate-500" />
          </div>
          <p className="text-xs leading-5 text-slate-600">{artifactSummary}</p>
        </div>
        <div className="rounded-md border border-line p-3">
          <div className="mb-2 text-xs font-semibold uppercase text-slate-500">Recommended Actions</div>
          <div className="text-sm">Generate a route draft, run preflight checks, and create approval requests.</div>
        </div>
        <div className="rounded-md border border-warning bg-amber-50 p-3 text-sm text-[#744210]">Safety-critical actions must be confirmed by authorized personnel.</div>
      </div>
    </aside>
  );
}
