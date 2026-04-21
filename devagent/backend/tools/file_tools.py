import os
import glob as glob_module

# 搜索时跳过的目录
SKIP_DIRS = {
    "venv", ".venv", "env", ".env",
    "node_modules", ".git", "__pycache__",
    "dist", "build", ".next", ".nuxt",
    "target", ".idea", ".vscode",
}

# 只搜索这些文本文件扩展名
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx",
    ".html", ".css", ".scss", ".json",
    ".md", ".txt", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".env",
    ".sh", ".bash", ".zsh",
    ".go", ".rs", ".java", ".c", ".cpp", ".h",
    ".rb", ".php", ".swift", ".kt",
    ".sql", ".graphql", ".proto",
}

MAX_SEARCH_RESULTS = 50
MAX_FILE_SIZE_MB = 1  # 跳过超过 1MB 的文件


def _resolve_path(path: str, workspace: str = None) -> tuple[str, str | None]:
    """
    解析路径并验证是否在 workspace 内。
    返回 (full_path, error_message)，error_message 为 None 表示合法。
    """
    if workspace:
        workspace = os.path.expanduser(workspace)
        full_path = os.path.realpath(os.path.join(workspace, os.path.expanduser(path)))
        workspace_real = os.path.realpath(workspace)
        if not full_path.startswith(workspace_real + os.sep) and full_path != workspace_real:
            return full_path, f"错误：路径 '{path}' 超出工作目录范围"
    else:
        full_path = os.path.realpath(os.path.expanduser(path))
    return full_path, None

SCHEMAS = [
    {
        "name": "read_file",
        "description": "读取指定路径的文件内容",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "文件路径"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "写入内容到指定文件，文件不存在则创建",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径"},
                "content": {"type": "string", "description": "要写入的内容"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "列出指定目录下的文件和子目录",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "目录路径，默认当前目录"}},
            "required": [],
        },
    },
    {
        "name": "edit_file",
        "description": "精确替换文件中的指定片段，不影响其他内容。必须先用 read_file 读取文件确认 old_string 的准确内容",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径"},
                "old_string": {"type": "string", "description": "要替换的原始内容，必须与文件中完全一致（包括空格和换行）"},
                "new_string": {"type": "string", "description": "替换后的新内容"},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
    {
        "name": "glob_files",
        "description": "按 glob 模式匹配文件路径，如 src/**/*.py、**/*.json",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "glob 模式，如 src/**/*.ts"},
                "path": {"type": "string", "description": "搜索根目录，默认当前目录"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "semantic_search",
        "description": "用自然语言语义搜索项目代码，比关键词搜索更智能，能找到语义相关的函数和类",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索描述，如'处理用户登录的函数'"},
                "k": {"type": "integer", "description": "返回结果数量，默认 5"},
            },
            "required": ["query"],
        },
    },
]


async def read_file(path: str, workspace: str = None) -> str:
    full_path, err = _resolve_path(path, workspace)
    if err:
        return err
    if not os.path.exists(full_path):
        return f"错误：文件不存在 {full_path}"
    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


async def write_file(path: str, content: str, workspace: str = None) -> str:
    full_path, err = _resolve_path(path, workspace)
    if err:
        return err
    os.makedirs(os.path.dirname(os.path.abspath(full_path)), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"已写入 {full_path}"


async def list_files(path: str = ".", workspace: str = None) -> str:
    full_path, err = _resolve_path(path, workspace)
    if err:
        return err
    if not os.path.exists(full_path):
        return f"错误：目录不存在 {full_path}"
    result = []
    for root, dirs, files in os.walk(full_path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        level = root.replace(full_path, "").count(os.sep)
        indent = "  " * level
        label = "." if root == full_path else os.path.basename(root)
        result.append(f"{indent}{label}/")
        for f in files:
            result.append(f"{indent}  {f}")
    return "\n".join(result)


async def search_in_files(keyword: str, path: str = ".", workspace: str = None) -> str:
    full_path, err = _resolve_path(path, workspace)
    if err:
        return err
    if not os.path.exists(full_path):
        return f"错误：目录不存在 {full_path}"

    results = []
    scanned = 0

    for root, dirs, files in os.walk(full_path):
        # 剪枝：跳过无关目录，避免扫描 venv/node_modules 等
        dirs[:] = [
            d for d in dirs
            if not d.startswith(".") and d not in SKIP_DIRS
        ]

        for filename in files:
            ext = os.path.splitext(filename)[1].lower()
            if ext not in TEXT_EXTENSIONS:
                continue

            filepath = os.path.join(root, filename)

            # 跳过过大的文件
            try:
                if os.path.getsize(filepath) > MAX_FILE_SIZE_MB * 1024 * 1024:
                    continue
            except OSError:
                continue

            scanned += 1
            try:
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        if keyword in line:
                            results.append(f"{filepath}:{i}: {line.rstrip()}")
                            if len(results) >= MAX_SEARCH_RESULTS:
                                return _format_results(results, keyword, scanned, truncated=True)
            except Exception:
                continue

    return _format_results(results, keyword, scanned, truncated=False)


def _format_results(results: list, keyword: str, scanned: int, truncated: bool) -> str:
    if not results:
        return f"未找到包含 '{keyword}' 的内容（已扫描 {scanned} 个文件）"
    header = f"找到 {len(results)} 处匹配（已扫描 {scanned} 个文件"
    if truncated:
        header += f"，结果已截断至 {MAX_SEARCH_RESULTS} 条"
    header += "）："
    return header + "\n" + "\n".join(results)


async def edit_file(path: str, old_string: str, new_string: str, workspace: str = None) -> str:
    full_path, err = _resolve_path(path, workspace)
    if err:
        return err
    if not os.path.exists(full_path):
        return f"错误：文件不存在 {full_path}"
    with open(full_path, "r", encoding="utf-8") as f:
        content = f.read()
    if old_string not in content:
        return f"错误：未找到要替换的内容，请用 read_file 确认文件内容后重试"
    count = content.count(old_string)
    if count > 1:
        return f"错误：找到 {count} 处匹配，old_string 必须唯一，请提供更多上下文"
    new_content = content.replace(old_string, new_string, 1)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(new_content)
    return f"已替换 {full_path}"


async def glob_files(pattern: str, path: str = ".", workspace: str = None) -> str:
    base, err = _resolve_path(path, workspace)
    if err:
        return err
    full_pattern = os.path.join(base, pattern)
    matches = glob_module.glob(full_pattern, recursive=True)
    # 过滤掉 SKIP_DIRS
    filtered = [
        m for m in matches
        if not any(skip in m.split(os.sep) for skip in SKIP_DIRS)
    ]
    if not filtered:
        return f"未找到匹配 '{pattern}' 的文件"
    return "\n".join(sorted(filtered))


async def semantic_search(query: str, k: int = 5, workspace: str = None) -> str:
    if not workspace:
        return "语义索引未就绪，请先设置 workspace"
    from retrieval import retrieval_service
    results_map = await retrieval_service.search(workspace, query, ["code"], k=k)
    results = results_map.get("code", [])
    if not results:
        return f"未找到与 '{query}' 相关的代码"
    lines = []
    for r in results:
        meta = r.get("metadata", {})
        lines.append(f"{meta.get('file', '?')}:{meta.get('start_line', '?')}-{meta.get('end_line', '?')} (score: {r['score']:.2f})")
        lines.append(r["content"][:300])
        lines.append("")
    return "\n".join(lines)

