/*
 * SkyOps detailed comment: Defines the dashboard-first agent workspace.
 * The interaction model follows common code-agent products: a collapsible
 * history rail, a centered empty-state composer, a conversation thread, and a
 * tools drawer for route timing/debug details.
 */
import { FormEvent, useEffect, useState } from "react";
import { Bot, Boxes, ChevronsLeft, ChevronsRight, Clock3, FileJson, GitBranch, History, Loader2, Plus, Send, ShieldCheck, SlidersHorizontal, UserRound, X } from "lucide-react";
import type { DashboardSummary } from "../types";
import { streamAgentMessage } from "../api/agentApi";
import { getConversationMemory, listConversations, type ConversationHistoryItem } from "../api/conversationApi";
import { getAgentCards, getCanonicalTools, type AgentCard, type CanonicalTool } from "../api/mcpApi";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
};

type ProgressItem = {
  id: string;
  label: string;
  status: string;
};

type RouteDebug = {
  agent: string;
  source: string;
  confidence: string;
  reason: string;
  routeMs: string;
  agentMs: string;
  totalMs: string;
  llmMs: string;
};

type TaskNodeView = {
  id: string;
  agent: string;
  card: string;
  status: string;
  outputs: string;
};

type AgentResultView = {
  taskId: string;
  agent: string;
  status: string;
  approvals: string;
  blocked: boolean;
  artifacts: string;
  subagent: string;
};

type PromptChainStageView = {
  id: string;
  name: string;
  promptRef: string;
  status: string;
  gate: string;
  gateStatus: string;
  summary: string;
};

const TEXT = {
  noRoute: "\u6682\u65e0\u8def\u7531\u4fe1\u606f\u3002",
  requestFailed: "\u8bf7\u6c42\u5931\u8d25\uff0c\u8bf7\u68c0\u67e5\u540e\u7aef\u670d\u52a1\u662f\u5426\u5df2\u542f\u52a8\u3002",
  historyTitle: "\u5386\u53f2\u4efb\u52a1",
  emptyHistory: "\u8fd8\u6ca1\u6709\u5386\u53f2\u4efb\u52a1\uff0c\u53d1\u9001\u4e00\u6761\u6307\u4ee4\u540e\u4f1a\u51fa\u73b0\u5728\u8fd9\u91cc\u3002",
  inputHint: "AI Agent \u4ec5\u63d0\u4f9b\u89c4\u5212\u3001\u5206\u6790\u548c\u5efa\u8bae\uff1b\u5b89\u5168\u5173\u952e\u98de\u884c\u52a8\u4f5c\u5fc5\u987b\u4eba\u5de5\u5ba1\u6279\u3002",
  placeholder: "\u8f93\u5165\u4f60\u7684\u6d4b\u8bd5\u5185\u5bb9\uff0c\u4f8b\u5982\uff1a\u751f\u6210\u672c\u6b21\u5de1\u68c0\u62a5\u544a",
  routeDebug: "\u8def\u7531\u8c03\u8bd5",
  currentSummary: "\u5f53\u524d\u603b\u89c8",
  emptyTitle: "\u4eca\u5929\u8981\u8ba9 SkyOps \u505a\u4ec0\u4e48\uff1f",
  globalDag: "Route-specific TaskGraph Planner",
  agentCards: "Agent Cards",
  canonicalTools: "Canonical Tools",
  artifacts: "Artifacts",
  promptChain: "Prompt Chain",
};

const emptyDebug: RouteDebug = {
  agent: "-",
  source: "-",
  confidence: "-",
  reason: TEXT.noRoute,
  routeMs: "-",
  agentMs: "-",
  totalMs: "-",
  llmMs: "-",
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

function formatTimeLabel(value?: string) {
  const date = value ? new Date(value) : new Date();
  const safeDate = Number.isNaN(date.getTime()) ? new Date() : date;
  return safeDate.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
}

function nowLabel() {
  return formatTimeLabel();
}


function routeDebugFromResult(result: Record<string, unknown>): RouteDebug {
  const structured = asRecord(result.structured_result ?? result);
  const route = asRecord(structured.route ?? result.route);
  const debug = asRecord(structured.debug ?? structured.route_debug);
  const timing = asRecord(debug.timing_ms);
  return {
    agent: String(debug.routed_agent ?? route.route ?? "unknown"),
    source: String(debug.route_source ?? route.source ?? "unknown"),
    confidence: formatPercent(debug.route_confidence ?? route.confidence),
    reason: String(debug.route_reason ?? route.reason ?? "No route reason returned."),
    routeMs: formatMs(timing.agent_route),
    agentMs: formatMs(timing.routed_agent),
    totalMs: formatMs(timing.total),
    llmMs: formatMs(asRecord(debug.final_nlg).cost_ms ?? debug.llm_cost_ms),
  };
}

function titleFromMessage(content: string) {
  const normalized = content.replace(/\s+/g, " ").trim();
  return normalized.length > 40 ? `${normalized.slice(0, 40)}...` : normalized;
}
function progressItemFromEvent(event: Record<string, unknown>): ProgressItem {
  const type = String(event.type ?? "progress");
  if (type === "trace") {
    const data = asRecord(event.data);
    return {
      id: `trace_${String(event.span ?? Date.now())}`,
      label: String(event.span ?? data.agent ?? "Trace update"),
      status: String(event.status ?? "update"),
    };
  }
  if (type === "task_start" || type === "task_complete" || type === "task_failed") {
    const task = asRecord(event.task);
    return {
      id: `${type}_${String(task.id ?? Date.now())}`,
      label: String(task.description ?? task.agent ?? task.id ?? type),
      status: type === "task_start" ? "running" : type === "task_failed" ? "failed" : "complete",
    };
  }
  if (type === "task_graph_complete") {
    return { id: "task_graph_complete", label: "Task graph completed", status: "complete" };
  }
  return {
    id: `${String(event.stage ?? type)}_${String(event.status ?? "update")}`,
    label: String(event.message ?? event.stage ?? type),
    status: String(event.status ?? "update"),
  };
}

function statusClass(status: string) {
  const normalized = status.toLowerCase();
  if (normalized.includes("fail") || normalized.includes("blocked")) return "bg-rose-50 text-rose-700";
  if (normalized.includes("running")) return "bg-amber-50 text-amber-700";
  if (normalized.includes("complete") || normalized.includes("pass")) return "bg-emerald-50 text-emerald-700";
  return "bg-slate-100 text-slate-600";
}

function taskGraphNodesFromSource(result: Record<string, unknown>): unknown[] {
  const structured = asRecord(result.structured_result ?? result);
  const sources = [
    asRecord(asRecord(structured.orchestration).task_graph),
    asRecord(asRecord(result.orchestration).task_graph),
    asRecord(result.task_graph),
    asRecord(result.data),
  ];
  for (const source of sources) {
    if (Array.isArray(source.nodes)) return source.nodes;
  }
  return [];
}

function taskNodesFromResult(result: Record<string, unknown>): TaskNodeView[] {
  const nodes = taskGraphNodesFromSource(result);
  return nodes.map((value) => {
    const node = asRecord(value);
    const card = asRecord(node.agent_card);
    return {
      id: String(node.id ?? "-"),
      agent: String(node.agent ?? "-"),
      card: String(card.name ?? "-"),
      status: String(node.status ?? "pending"),
      outputs: Array.isArray(node.output_artifacts) ? node.output_artifacts.map(String).join(", ") || "-" : "-",
    };
  });
}

function updateTaskNodeStatus(nodes: TaskNodeView[], event: Record<string, unknown>): TaskNodeView[] {
  const type = String(event.type ?? "");
  if (type !== "task_start" && type !== "task_complete" && type !== "task_failed") return nodes;
  const task = asRecord(event.task);
  const taskId = String(task.id ?? "");
  if (!taskId) return nodes;
  const nextStatus = type === "task_start" ? "running" : type === "task_failed" ? "failed" : "completed";
  return nodes.map((node) => (node.id === taskId ? { ...node, status: nextStatus } : node));
}

function agentResultsFromResult(result: Record<string, unknown>): AgentResultView[] {
  const structured = asRecord(result.structured_result ?? result);
  const resultPayload = asRecord(result.result);
  const source = Array.isArray(structured._agent_results)
    ? structured._agent_results
    : Array.isArray(resultPayload._agent_results)
      ? resultPayload._agent_results
      : [];
  return source.map((value) => {
    const item = asRecord(value);
    const artifacts = asRecord(item.artifacts);
    return {
      taskId: String(item.task_id ?? "-"),
      agent: String(item.agent ?? "-"),
      status: String(item.status ?? "-"),
      approvals: Array.isArray(item.approval_ids) ? item.approval_ids.map(String).join(", ") || "-" : "-",
      blocked: item.blocked === true,
      artifacts: Object.keys(artifacts).join(", ") || "-",
      subagent: Array.isArray(artifacts._subagent_trace) ? "LLM" : "deterministic",
    };
  });
}

function promptChainStagesFromResult(result: Record<string, unknown>): PromptChainStageView[] {
  const structured = asRecord(result.structured_result ?? result);
  const chain = asRecord(structured.prompt_chain ?? result.prompt_chain ?? asRecord(result.data).prompt_chain);
  const stages = Array.isArray(chain.stages) ? chain.stages : [];
  return stages.map((value) => {
    const stage = asRecord(value);
    const gate = asRecord(stage.gate);
    return {
      id: String(stage.id ?? stage.name ?? "-"),
      name: String(stage.name ?? stage.id ?? "-"),
      promptRef: String(stage.prompt_ref ?? "-"),
      status: String(stage.status ?? "-"),
      gate: String(gate.name ?? "-"),
      gateStatus: String(gate.status ?? "-"),
      summary: String(stage.result_summary ?? gate.message ?? "-"),
    };
  });
}


export function DashboardPage({ summary, onResult }: { summary: DashboardSummary; onResult?: (result: Record<string, unknown>) => void }) {
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [routeDebug, setRouteDebug] = useState<RouteDebug>(emptyDebug);
  const [historyItems, setHistoryItems] = useState<ConversationHistoryItem[]>([]);
  const [historyOpen, setHistoryOpen] = useState(true);
  const [toolsOpen, setToolsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progressItems, setProgressItems] = useState<ProgressItem[]>([]);
  const [agentCards, setAgentCards] = useState<Record<string, AgentCard>>({});
  const [canonicalTools, setCanonicalTools] = useState<CanonicalTool[]>([]);
  const [taskNodes, setTaskNodes] = useState<TaskNodeView[]>([]);
  const [agentResults, setAgentResults] = useState<AgentResultView[]>([]);
  const [promptStages, setPromptStages] = useState<PromptChainStageView[]>([]);

  async function refreshHistory() {
    try {
      const response = await listConversations();
      setHistoryItems(response.items);
    } catch {
      setHistoryItems([]);
    }
  }

  useEffect(() => {
    refreshHistory();
    getAgentCards().then(setAgentCards).catch(() => setAgentCards({}));
    getCanonicalTools().then(setCanonicalTools).catch(() => setCanonicalTools([]));
  }, []);

  const hasThread = messages.length > 0;

  function newChat() {
    setConversationId(undefined);
    setMessages([]);
    setInput("");
    setRouteDebug(emptyDebug);
    setProgressItems([]);
    setTaskNodes([]);
    setAgentResults([]);
    setPromptStages([]);
    setToolsOpen(false);
  }

  async function openConversation(item: ConversationHistoryItem) {
    setConversationId(item.conversation_id);
    setInput("");
      setRouteDebug(emptyDebug);
      setProgressItems([]);
      setTaskNodes([]);
      setAgentResults([]);
      setPromptStages([]);
    try {
      const memory = await getConversationMemory(item.conversation_id);
      setMessages(
        memory.short_term
          .filter((turn) => turn.role === "user" || turn.role === "assistant")
          .map((turn, index) => ({
            id: `${item.conversation_id}_${index}_${turn.role}`,
            role: turn.role as "user" | "assistant",
            content: turn.content,
            createdAt: formatTimeLabel(turn.created_at),
          })),
      );
    } catch {
      setMessages([{ id: `assistant_history_error_${Date.now()}`, role: "assistant", content: TEXT.requestFailed, createdAt: nowLabel() }]);
    }
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const content = input.trim();
    if (!content || busy) return;

    const sentAt = nowLabel();
    const assistantId = `assistant_${Date.now()}`;
    setMessages((items) => [
      ...items,
      { id: `user_${Date.now()}`, role: "user", content, createdAt: sentAt },
      { id: assistantId, role: "assistant", content: "", createdAt: nowLabel() },
    ]);
    if (!conversationId) {
      const timestamp = new Date().toISOString();
      const pendingHistoryItem: ConversationHistoryItem = {
        conversation_id: "pending",
        title: titleFromMessage(content),
        active_route: null,
        active_intent: null,
        turn_count: 1,
        last_message: content,
        created_at: timestamp,
        updated_at: timestamp,
      };
      setHistoryItems((items) => [pendingHistoryItem, ...items.filter((item) => item.conversation_id !== "pending")]);
    }
    setInput("");
    setProgressItems([]);
    setBusy(true);

    try {
      let finalResult: Record<string, unknown> | undefined;
      await streamAgentMessage(content, conversationId, {
        onMeta: (event) => {
          const nextConversationId = String(event.conversation_id ?? "");
          if (nextConversationId) setConversationId(nextConversationId);
          setRouteDebug(routeDebugFromResult(event));
          setTaskNodes(taskNodesFromResult(event));
          setAgentResults(agentResultsFromResult(event));
          setPromptStages(promptChainStagesFromResult(event));
        },
        onProgress: (event) => {
          const item = progressItemFromEvent(event);
          setProgressItems((items) => [...items.filter((existing) => existing.id !== item.id), item].slice(-8));
          const nextNodes = taskNodesFromResult(event);
          if (nextNodes.length) {
            setTaskNodes(nextNodes);
          } else {
            setTaskNodes((nodes) => updateTaskNodeStatus(nodes, event));
          }
          const nextStages = promptChainStagesFromResult(event);
          if (nextStages.length) setPromptStages(nextStages);
        },
        onToken: (token) => {
          setMessages((items) => items.map((item) => (item.id === assistantId ? { ...item, content: item.content + token } : item)));
        },
        onDone: (event) => {
          finalResult = event;
          const nextConversationId = String(event.conversation_id ?? "");
          if (nextConversationId) setConversationId(nextConversationId);
          const finalMessage = String(event.message ?? "");
          if (finalMessage) {
            setMessages((items) => items.map((item) => (item.id === assistantId ? { ...item, content: finalMessage } : item)));
          }
          setRouteDebug(routeDebugFromResult(event));
          setTaskNodes(taskNodesFromResult(event));
          setAgentResults(agentResultsFromResult(event));
          setPromptStages(promptChainStagesFromResult(event));
        },
      });
      await refreshHistory();
      if (finalResult) onResult?.(finalResult);
    } catch (error) {
      setMessages((items) => items.map((item) => (item.id === assistantId ? { ...item, content: TEXT.requestFailed } : item)));
    } finally {
      setBusy(false);
    }
  }

  const composer = (
    <form onSubmit={submit} className={hasThread ? "border-t border-line bg-white p-4" : "w-full px-5"}>
      <div className="mx-auto max-w-3xl">
        <div className="mb-2 flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-[#744210]"><ShieldCheck size={14} />{TEXT.inputHint}</div>
        <div className="flex gap-2 rounded-lg border border-line bg-white p-2 shadow-sm">
          <textarea value={input} onChange={(event) => setInput(event.target.value)} className="h-20 min-w-0 flex-1 resize-none border-0 p-2 text-sm outline-none" placeholder={TEXT.placeholder} />
          <div className="flex flex-col gap-2">
            <button type="button" onClick={() => setToolsOpen((value) => !value)} className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-md border ${toolsOpen ? "border-skyops bg-skyops/10 text-skyops" : "border-line text-slate-600 hover:bg-slate-50"}`} title="Tools"><SlidersHorizontal size={16} /></button>
            <button type="submit" disabled={busy || !input.trim()} className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-skyops text-white disabled:opacity-50"><Send size={16} /></button>
          </div>
        </div>
      </div>
    </form>
  );

  return (
    <div className="h-[calc(100vh-150px)] min-h-0 overflow-hidden rounded-lg border border-line bg-[#f8fafc]">
      <div className={`grid h-full ${historyOpen ? "grid-cols-[280px_minmax(0,1fr)]" : "grid-cols-[56px_minmax(0,1fr)]"}`}>
        <aside className="border-r border-line bg-white p-3">
          {historyOpen ? (
            <>
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <div className="text-sm font-semibold">{TEXT.historyTitle}</div>
                  <div className="text-xs text-slate-500">Agent task history</div>
                </div>
                <div className="flex gap-1">
                  <button onClick={newChat} className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-slate-600 hover:bg-slate-50" title="New chat"><Plus size={16} /></button>
                  <button onClick={() => setHistoryOpen(false)} className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-slate-600 hover:bg-slate-50" title="Collapse history"><ChevronsLeft size={16} /></button>
                </div>
              </div>
              <div className="space-y-2 overflow-auto pr-1">
                {historyItems.length ? historyItems.map((item) => (
                  <button key={item.conversation_id} onClick={() => item.conversation_id !== "pending" && openConversation(item)} className={`w-full rounded-md border bg-white p-3 text-left hover:border-skyops/60 hover:bg-slate-50 ${item.conversation_id === conversationId ? "border-skyops/70" : "border-line"}`}>
                    <div className="line-clamp-2 text-sm font-medium text-slate-900">{item.title}</div>
                    <div className="mt-2 flex items-center justify-between text-xs text-slate-500"><span>{item.active_route ?? "unknown"}</span><span>{item.turn_count} turns</span></div>
                    <div className="mt-1 flex items-center gap-1 text-xs text-slate-400"><Clock3 size={12} />{new Date(item.updated_at).toLocaleString("zh-CN")}</div>
                  </button>
                )) : <div className="rounded-md border border-dashed border-line p-4 text-sm text-slate-500">{TEXT.emptyHistory}</div>}
              </div>
            </>
          ) : (
            <div className="flex flex-col items-center gap-2">
              <button onClick={() => setHistoryOpen(true)} className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-slate-600 hover:bg-slate-50" title="Open history"><ChevronsRight size={16} /></button>
              <button onClick={newChat} className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-slate-600 hover:bg-slate-50" title="New chat"><Plus size={16} /></button>
              <History size={16} className="mt-2 text-slate-400" />
            </div>
          )}
        </aside>

        <section className="relative flex min-h-0 min-w-0 flex-col bg-[#f8fafc]">
          <header className="border-b border-line bg-white px-5 py-4">
            <div className="flex items-center justify-between">
              <h1 className="max-w-[65%] truncate text-lg font-semibold">{messages.find((item) => item.role === "user")?.content ? titleFromMessage(messages.find((item) => item.role === "user")?.content ?? "") : "SkyOps Agent Workspace"}</h1>
              <div className="rounded-md border border-line px-3 py-2 text-xs text-slate-600">{conversationId ? `Conversation ${conversationId.slice(0, 8)}` : "New conversation"}</div>
            </div>
          </header>

          {hasThread ? (
            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4">
              <div className="mx-auto max-w-3xl space-y-4">
                {messages.map((item) => (
                  <div key={item.id} className={`flex gap-3 ${item.role === "user" ? "justify-end" : "justify-start"}`}>
                    {item.role === "assistant" ? <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-skyops text-white"><Bot size={16} /></div> : null}
                    <div className={`max-w-[78%] rounded-lg border px-4 py-3 text-sm leading-6 ${item.role === "user" ? "border-skyops bg-skyops text-white" : "border-line bg-white text-slate-800"}`}>
                      <div>{item.content}</div>
                      <div className={`mt-2 text-[11px] ${item.role === "user" ? "text-white/70" : "text-slate-400"}`}>{item.createdAt}</div>
                    </div>
                    {item.role === "user" ? <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-200 text-slate-700"><UserRound size={16} /></div> : null}
                  </div>
                ))}
                {busy ? (
                  <div className="rounded-lg border border-line bg-white p-3 text-sm text-slate-700 shadow-sm">
                    <div className="mb-2 flex items-center justify-between gap-3">
                      <div className="flex min-w-0 items-center gap-2 font-medium text-slate-900">
                        <Loader2 size={16} className="shrink-0 animate-spin text-skyops" />
                        <span className="truncate">{progressItems.at(-1)?.label ?? "Preparing agent workflow"}</span>
                      </div>
                      <span className={`shrink-0 rounded px-2 py-1 text-[11px] font-medium uppercase ${statusClass(progressItems.at(-1)?.status ?? "running")}`}>{progressItems.at(-1)?.status ?? "running"}</span>
                    </div>
                    <div className="space-y-1.5 text-xs">
                      {(progressItems.length ? progressItems.slice(-7) : [{ id: "starting", label: "Starting request", status: "running" }]).map((item, index, items) => (
                        <div key={item.id} className="grid grid-cols-[18px_minmax(0,1fr)_auto] items-center gap-2 rounded-md bg-slate-50 px-2 py-1.5">
                          <span className={`h-2 w-2 rounded-full ${index === items.length - 1 ? "bg-skyops" : "bg-slate-300"}`} />
                          <span className="truncate">{item.label}</span>
                          <span className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${statusClass(item.status)}`}>{item.status}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          ) : (
            <div className="flex flex-1 items-center justify-center pb-16">
              <div className="w-full max-w-3xl px-5">
                <h2 className="mb-5 text-center text-2xl font-semibold text-slate-900">{TEXT.emptyTitle}</h2>
                {composer}
              </div>
            </div>
          )}

          {toolsOpen ? (
            <div className={`${hasThread ? "bottom-32" : "bottom-40"} absolute right-5 z-10 max-h-[72vh] w-[420px] overflow-auto rounded-lg border border-line bg-white p-4 shadow-xl`}>
              <div className="mb-3 flex items-center justify-between"><div><div className="text-sm font-semibold">{TEXT.routeDebug}</div><div className="text-xs text-slate-500">Agent cards, TaskGraph, tools, artifacts</div></div><button onClick={() => setToolsOpen(false)} className="rounded-md p-1 text-slate-500 hover:bg-slate-100"><X size={16} /></button></div>
              <div className="space-y-3 text-sm">
                {progressItems.length ? <div className="rounded-md border border-line p-3"><div className="mb-2 text-xs text-slate-500">Progress Events</div><div className="space-y-2 text-xs text-slate-600">{progressItems.map((item) => (<div key={item.id} className="flex justify-between gap-3"><span className="truncate">{item.label}</span><span className="shrink-0 uppercase text-slate-400">{item.status}</span></div>))}</div></div> : null}
                <div className="rounded-md border border-line p-3"><div className="text-xs text-slate-500">Routed Agent</div><div className="mt-1 break-words font-semibold text-slate-900">{routeDebug.agent}</div></div>
                <div className="grid grid-cols-2 gap-2"><div className="rounded-md border border-line p-3"><div className="text-xs text-slate-500">Source</div><div className="mt-1 font-medium">{routeDebug.source}</div></div><div className="rounded-md border border-line p-3"><div className="text-xs text-slate-500">Confidence</div><div className="mt-1 font-medium">{routeDebug.confidence}</div></div></div>
                <div className="rounded-md border border-line p-3">
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-900"><GitBranch size={14} />{TEXT.promptChain}</div>
                  {promptStages.length ? (
                    <div className="space-y-2 text-xs text-slate-600">
                      {promptStages.map((stage) => (
                        <div key={stage.id} className="rounded-md bg-slate-50 p-2">
                          <div className="flex justify-between gap-3"><span className="font-medium text-slate-900">{stage.name}</span><span className="uppercase text-slate-400">{stage.status}</span></div>
                          <div className="mt-1 grid grid-cols-2 gap-2"><span>{stage.promptRef}</span><span>Gate: {stage.gateStatus}</span></div>
                          <div className="mt-1 truncate">{stage.summary}</div>
                        </div>
                      ))}
                    </div>
                  ) : <div className="text-xs text-slate-500">No prompt chain yet.</div>}
                </div>
                <div className="rounded-md border border-line p-3">
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-900"><GitBranch size={14} />{TEXT.globalDag}</div>
                  {taskNodes.length ? (
                    <div className="space-y-2 text-xs text-slate-600">
                      {taskNodes.map((node) => (
                        <div key={node.id} className="rounded-md bg-slate-50 p-2">
                          <div className="flex justify-between gap-3"><span className="font-medium text-slate-900">{node.id}</span><span className="uppercase text-slate-400">{node.status}</span></div>
                          <div className="mt-1 grid grid-cols-2 gap-2"><span>Route: {node.agent}</span><span>Card: {node.card}</span></div>
                          <div className="mt-1 truncate">Outputs: {node.outputs}</div>
                        </div>
                      ))}
                    </div>
                  ) : <div className="text-xs text-slate-500">No DAG yet.</div>}
                </div>
                <div className="rounded-md border border-line p-3">
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-900"><FileJson size={14} />{TEXT.artifacts}</div>
                  {agentResults.length ? (
                    <div className="space-y-2 text-xs text-slate-600">
                      {agentResults.map((item) => (
                        <div key={`${item.taskId}_${item.agent}`} className={`rounded-md p-2 ${item.blocked ? "bg-rose-50 text-rose-800" : "bg-slate-50"}`}>
                          <div className="flex justify-between gap-3"><span className="font-medium text-slate-900">{item.agent}</span><span className="uppercase text-slate-400">{item.status}</span></div>
                          <div className="mt-1">Artifacts: {item.artifacts}</div>
                          <div className="mt-1">Approvals: {item.approvals}</div>
                          <div className="mt-1">Runner: {item.subagent}</div>
                        </div>
                      ))}
                    </div>
                  ) : <div className="text-xs text-slate-500">No artifacts yet.</div>}
                </div>
                <div className="rounded-md border border-line p-3">
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-900"><Boxes size={14} />{TEXT.agentCards}</div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    {Object.values(agentCards).slice(0, 6).map((card) => (
                      <div key={card.name} className="rounded-md bg-slate-50 p-2">
                        <div className="font-medium text-slate-900">{card.name}</div>
                        <div className="mt-1 text-slate-500">{card.max_permission_level}</div>
                        <div className="mt-1 text-slate-500">{card.tool_manifest?.canonical_tools?.length ?? 0} canonical tools</div>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="rounded-md border border-line p-3">
                  <div className="mb-2 text-xs font-medium text-slate-900">{TEXT.canonicalTools}</div>
                  <div className="grid grid-cols-2 gap-2 text-xs text-slate-600">
                    <div>Total: <span className="font-medium text-slate-900">{canonicalTools.length}</span></div>
                    <div>Approval: <span className="font-medium text-slate-900">{canonicalTools.filter((tool) => tool.execution_mode === "approval_required").length}</span></div>
                    <div>Mock: <span className="font-medium text-slate-900">{canonicalTools.filter((tool) => tool.execution_mode === "mock_execute").length}</span></div>
                    <div>Blocked: <span className="font-medium text-slate-900">{canonicalTools.filter((tool) => tool.execution_mode === "blocked").length}</span></div>
                  </div>
                </div>
                <div className="rounded-md border border-line p-3"><div className="mb-2 text-xs text-slate-500">Stage Latency</div><div className="space-y-2 text-xs text-slate-600"><div className="flex justify-between"><span>Route</span><span className="font-medium text-slate-900">{routeDebug.routeMs}</span></div><div className="flex justify-between"><span>Agent</span><span className="font-medium text-slate-900">{routeDebug.agentMs}</span></div><div className="flex justify-between"><span>LLM</span><span className="font-medium text-slate-900">{routeDebug.llmMs}</span></div><div className="flex justify-between border-t border-line pt-2"><span>Total</span><span className="font-medium text-slate-900">{routeDebug.totalMs}</span></div></div></div>
                <div className="rounded-md border border-line p-3"><div className="mb-1 text-xs text-slate-500">Reason</div><p className="text-xs leading-5 text-slate-600">{routeDebug.reason}</p></div>
                <div className="rounded-md border border-line p-3 text-xs text-slate-600"><div className="mb-2 flex items-center gap-2 font-medium text-slate-900"><History size={14} />{TEXT.currentSummary}</div><div className="grid grid-cols-2 gap-2"><div>Active: <span className="font-medium">{summary.active_missions}</span></div><div>Drones: <span className="font-medium">{summary.online_drones}</span></div><div>Approvals: <span className="font-medium">{summary.pending_approvals}</span></div><div>Alerts: <span className="font-medium">{summary.high_risk_alerts}</span></div></div></div>
              </div>
            </div>
          ) : null}

          {hasThread ? composer : null}
        </section>
      </div>
    </div>
  );
}
