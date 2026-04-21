import { useState, useCallback } from "react";
import { ChatPanel } from "./components/ChatPanel";
import { TaskBoard } from "./components/TaskBoard";
import { ModelSelector } from "./components/ModelSelector";
import { useWebSocket } from "./hooks/useWebSocket";
import type { Message } from "./components/ChatPanel";
import type { Task } from "./components/TaskBoard";
import type { AgentEvent } from "./hooks/useWebSocket";

type Model = "auto" | "ollama" | "gemini";
type Skill = "debug" | "tdd" | "refactor" | "plan" | "create" | "workspace" | "execute";

const SKILL_OPTIONS: { value: Skill; label: string }[] = [
  { value: "execute",   label: "⚡ 强制执行" },
  { value: "workspace", label: "📁 项目操作" },
  { value: "create",    label: "🏗️ 创建项目" },
  { value: "debug",     label: "🔍 调试" },
  { value: "tdd",       label: "🧪 TDD" },
  { value: "refactor",  label: "♻️ 重构" },
  { value: "plan",      label: "📋 规划" },
];

export default function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<Model>("auto");
  const [activeModel, setActiveModel] = useState<string>("");
  const [activeSkills, setActiveSkills] = useState<string[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const [workspace, setWorkspace] = useState("");
  const [selectedSkills, setSelectedSkills] = useState<Skill[]>([]);

  const toggleSkill = (skill: Skill) => {
    setSelectedSkills((prev) =>
      prev.includes(skill) ? prev.filter((s) => s !== skill) : [...prev, skill]
    );
  };

  const handleEvent = useCallback((event: AgentEvent) => {
    if (event.type === "model") {
      setActiveModel(event.model);
    } else if (event.type === "skills") {
      setActiveSkills(event.skills);
    } else if (event.type === "thinking") {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === "agent") {
          return [...prev.slice(0, -1), { ...last, thinking: event.content }];
        }
        return [...prev, { role: "agent", content: "", thinking: event.content, events: [] }];
      });
    } else if (event.type === "text") {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === "agent") {
          return [...prev.slice(0, -1), { ...last, content: last.content + event.content }];
        }
        return [...prev, { role: "agent", content: event.content, events: [] }];
      });
    } else if (event.type === "tool_start" || event.type === "tool_result" || event.type === "debug" || event.type === "warning") {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === "agent") {
          return [...prev.slice(0, -1), { ...last, events: [...(last.events ?? []), event] }];
        }
        return [...prev, { role: "agent", content: "", events: [event] }];
      });
    } else if (event.type === "aborted") {
      setIsRunning(false);
    } else if (event.type === "done") {
      setIsRunning(false);
      setActiveSkills([]);
    } else if (event.type === "error") {
      setMessages((prev) => [...prev, { role: "agent", content: `错误：${event.content}` }]);
      setIsRunning(false);
    }
  }, []);

  const { send, abort } = useWebSocket(handleEvent);

  const handleSend = async () => {
    const text = input.trim();
    if (!text || isRunning) return;

    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setInput("");
    setIsRunning(true);

    // 如果消息像是一个大目标（超过 10 字且不像问题），先拆解任务
    const looksLikeGoal = text.length > 10 && !text.endsWith("?") && !text.endsWith("？");
    if (looksLikeGoal) {
      try {
        const res = await fetch("http://localhost:8000/decompose", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ goal: text }),
        });
        const data = await res.json();
        setTasks(data.tasks);
      } catch {
        // 拆解失败不影响主流程
      }
    }

    send(text, model === "auto" ? undefined : model, workspace || undefined, selectedSkills.length ? selectedSkills : undefined);
  };

  // 任务状态随 agent 执行更新
  const updateTaskStatus = useCallback((index: number, status: Task["status"]) => {
    setTasks((prev) => prev.map((t, i) => (i === index ? { ...t, status } : t)));
  }, []);

  return (
    <div className="flex flex-col h-screen bg-gray-900 text-gray-100">
      {/* 顶栏 */}
      <header className="flex items-center justify-between px-4 py-3 border-b border-gray-700">
        <span className="font-semibold text-lg">DevAgent</span>
        <div className="flex items-center gap-3 min-w-0 overflow-x-auto">
          <input
            className="bg-gray-800 rounded px-2 py-1 text-xs text-gray-300 outline-none focus:ring-1 focus:ring-blue-500 w-64"
            placeholder="项目路径（如 /Users/me/myproject）"
            value={workspace}
            onChange={(e) => setWorkspace(e.target.value)}
          />
          <div className="flex flex-wrap gap-1">
            {SKILL_OPTIONS.map((o) => (
              <button
                key={o.value}
                onClick={() => toggleSkill(o.value)}
                className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
                  selectedSkills.includes(o.value)
                    ? "bg-indigo-600 text-white"
                    : "bg-gray-700 text-gray-300 hover:bg-gray-600"
                }`}
              >
                {o.label}
              </button>
            ))}
          </div>
          {activeSkills.length > 0 && (
            <span className="text-xs text-indigo-400 bg-gray-800 px-2 py-1 rounded">
              ⚡ {activeSkills.join(", ")}
            </span>
          )}
          {activeModel && (
            <span className="text-xs text-gray-400 bg-gray-800 px-2 py-1 rounded">
              {activeModel}
            </span>
          )}
          <ModelSelector value={model} onChange={setModel} />
        </div>
      </header>

      {/* 主体 */}
      <div className="flex flex-1 overflow-hidden">
        {/* 左：对话 */}
        <div className="flex flex-col flex-1 min-w-0 border-r border-gray-700">
          <ChatPanel messages={messages} />
          {/* 输入框 */}
          <div className="flex gap-2 p-3 border-t border-gray-700">
            <input
              className="flex-1 bg-gray-800 rounded px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-blue-500"
              placeholder="输入指令或目标，例如：帮我给项目加一个登录功能"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && handleSend()}
              disabled={isRunning}
            />
            <button
              onClick={handleSend}
              disabled={isRunning || !input.trim()}
              className="px-4 py-2 bg-blue-600 rounded text-sm font-medium disabled:opacity-50 hover:bg-blue-500 transition-colors"
            >
              {isRunning ? "运行中..." : "发送"}
            </button>
            {isRunning && (
              <button
                onClick={abort}
                className="px-4 py-2 bg-red-600 rounded text-sm font-medium hover:bg-red-500 transition-colors"
              >
                终止
              </button>
            )}
          </div>
        </div>

        {/* 右：任务看板 */}
        <div className="w-72 flex flex-col">
          <div className="px-4 py-3 border-b border-gray-700 text-sm font-medium text-gray-400">
            任务看板
          </div>
          <div className="flex-1 overflow-y-auto">
            <TaskBoard tasks={tasks} onUpdateStatus={updateTaskStatus} />
          </div>
        </div>
      </div>
    </div>
  );
}
