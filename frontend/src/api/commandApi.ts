/*
 * SkyOps detailed comment: Defines a typed frontend API helper. The function wraps one backend endpoint family and keeps network calls out of dashboard components.
 */
import { apiGet, apiPost } from "./client";

export type ServiceResponse = {
  service: string;
  status: string;
  message: string;
  data: Record<string, unknown>;
};

export type IncomingCommand = {
  command_id: string;
  source: string;
  raw_text: string;
  task_type?: string;
  created_at: string;
  responses: ServiceResponse[];
};

export function getRecentCommands() {
  return apiGet<IncomingCommand[]>("/api/commands/recent");
}

export function ingestCommand(payload: string, source = "dashboard") {
  return apiPost<IncomingCommand>("/api/commands/ingest", { payload, source });
}
