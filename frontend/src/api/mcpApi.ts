/*
 * SkyOps detailed comment: Frontend helpers for architecture/tool metadata
 * exposed by the backend MCP and agent-card endpoints.
 */
import { apiGet } from "./client";

export type AgentCard = {
  name: string;
  title: string;
  description: string;
  max_permission_level: string;
  skills: string[];
  tool_manifest?: {
    canonical_tools?: Array<Record<string, unknown>>;
    function_tools?: Array<Record<string, unknown>>;
    mcp_tools?: Array<Record<string, unknown>>;
  };
};

export type CanonicalTool = {
  name: string;
  description: string;
  agent_groups: string[];
  permission_level: string;
  execution_mode: string;
  function_tool?: string | null;
  mcp_tool?: string | null;
  slots: string[];
};

export function getAgentCards() {
  return apiGet<Record<string, AgentCard>>("/api/mcp/agent-cards");
}

export function getCanonicalTools() {
  return apiGet<CanonicalTool[]>("/api/mcp/canonical-tools");
}
