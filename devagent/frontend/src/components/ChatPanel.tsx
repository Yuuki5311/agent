import { useEffect, useRef, useState } from "react";
import type { AgentEvent } from "../hooks/useWebSocket";

export interface Message {
  role: "user" | "agent";
  content: string;
  thinking?: string;
  events?: AgentEvent[];
}

interface Props {
  messages: Message[];
}

export function ChatPanel({ messages }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
      {messages.map((msg, i) => (
        <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
          <div
            className={`max-w-[80%] rounded-lg px-4 py-2 text-sm whitespace-pre-wrap ${
              msg.role === "user"
                ? "bg-blue-600 text-white"
                : "bg-gray-700 text-gray-100"
            }`}
          >
            {msg.thinking && (
              <ThinkingBlock thinking={msg.thinking} done={!!msg.content || !!(msg.events?.length)} />
            )}
            {msg.content}
            {msg.events && msg.events.length > 0 && (
              <div className="mt-2 space-y-1 border-t border-gray-600 pt-2">
                {msg.events.map((ev, j) => (
                  <ToolEventLine key={j} event={ev} />
                ))}
              </div>
            )}
          </div>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}

function ThinkingBlock({ thinking, done }: { thinking: string; done: boolean }) {
  const [expanded, setExpanded] = useState(false);

  // 正在思考时自动展开，完成后自动折叠
  useEffect(() => {
    if (!done) setExpanded(true);
    else setExpanded(false);
  }, [done]);

  return (
    <div className="mb-2 rounded border border-gray-600 bg-gray-800 text-xs">
      <button
        className="flex w-full items-center gap-2 px-3 py-2 text-left text-gray-400 hover:text-gray-200 transition-colors"
        onClick={() => setExpanded((v) => !v)}
      >
        <span className={`transition-transform ${expanded ? "rotate-90" : ""}`}>▶</span>
        {!done ? (
          <span className="flex items-center gap-1 text-yellow-400">
            <span className="animate-pulse">●</span> 思考中...
          </span>
        ) : (
          <span>查看思考过程</span>
        )}
      </button>
      {expanded && (
        <div className="border-t border-gray-600 px-3 py-2 text-gray-400 whitespace-pre-wrap leading-relaxed max-h-64 overflow-y-auto">
          {thinking}
        </div>
      )}
    </div>
  );
}

function ToolEventLine({ event }: { event: AgentEvent }) {
  if (event.type === "tool_start") {
    return (
      <div className="text-xs text-yellow-400">
        ▶ {event.name}({JSON.stringify(event.input)})
      </div>
    );
  }
  if (event.type === "tool_result") {
    const preview = event.result.length > 100 ? event.result.slice(0, 100) + "..." : event.result;
    return <div className="text-xs text-green-400">✓ {preview}</div>;
  }
  if (event.type === "error") {
    return <div className="text-xs text-red-400">✗ {event.content}</div>;
  }
  if (event.type === "debug") {
    return <div className="text-xs text-gray-500">🔍 {event.content}</div>;
  }
  if (event.type === "warning") {
    return <div className="text-xs text-orange-400">⚠️ {event.content}</div>;
  }
  return null;
}
