/*
 * SkyOps detailed comment: Defines the dashboard widget that shows external
 * HTTP/UDP commands entering the system. Operators can see how each command is
 * handled by NLU, rejection, intent recognition, chat-window routing, and the
 * dashboard notification service.
 * 中文说明：这里保留中文指令示例，因为实际 MCP tools 和 skills 大多会使用中文任务语义。
 */
import { useEffect, useState } from "react";
import { Radio, Send } from "lucide-react";
import { getRecentCommands, ingestCommand, type IncomingCommand } from "../../api/commandApi";

export function IncomingCommandPanel() {
  const [commands, setCommands] = useState<IncomingCommand[]>([]);
  const [payload, setPayload] = useState("开始识别A区光伏板热斑，并创建巡检任务");

  async function refresh() {
    // English note: the UI reads the backend command trace instead of inventing local-only state.
    setCommands(await getRecentCommands());
  }

  async function submit() {
    // English note: this HTTP path simulates a UDP packet, making the workflow easy to inspect from the dashboard.
    const command = await ingestCommand(payload);
    setCommands((items) => [command, ...items.filter((item) => item.command_id !== command.command_id)]);
  }

  useEffect(() => {
    refresh().catch(() => setCommands([]));
  }, []);

  const latest = commands[0];

  return (
    <div className="panel p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="font-semibold">Incoming Commands / UDP 指令</h3>
        <Radio size={18} className="text-skyops" />
      </div>
      <div className="flex gap-2">
        <input value={payload} onChange={(event) => setPayload(event.target.value)} className="min-w-0 flex-1 rounded-md border border-line px-3 py-2 text-sm" />
        <button onClick={submit} className="flex items-center gap-2 rounded-md bg-skyops px-3 py-2 text-sm text-white">
          <Send size={15} />
          模拟进入
        </button>
      </div>
      {latest ? (
        <div className="mt-4 space-y-3">
          <div className="rounded-md border border-line p-3 text-sm">
            <div className="text-xs text-slate-500">
              {latest.source} / {latest.command_id} / {latest.task_type}
            </div>
            <div className="mt-1 font-medium">{latest.raw_text}</div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            {latest.responses.map((response) => (
              <div key={response.service} className="rounded-md border border-line p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <strong>{response.service}</strong>
                  <span className="text-xs text-slate-500">{response.status}</span>
                </div>
                <p className="mt-1 text-slate-600">{response.message}</p>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <p className="mt-3 text-sm text-slate-500">暂无外部指令。UDP 默认监听 127.0.0.1:9050。</p>
      )}
    </div>
  );
}