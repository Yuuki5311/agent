# DevAgent

AI 驱动的开发助手，支持通过浏览器与 AI 对话，直接操作本地文件、执行终端命令、调用 GitHub API。

## 架构

```
浏览器（React 前端）
    ↕ WebSocket
Python 后端（FastAPI）
    ↕
AI 模型（DeepSeek / Gemini / Ollama 本地）
    ↕ 工具调用
文件系统 / 终端 / GitHub API
```

## 环境要求

| 依赖 | 版本 |
|------|------|
| Python | 3.8+ |
| Node.js | 18+ |
| Ollama | 最新版（可选，无 API Key 时的 fallback） |

## 快速开始

### 1. 配置环境变量

在 `devagent/backend/` 创建 `.env` 文件：

```
DEEPSEEK_API_KEY=   # DeepSeek API 密钥（优先使用）
GEMINI_API_KEY=     # Google Gemini API 密钥（备用）
GITHUB_TOKEN=       # GitHub 个人访问令牌（可选）
OLLAMA_BASE_URL=    # Ollama 地址，默认 http://localhost:11434
```

> 至少配置一个 AI 模型：DeepSeek、Gemini 或本地 Ollama 三选一。

### 2. 启动后端

```bash
cd devagent/backend
pip install -r requirements.txt
python main.py
# 运行在 http://localhost:8000
```

### 3. 启动前端

```bash
cd devagent/frontend
npm install
npm run dev
# 运行在 http://localhost:5173
```

## 功能

- **18 个工具**：文件读写、终端命令、GitHub 操作、网页抓取
- **Skill 系统**：7 种工作模式（debug、tdd、refactor、plan、create、workspace、execute）
- **多模型支持**：DeepSeek（默认）→ Gemini（备用）→ Ollama（本地 fallback）
- **语义搜索**：基于 Embedding 的代码语义搜索和对话历史压缩
- **RAG 上下文**：Chroma 向量数据库 + Neo4j 知识图谱，自动注入相关代码上下文

## 项目结构

```
devagent/
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── agent/               # Agent 循环、模型路由、Skill 加载
│   ├── models/              # DeepSeek / Gemini / Ollama / Embedding 客户端
│   ├── tools/               # 文件、终端、GitHub、网络工具
│   ├── skills/              # Skill Markdown 文件
│   └── retrieval/           # Chroma + Neo4j 检索抽象层
└── frontend/
    └── src/
        ├── App.tsx
        ├── components/      # ChatPanel、ModelSelector、TaskBoard
        └── hooks/           # useWebSocket
```
