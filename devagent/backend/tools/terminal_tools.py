import asyncio
import os
import shlex

# 危险命令黑名单
BLOCKED = ["rm -rf /", "sudo", "mkfs", "dd if=", ":(){:|:&};:"]

DEFAULT_TIMEOUT = 30
LONG_TIMEOUT = 300  # 5分钟，用于包安装等耗时操作

# 安装命令 → (运行时名称, 检测命令)
# 检测命令返回非零退出码表示未安装
INSTALL_ENV_CHECKS = [
    (["npm install", "npm ci", "npx "], "Node.js/npm", "node --version"),
    (["yarn install", "yarn add", "yarn "], "Node.js/yarn", "node --version"),
    (["pnpm install", "pnpm add", "pnpm "], "Node.js/pnpm", "node --version"),
    (["pip install", "pip3 install"], "Python/pip", "python3 --version"),
    (["cargo build", "cargo install"], "Rust/cargo", "cargo --version"),
    (["go build", "go install", "go get"], "Go", "go version"),
    (["mvn install", "mvn package"], "Maven/Java", "mvn --version"),
    (["gradle build", "gradle install"], "Gradle/Java", "gradle --version"),
    (["gem install"], "Ruby/gem", "ruby --version"),
    (["composer install", "composer require"], "PHP/composer", "php --version"),
]

SCHEMAS = [
    {
        "name": "run_command",
        "description": "在终端执行 shell 命令，执行前需要用户确认",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "要执行的 shell 命令"},
                "confirmed": {"type": "boolean", "description": "用户已确认安装，跳过环境检查（默认 false）"},
                "background": {"type": "boolean", "description": "后台运行，不等待进程结束（适用于 GUI 程序、服务器等长期运行的程序，默认 false）"},
            },
            "required": ["command"],
        },
    }
]


async def _check_env(check_cmd: str) -> bool:
    """返回 True 表示环境已存在。"""
    try:
        proc = await asyncio.create_subprocess_shell(
            check_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=10)
        return proc.returncode == 0
    except Exception:
        return False


def _detect_install(command: str):
    """若命令是安装命令且需要检查环境，返回 (env_name, check_cmd)，否则返回 None。"""
    cmd = command.strip()
    for prefixes, env_name, check_cmd in INSTALL_ENV_CHECKS:
        for prefix in prefixes:
            if cmd.startswith(prefix) or f" {prefix.strip()}" in cmd:
                return env_name, check_cmd
    return None


async def run_command(command: str, confirmed: bool = False, workspace: str = None, background: bool = False) -> str:
    # 安全检查
    for blocked in BLOCKED:
        if blocked in command:
            return f"错误：命令被安全策略拒绝 ({blocked})"

    # 安装命令环境检查（未经用户确认时）
    if not confirmed:
        install_info = _detect_install(command)
        if install_info:
            env_name, check_cmd = install_info
            env_exists = await _check_env(check_cmd)
            if not env_exists:
                return (
                    f"CONFIRM_REQUIRED: 检测到本机尚未安装 {env_name}，"
                    f"执行 `{command}` 需要先安装该环境。"
                    f"请询问用户是否确认安装，若用户确认，请再次调用 run_command 并传入 confirmed=true。"
                )

    is_long = _detect_install(command) is not None
    timeout = LONG_TIMEOUT if is_long else DEFAULT_TIMEOUT

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=os.path.expanduser(workspace) if workspace else None,
        )

        # 后台模式：不等待进程结束，直接返回
        if background:
            return f"已在后台启动（PID {proc.pid}）：{command}"

        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        output = stdout.decode("utf-8", errors="replace")
        error = stderr.decode("utf-8", errors="replace")
        if error:
            return f"{output}\n[stderr]: {error}".strip()
        return output.strip() or "(命令执行完成，无输出)"
    except asyncio.TimeoutError:
        proc.kill()
        return f"错误：命令执行超时（{timeout}秒）"
    except Exception as e:
        return f"错误：{str(e)}"
