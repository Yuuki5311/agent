import { useEffect, useRef, useCallback } from "react";

export type AgentEvent =
  | { type: "text"; content: string }
  | { type: "thinking"; content: string }
  | { type: "tool_start"; name: string; input: Record<string, unknown> }
  | { type: "tool_result"; name: string; result: string }
  | { type: "model"; model: string }
  | { type: "skills"; skills: string[] }
  | { type: "aborted" }
  | { type: "done" }
  | { type: "error"; content: string }
  | { type: "debug"; content: string }
  | { type: "warning"; content: string };

const MAX_RETRIES = 10;
const BASE_DELAY = 1000;

export function useWebSocket(onEvent: (event: AgentEvent) => void) {
  const ws = useRef<WebSocket | null>(null);
  const onEventRef = useRef(onEvent);
  const retryCount = useRef(0);
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const workspaceRef = useRef<string | undefined>(undefined);
  onEventRef.current = onEvent;

  const connect = useCallback(() => {
    const socket = new WebSocket("ws://localhost:8000/ws");

    socket.onopen = () => {
      ws.current = socket;
      retryCount.current = 0;
      // 重连后自动恢复 workspace
      if (workspaceRef.current) {
        socket.send(JSON.stringify({ type: "sync_workspace", workspace: workspaceRef.current }));
      }
    };

    socket.onmessage = (e) => {
      const event: AgentEvent = JSON.parse(e.data);
      onEventRef.current(event);
    };

    socket.onerror = () => {
      onEventRef.current({ type: "error", content: "WebSocket 连接出错，正在重连..." });
    };

    socket.onclose = () => {
      ws.current = null;
      if (retryCount.current >= MAX_RETRIES) {
        onEventRef.current({ type: "error", content: "无法连接到后端服务，请检查服务是否启动" });
        return;
      }
      // 指数退避：1s, 2s, 4s, 8s ... 最大 30s
      const delay = Math.min(BASE_DELAY * Math.pow(2, retryCount.current), 30000);
      retryCount.current += 1;
      retryTimer.current = setTimeout(connect, delay);
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (retryTimer.current) clearTimeout(retryTimer.current);
      ws.current?.close();
    };
  }, [connect]);

  const send = useCallback((message: string, model?: string, workspace?: string, skills?: string[]) => {
    if (workspace) workspaceRef.current = workspace;
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ message, model, workspace, skills }));
    }
  }, []);

  const abort = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ type: "abort" }));
    }
  }, []);

  return { send, abort };
}