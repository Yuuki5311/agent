from tools.file_tools import SCHEMAS as FILE_SCHEMAS, read_file, write_file, list_files, search_in_files, edit_file, glob_files, semantic_search
from tools.terminal_tools import SCHEMAS as TERMINAL_SCHEMAS, run_command
from tools.fetch_tools import SCHEMAS as FETCH_SCHEMAS, fetch_url
from tools.github_tools import (
    SCHEMAS as GITHUB_SCHEMAS,
    github_list_issues, github_create_issue, github_list_prs, github_create_pr,
    github_get_file, github_push_file, github_list_branches, github_create_branch,
    github_list_commits, github_search_code,
)

FILE_TOOL_NAMES = {"read_file", "write_file", "list_files", "search_in_files", "edit_file", "glob_files", "semantic_search"}
WORKSPACE_TOOL_NAMES = FILE_TOOL_NAMES | {"run_command"}

_FUNCTIONS = {
    "read_file": read_file,
    "write_file": write_file,
    "list_files": list_files,
    "search_in_files": search_in_files,
    "edit_file": edit_file,
    "glob_files": glob_files,
    "semantic_search": semantic_search,
    "run_command": run_command,
    "fetch_url": fetch_url,
    "github_list_issues": github_list_issues,
    "github_create_issue": github_create_issue,
    "github_list_prs": github_list_prs,
    "github_create_pr": github_create_pr,
    "github_get_file": github_get_file,
    "github_push_file": github_push_file,
    "github_list_branches": github_list_branches,
    "github_create_branch": github_create_branch,
    "github_list_commits": github_list_commits,
    "github_search_code": github_search_code,
}

ALL_SCHEMAS = FILE_SCHEMAS + TERMINAL_SCHEMAS + FETCH_SCHEMAS + GITHUB_SCHEMAS


async def execute_tool(name: str, inputs: dict, workspace: str = None) -> str:
    fn = _FUNCTIONS.get(name)
    if not fn:
        return f"错误：未知工具 {name}"
    if workspace and name in WORKSPACE_TOOL_NAMES:
        return await fn(**inputs, workspace=workspace)
    return await fn(**inputs)

