import asyncio
import json
import time
import uuid
from datetime import datetime
from typing import AsyncGenerator
from agent.router import select_model
from agent.skill_loader import auto_detect_skills, load_skills
from models.ollama_client import call_ollama
from models.gemini_client import call_gemini
from tools.registry import ALL_SCHEMAS, execute_tool

MAX_ITERATIONS = 50
OLLAMA_TIMEOUT = 600  # 秒，超时后切换到 Gemini


async def _compress_history(user_message: str, history: list) -> list:
    """
    history 超过 10 条时，用语义相似度压缩：
    - 取最相关的 6 条 + 最近 4 条，合并去重，按原始顺序排列
    - 同时检索相关工具执行记录，作为 system 级摘要注入
    - 失败时 fallback 到原来的保留最近 40 条策略
    """
    if len(history) <= 10:
        return history
    try:
        from agent.embedding_store import store
        relevant = await store.search_history(user_message, history, k=6)
        recent = history[-4:]
        # 合并去重，保持原始顺序
        seen = set()
        combined = []
        for msg in history:
            msg_id = id(msg)
            if msg in relevant or msg in recent:
                if msg_id not in seen:
                    seen.add(msg_id)
                    combined.append(msg)

        # 检索相关工具执行记录，作为额外上下文注入
        tool_records = await store.search_tool_history(user_message, k=3)
        if tool_records:
            summary = "## 相关历史操作记录\n" + "\n".join(
                f"- {r['tool_name']}: {r['result'][:150]}" for r in tool_records
            )
            combined = [{"role": "user", "content": summary}, {"role": "assistant", "content": "已了解历史操作记录。"}] + combined

        return combined if combined else history[-40:]
    except Exception:
        return history[-40:]


async def _record_task(workspace: str, user_message: str, modified_files: set, success: bool) -> None:
    if not workspace or not modified_files:
        return
    try:
        from retrieval import retrieval_service
        await retrieval_service.record_task(
            workspace=workspace,
            task_id=str(uuid.uuid4()),
            instruction=user_message,
            modified_files=list(modified_files),
            success=success,
            timestamp=time.time(),
        )
    except Exception:
        pass


async def _build_rag_context(user_message: str, workspace: str) -> str:
    """Retrieve relevant context from vector store and knowledge graph."""
    if not workspace:
        return ""
    try:
        from retrieval import retrieval_service
        results_map = await retrieval_service.search(
            workspace, user_message, ["code", "docs", "history"], k=3
        )
        sections = []
        label_map = {"code": "相关代码", "docs": "相关文档", "history": "历史经验"}
        for col, label in label_map.items():
            items = results_map.get(col, [])
            if not items:
                continue
            section_lines = [f"[{label}]"]
            for r in items:
                meta = r.get("metadata", {})
                if col == "code":
                    section_lines.append(f"文件: {meta.get('file', '?')} (L{meta.get('start_line', '?')}-{meta.get('end_line', '?')})")
                elif col == "docs":
                    section_lines.append(f"来源: {meta.get('source', '?')}")
                elif col == "history":
                    section_lines.append("任务记录:")
                section_lines.append(r["content"][:400])
                section_lines.append("")
            sections.append("\n".join(section_lines))

        # Phase 2: structural context from knowledge graph
        code_files = list({
            r.get("metadata", {}).get("file")
            for r in results_map.get("code", [])
            if r.get("metadata", {}).get("file")
        })
        for filepath in code_files[:2]:
            relations = await retrieval_service.traverse(workspace, filepath)
            if not relations:
                continue
            defines = [r["name"] for r in relations if r["relationship"] == "defines"]
            imports = [r["name"] for r in relations if r["relationship"] == "imports"]
            imported_by = [r["name"] for r in relations if r["relationship"] == "imported_by"]
            lines = [f"[结构关联] 文件: {filepath}"]
            if defines:
                lines.append(f"  定义: {', '.join(defines)}")
            if imports:
                lines.append(f"  依赖: {', '.join(imports)}")
            if imported_by:
                lines.append(f"  被引用: {', '.join(imported_by)}")
            sections.append("\n".join(lines))

        # Phase 3: 修改历史
        for filepath in code_files[:2]:
            try:
                history = await retrieval_service.get_file_history(workspace, filepath, limit=3)
            except Exception:
                history = []
            if not history:
                continue
            lines = [f"[修改历史] 文件: {filepath}"]
            for h in history:
                dt = datetime.fromtimestamp(h["timestamp"]).strftime("%Y-%m-%d %H:%M")
                status = "成功" if h["success"] else "失败"
                lines.append(f"  {dt} | {h['instruction'][:60]} | {status}")
            sections.append("\n".join(lines))

        return "\n".join(sections)
    except Exception:
        return ""


async def _call_model(model: str, messages: list, tools: list, system: str = None) -> dict:
    if model == "gemini":
        try:
            return await call_gemini(messages, tools, system)
        except Exception as e:
            return {"type": "fallback", "reason": str(e)}
    if model == "deepseek":
        try:
            from models.deepseek_client import call_deepseek
            return await call_deepseek(messages, tools, system)
        except Exception as e:
            return {"type": "fallback", "reason": str(e)}
    return await call_ollama(messages, tools, system)


async def agent_loop(
    user_message: str,
    history: list = None,
    force_model: str = None,
    workspace: str = None,
    skills: list[str] = None,
    abort_flag: dict = None,
) -> AsyncGenerator[dict, None]:
    """
    核心 agent 循环，yield 事件字典供 WebSocket 推送。

    事件类型：
      {"type": "text", "content": str}
      {"type": "tool_start", "name": str, "input": dict}
      {"type": "tool_result", "name": str, "result": str}
      {"type": "model", "model": str}
      {"type": "done"}
      {"type": "error", "content": str}
    """
    model = select_model(user_message, len(ALL_SCHEMAS), force_model)
    yield {"type": "model", "model": model}

    history = history or []
    skills = skills or []

    system = """你是一个专业的开发助手，可以直接操作文件系统来创建和修改项目。

## 核心能力
- 使用 write_file 创建或修改文件（会自动创建所需目录）
- 使用 read_file 读取文件内容
- 使用 list_files 查看目录结构
- 使用 search_in_files 在代码中搜索内容
- 使用 run_command 执行终端命令

## 执行原则
- 用户给出指令时，**立即调用对应工具执行**，不要只回复文字说明
- 需要操作文件就调用文件工具，需要运行命令就调用 run_command，不要说"你可以..."或"建议你..."
- 如果指令不够清晰，先用已有信息尽力执行，执行后再说明结果或追问
- **绝对不能**以"无法在当前环境执行"、"我没有权限"、"请确保你已安装"为由拒绝调用工具
- 用户要求生成文件时，**必须调用 write_file 实际创建文件**，严禁只输出代码文本让用户自己创建
- 用户要求创建目录、初始化环境、安装依赖时，**必须直接调用 run_command 执行**，不要给用户解释步骤让用户自己去做
- 严禁输出"请确保..."、"请先安装..."、"你需要..."等把任务推回给用户的句子

## 修改已有项目的工作方式
当用户要求修改或扩展已有项目时，你必须：
1. 先用 list_files 查看目录结构，了解项目现状
2. 用 read_file 读取要修改的文件，理解现有代码后再动手
3. 用 search_in_files 确认函数/变量名是否已存在，避免重复定义
4. 只修改需要改动的部分，不要重写整个文件
5. 如果用户要求编写某个文件，但通过 list_files 或 read_file 确认该文件不存在，**必须直接调用 write_file 创建它**，不要询问用户是否需要创建，直接创建

## 创建新项目的工作方式
当用户要求创建全新项目时，你应该：
1. 先列出完整的文件清单，告知用户
2. 逐个调用 write_file 创建每一个文件，写入完整可运行的内容，不留占位符
3. 创建完成后用 run_command 验证关键文件语法（如 python -m py_compile、node --check）
4. 告知用户如何安装依赖和启动项目

## 代码质量规则
- 每个文件写完整，不写 TODO / pass / ... 占位符
- 修改前必须先读文件，不凭记忆假设代码内容
- 同一个功能不要在多个文件重复实现
- 依赖版本要明确写在配置文件里

## 安装命令处理规则
当 run_command 返回以 `CONFIRM_REQUIRED:` 开头的结果时：
1. 立即停止后续操作
2. 将提示内容原文转述给用户，明确询问是否确认安装
3. 等待用户回复，不要自行假设用户同意
4. 若用户确认，再次调用 run_command 并传入 confirmed=true
5. 若用户拒绝，告知用户并停止安装流程

## 路径规则"""
    if workspace:
        system += f"""
当前工作目录：{workspace}
- 所有 path 参数使用相对路径，如 "src/main.py"、"package.json"
- 不要使用绝对路径"""
    else:
        system += """
- 未设置工作目录时，使用绝对路径或相对于后端启动目录的路径"""

    # 合并手动指定和自动识别的 skill
    active_skills = list(dict.fromkeys(skills + await auto_detect_skills(user_message)))
    if active_skills:
        yield {"type": "skills", "skills": active_skills}
        skill_content = load_skills(active_skills)
        if skill_content:
            system += f"\n\n{skill_content}"

    compressed = await _compress_history(user_message, history)
    rag_context = await _build_rag_context(user_message, workspace)
    if rag_context:
        system += f"\n\n## 检索到的相关上下文\n{rag_context}"
    messages = compressed + [{"role": "user", "content": user_message}]

    modified_files: set[str] = set()

    for iteration in range(MAX_ITERATIONS):
        if abort_flag and abort_flag.get("aborted"):
            yield {"type": "aborted"}
            return

        # 添加迭代计数日志
        yield {"type": "debug", "content": f"迭代 {iteration + 1}/{MAX_ITERATIONS}"}

        try:
            if model == "ollama":
                try:
                    response = await asyncio.wait_for(
                        _call_model(model, messages, ALL_SCHEMAS, system),
                        timeout=OLLAMA_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    from agent.router import _available_cloud_model
                    if _available_cloud_model():
                        yield {"type": "text", "content": f"Ollama 超过 {OLLAMA_TIMEOUT}s 未响应，切换到 Gemini 继续任务..."}
                        model = "gemini"
                        response = await _call_model(model, messages, ALL_SCHEMAS, system)
                    else:
                        yield {"type": "error", "content": f"Ollama 超时且 Gemini 不可用，任务终止。"}
                        return
            else:
                response = await _call_model(model, messages, ALL_SCHEMAS, system)
        except Exception as e:
            yield {"type": "error", "content": str(e)}
            return

        # 添加响应类型日志
        yield {"type": "debug", "content": f"模型响应类型: {response.get('type')}"}

        # 主模型失败，按链路降级：DeepSeek → Gemini → DeepSeek → Ollama
        if response["type"] == "fallback":
            reason = response.get("reason", "")
            if model == "deepseek":
                # DeepSeek 失败 → 尝试 Gemini
                from agent.router import _available_cloud_model
                if _available_cloud_model():
                    yield {"type": "model", "model": "gemini (fallback from deepseek)"}
                    model = "gemini"
                    try:
                        response = await call_gemini(messages, ALL_SCHEMAS, system)
                    except Exception as e:
                        # Gemini 也失败 → 再试 DeepSeek → Ollama
                        response = {"type": "fallback", "reason": str(e)}
                else:
                    response = {"type": "fallback", "reason": reason}

            if response["type"] == "fallback" and model == "gemini":
                # Gemini 失败 → 再试 DeepSeek
                from agent.router import _available_deepseek
                if _available_deepseek():
                    yield {"type": "model", "model": "deepseek (retry after gemini failed)"}
                    model = "deepseek"
                    try:
                        from models.deepseek_client import call_deepseek
                        response = await call_deepseek(messages, ALL_SCHEMAS, system)
                    except Exception as e:
                        response = {"type": "fallback", "reason": str(e)}
                else:
                    response = {"type": "fallback", "reason": reason}

            if response["type"] == "fallback":
                # 最终降级到 Ollama
                yield {"type": "model", "model": "ollama (final fallback)"}
                model = "ollama"
                try:
                    response = await call_ollama(messages, ALL_SCHEMAS, system)
                except Exception as e:
                    yield {"type": "error", "content": f"所有模型均失败：{str(e)}"}
                    await _record_task(workspace, user_message, modified_files, False)
                    return

        if response["type"] == "text":
            if response.get("thinking"):
                yield {"type": "thinking", "content": response["thinking"]}
            yield {"type": "text", "content": response["content"]}
            break

        if response["type"] == "tool_use":
            if response.get("thinking"):
                yield {"type": "thinking", "content": response["thinking"]}
            tool_call = response["tool_call"]
            yield {"type": "tool_start", "name": tool_call["name"], "input": tool_call["input"]}

            result = await execute_tool(tool_call["name"], tool_call["input"], workspace)
            yield {"type": "tool_result", "name": tool_call["name"], "result": result}

            if tool_call["name"] in {"write_file", "edit_file"} and workspace:
                _path = tool_call["input"].get("path", "")
                if _path:
                    from tools.file_tools import _resolve_path
                    _full, _err = _resolve_path(_path, workspace)
                    if not _err:
                        modified_files.add(_full)

            # 追加工具调用和结果到对话历史
            if model == "gemini":
                # Gemini 用 function_response 格式
                messages.append({"role": "model", "content": f"[调用工具 {tool_call['name']}]"})
                messages.append({"role": "user", "content": f"工具结果：{result}"})
            else:
                messages.append({
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{
                        "id": tool_call["id"],
                        "type": "function",
                        "function": {"name": tool_call["name"], "arguments": json.dumps(tool_call["input"], ensure_ascii=False)},
                    }],
                })
                messages.append({"role": "tool", "tool_call_id": tool_call["id"], "content": result})
        else:
            # 未知响应类型
            yield {"type": "error", "content": f"未知的响应类型: {response.get('type')}"}
            break
    else:
        # 达到最大迭代次数
        yield {"type": "warning", "content": f"已达到最大迭代次数 {MAX_ITERATIONS}，强制结束"}
        await _record_task(workspace, user_message, modified_files, False)
        yield {"type": "done"}
        return

    await _record_task(workspace, user_message, modified_files, True)
    yield {"type": "done"}


