import json
import uuid
import asyncio
import sqlite3
import os
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from agent.loop import agent_loop
from agent.task_manager import decompose_goal

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# SQLite 持久化任务表
_DB_PATH = os.path.join(os.path.dirname(__file__), "tasks.db")


def _db():
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db():
    with _db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                result TEXT,
                error TEXT
            )
        """)


_init_db()


def _task_set(task_id: str, status: str, result: str = None, error: str = None):
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO tasks (id, status, result, error) VALUES (?, ?, ?, ?)",
            (task_id, status, result, error),
        )


def _task_get(task_id: str) -> dict | None:
    with _db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return None
    return {"status": row["status"], "result": row["result"], "error": row["error"]}


class TaskRequest(BaseModel):
    instruction: str
    workspace: str | None = None


async def _index_workspace(path: str):
    """后台触发 workspace 索引，不阻塞主流程。"""
    try:
        from retrieval import retrieval_service
        await retrieval_service.index(path, path)
    except Exception:
        pass


async def _save_experience(workspace: str, instruction: str, content: str, success: bool):
    """后台将任务经验写入 history 集合，不阻塞主流程。"""
    try:
        from agent.summarizer import summarize_experience
        from retrieval import retrieval_service
        summary = await summarize_experience(instruction, content, success=success)
        await retrieval_service.add(workspace, "history", summary, {"source": "auto"})
    except Exception:
        pass


async def _run_task(task_id: str, instruction: str, workspace: str | None):
    if workspace:
        asyncio.create_task(_index_workspace(workspace))

    try:
        result_parts = []
        error_msg = None
        async for event in agent_loop(instruction, [], None, workspace, [], {}):
            if event["type"] == "text":
                result_parts.append(event["content"])
            elif event["type"] == "error":
                error_msg = event["content"]
        if error_msg and not result_parts:
            _task_set(task_id, "error", error=error_msg)
            if workspace:
                asyncio.create_task(_save_experience(workspace, instruction, error_msg, False))
        else:
            result = "".join(result_parts)
            _task_set(task_id, "done", result=result)
            # Auto-save summarized experience to history collection
            if workspace and result:
                asyncio.create_task(_save_experience(workspace, instruction, result, True))
    except Exception as e:
        _task_set(task_id, "error", error=str(e))


@app.post("/tasks")
async def create_task(req: TaskRequest):
    task_id = str(uuid.uuid4())
    _task_set(task_id, "pending")
    asyncio.create_task(_run_task(task_id, req.instruction, req.workspace))
    return {"task_id": task_id}


@app.get("/tasks/{task_id}")
async def get_task(task_id: str):
    task = _task_get(task_id)
    if task is None:
        return JSONResponse(status_code=404, content={"error": "task not found"})
    return task


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    history = []
    abort_flag = {"aborted": False}
    msg_queue: asyncio.Queue = asyncio.Queue()
    agent_task: asyncio.Task = None
    current_workspace: str = None  # 会话级 workspace，一旦设置就持久保留

    async def trigger_index(path: str):
        """后台触发 workspace 索引，不阻塞主流程。"""
        try:
            from retrieval import retrieval_service
            count = await retrieval_service.index(path, path)
            await websocket.send_text(json.dumps(
                {"type": "debug", "content": f"语义索引完成，共 {count} 个代码块"},
                ensure_ascii=False
            ))
        except Exception as e:
            await websocket.send_text(json.dumps(
                {"type": "debug", "content": f"语义索引失败：{e}"},
                ensure_ascii=False
            ))


    async def receiver():
        """唯一负责接收 WebSocket 消息的协程，分发到队列。"""
        nonlocal current_workspace
        try:
            while True:
                data = await websocket.receive_text()
                payload = json.loads(data)
                if payload.get("type") == "abort":
                    abort_flag["aborted"] = True
                    if agent_task and not agent_task.done():
                        agent_task.cancel()
                elif payload.get("type") == "save_memory":
                    content = payload.get("content", "")
                    if content and current_workspace:
                        try:
                            from retrieval import retrieval_service
                            asyncio.create_task(retrieval_service.add(
                                current_workspace, "history", content, {"source": "manual"}
                            ))
                        except Exception:
                            pass
                elif payload.get("type") == "sync_workspace":
                    new_ws = payload.get("workspace")
                    if new_ws and new_ws != current_workspace:
                        current_workspace = new_ws
                        asyncio.create_task(trigger_index(new_ws))
                else:
                    await msg_queue.put(payload)
        except WebSocketDisconnect:
            if agent_task and not agent_task.done():
                agent_task.cancel()
            await msg_queue.put(None)  # 通知主循环退出

    async def run_agent(user_message, force_model, workspace, skills):
        agent_reply = ""
        tool_results = []
        try:
            async for event in agent_loop(user_message, history, force_model, workspace, skills, abort_flag):
                await websocket.send_text(json.dumps(event, ensure_ascii=False))
                if event["type"] == "text":
                    agent_reply += event["content"]
                elif event["type"] == "tool_result":
                    tool_results.append(f"[{event['name']}] {event['result'][:200]}")
        except asyncio.CancelledError:
            await websocket.send_text(json.dumps({"type": "aborted"}, ensure_ascii=False))
        return agent_reply, tool_results

    recv_task = asyncio.create_task(receiver())

    try:
        while True:
            payload = await msg_queue.get()
            if payload is None:
                break

            abort_flag["aborted"] = False
            user_message = payload.get("message", "")
            force_model = payload.get("model")
            skills = payload.get("skills", [])
            # workspace 一旦设置就持久保留，后续消息不带时沿用上次的值
            new_ws = payload.get("workspace")
            if new_ws and new_ws != current_workspace:
                current_workspace = new_ws
                asyncio.create_task(trigger_index(new_ws))
            workspace = current_workspace

            agent_task = asyncio.create_task(run_agent(user_message, force_model, workspace, skills))
            agent_reply, tool_results = await agent_task

            if workspace and agent_reply and not abort_flag["aborted"]:
                asyncio.create_task(_save_experience(workspace, user_message, agent_reply, True))

            if not abort_flag["aborted"]:
                history.append({"role": "user", "content": user_message})
                # 构建 assistant 消息：优先用文字回复，没有文字时用工具执行摘要
                assistant_content = agent_reply
                if not assistant_content and tool_results:
                    assistant_content = "（已执行操作）\n" + "\n".join(tool_results)
                if assistant_content:
                    history.append({"role": "assistant", "content": assistant_content})
                # 保留最近 40 条消息，防止内存无限增长
                if len(history) > 40:
                    history[:] = history[-40:]
    finally:
        recv_task.cancel()


class DecomposeRequest(BaseModel):
    goal: str


@app.post("/decompose")
async def decompose(req: DecomposeRequest):
    """将目标拆解为子任务列表，供前端任务看板使用。"""
    tasks = await decompose_goal(req.goal)
    return {"tasks": tasks}


class DocImportRequest(BaseModel):
    workspace: str
    content: str
    source_name: str


@app.post("/docs/import")
async def import_doc(req: DocImportRequest):
    """Import external documentation into the workspace docs collection."""
    from retrieval import retrieval_service
    chunk_size, overlap = 500, 100
    text = req.content
    chunks, start = [], 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start += end - overlap
    for chunk in chunks:
        await retrieval_service.add(req.workspace, "docs", chunk, {"source": req.source_name})
    return {"imported": len(chunks)}


@app.get("/health")
def health():
    return {"status": "ok"}

