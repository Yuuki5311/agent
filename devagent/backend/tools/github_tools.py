import os
import base64
from github import Github, GithubException
from dotenv import load_dotenv

load_dotenv()

SCHEMAS = [
    {
        "name": "github_list_issues",
        "description": "列出 GitHub 仓库的 Issues",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "state": {"type": "string", "description": "状态：open | closed | all，默认 open"},
            },
            "required": ["repo"],
        },
    },
    {
        "name": "github_create_issue",
        "description": "在 GitHub 仓库创建一个新 Issue",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "title": {"type": "string", "description": "Issue 标题"},
                "body": {"type": "string", "description": "Issue 内容"},
            },
            "required": ["repo", "title"],
        },
    },
    {
        "name": "github_list_prs",
        "description": "列出 GitHub 仓库的 Pull Requests",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "state": {"type": "string", "description": "状态：open | closed | all，默认 open"},
            },
            "required": ["repo"],
        },
    },
    {
        "name": "github_create_pr",
        "description": "在 GitHub 仓库创建 Pull Request",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "title": {"type": "string", "description": "PR 标题"},
                "body": {"type": "string", "description": "PR 描述"},
                "head": {"type": "string", "description": "源分支名"},
                "base": {"type": "string", "description": "目标分支名，默认 main"},
            },
            "required": ["repo", "title", "head"],
        },
    },
    {
        "name": "github_get_file",
        "description": "读取 GitHub 仓库中某个文件的内容",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "path": {"type": "string", "description": "文件路径，如 src/main.py"},
                "branch": {"type": "string", "description": "分支名，默认仓库默认分支"},
            },
            "required": ["repo", "path"],
        },
    },
    {
        "name": "github_push_file",
        "description": "创建或更新 GitHub 仓库中的文件（直接 commit）",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "path": {"type": "string", "description": "文件路径"},
                "content": {"type": "string", "description": "文件内容"},
                "message": {"type": "string", "description": "commit 信息"},
                "branch": {"type": "string", "description": "分支名，默认仓库默认分支"},
            },
            "required": ["repo", "path", "content", "message"],
        },
    },
    {
        "name": "github_list_branches",
        "description": "列出 GitHub 仓库的所有分支",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
            },
            "required": ["repo"],
        },
    },
    {
        "name": "github_create_branch",
        "description": "在 GitHub 仓库创建新分支",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "branch": {"type": "string", "description": "新分支名"},
                "from_branch": {"type": "string", "description": "基于哪个分支创建，默认仓库默认分支"},
            },
            "required": ["repo", "branch"],
        },
    },
    {
        "name": "github_list_commits",
        "description": "查看 GitHub 仓库的提交历史",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "branch": {"type": "string", "description": "分支名，默认仓库默认分支"},
                "limit": {"type": "integer", "description": "返回条数，默认 20"},
            },
            "required": ["repo"],
        },
    },
    {
        "name": "github_search_code",
        "description": "在 GitHub 仓库中搜索代码",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "仓库名，格式：owner/repo"},
                "query": {"type": "string", "description": "搜索关键词"},
            },
            "required": ["repo", "query"],
        },
    },
]


def _get_client():
    token = os.getenv("GITHUB_TOKEN")
    if not token or token == "ghp_your-token-here":
        raise ValueError("请在 .env 文件中设置有效的 GITHUB_TOKEN")
    return Github(token)


async def github_list_issues(repo: str, state: str = "open") -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        issues = r.get_issues(state=state)
        lines = [f"#{i.number} [{i.state}] {i.title}" for i in list(issues)[:20]]
        return "\n".join(lines) if lines else "没有找到 Issues"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_create_issue(repo: str, title: str, body: str = "") -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        issue = r.create_issue(title=title, body=body)
        return f"Issue 创建成功：#{issue.number} {issue.html_url}"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_list_prs(repo: str, state: str = "open") -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        prs = r.get_pulls(state=state)
        lines = [f"#{p.number} [{p.state}] {p.title} ({p.head.ref} → {p.base.ref})" for p in list(prs)[:20]]
        return "\n".join(lines) if lines else "没有找到 Pull Requests"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_create_pr(repo: str, title: str, head: str, body: str = "", base: str = "main") -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        pr = r.create_pull(title=title, body=body, head=head, base=base)
        return f"PR 创建成功：#{pr.number} {pr.html_url}"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_get_file(repo: str, path: str, branch: str = None) -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        kwargs = {"ref": branch} if branch else {}
        f = r.get_contents(path, **kwargs)
        return base64.b64decode(f.content).decode("utf-8", errors="replace")
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_push_file(repo: str, path: str, content: str, message: str, branch: str = None) -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        kwargs = {"branch": branch} if branch else {}
        try:
            existing = r.get_contents(path, **{"ref": branch} if branch else {})
            r.update_file(path, message, content, existing.sha, **kwargs)
            return f"文件已更新：{path}"
        except GithubException:
            r.create_file(path, message, content, **kwargs)
            return f"文件已创建：{path}"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_list_branches(repo: str) -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        branches = [b.name for b in r.get_branches()]
        return "\n".join(branches) if branches else "没有找到分支"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_create_branch(repo: str, branch: str, from_branch: str = None) -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        source = from_branch or r.default_branch
        sha = r.get_branch(source).commit.sha
        r.create_git_ref(f"refs/heads/{branch}", sha)
        return f"分支已创建：{branch}（基于 {source}）"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_list_commits(repo: str, branch: str = None, limit: int = 20) -> str:
    try:
        g = _get_client()
        r = g.get_repo(repo)
        kwargs = {"sha": branch} if branch else {}
        commits = list(r.get_commits(**kwargs))[:limit]
        lines = [f"{c.sha[:7]} {c.commit.author.date.strftime('%Y-%m-%d')} {c.commit.message.splitlines()[0]}" for c in commits]
        return "\n".join(lines) if lines else "没有找到提交记录"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"


async def github_search_code(repo: str, query: str) -> str:
    try:
        g = _get_client()
        results = g.search_code(f"{query} repo:{repo}")
        lines = [f"{item.path}:{item.html_url}" for item in list(results)[:20]]
        return "\n".join(lines) if lines else "没有找到匹配代码"
    except GithubException as e:
        return f"GitHub 错误：{e.data.get('message', str(e))}"
    except Exception as e:
        return f"错误：{str(e)}"
