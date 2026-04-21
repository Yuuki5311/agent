import os
import re

from models.embedding_client import embed, cosine_similarity

_SKILLS_DIR = os.path.join(os.path.dirname(__file__), "..", "skills")

AVAILABLE_SKILLS = ["debug", "tdd", "refactor", "plan", "create", "workspace", "execute"]

# 关键词 → skill 映射（保留作为 fallback）
_SKILL_KEYWORDS: dict[str, list[str]] = {
    "debug":     ["报错", "错误", "bug", "异常", "崩溃", "失败", "不工作", "不对", "error", "exception", "crash", "fail", "broken", "fix"],
    "tdd":       ["测试", "单元测试", "test", "pytest", "jest", "coverage", "断言"],
    "refactor":  ["重构", "优化代码", "整理", "清理", "重写", "refactor", "clean up", "simplify"],
    "plan":      ["规划", "方案", "计划", "设计", "架构", "怎么做", "如何实现", "plan", "design", "architect"],
    "create":    ["创建项目", "新建项目", "初始化项目", "搭建", "从零", "create project", "scaffold", "init project"],
    "workspace": ["修改", "添加功能", "加一个", "更新", "删除", "重命名", "移动", "add feature", "update", "modify", "implement"],
}

# 每个 skill 的描述文本，用于向量相似度匹配
_SKILL_DESCRIPTIONS = {
    "debug":     "调试错误、修复 bug、排查异常崩溃、解决报错问题",
    "tdd":       "编写测试、单元测试、测试覆盖率、pytest、jest",
    "refactor":  "重构代码、优化代码结构、整理清理代码、简化实现",
    "plan":      "规划方案、设计架构、制定计划、分析如何实现",
    "create":    "创建新项目、初始化项目、从零搭建、scaffold",
    "workspace": "修改文件、添加功能、更新代码、实现需求、删除重命名",
    "execute":   "强制执行、立即执行、直接操作",
}

# 懒加载缓存：首次调用时填充
_skill_vectors: dict[str, list[float]] = {}


async def _ensure_skill_vectors() -> None:
    """懒加载：首次调用时计算并缓存 skill 向量。"""
    if _skill_vectors:
        return
    for skill, description in _SKILL_DESCRIPTIONS.items():
        _skill_vectors[skill] = await embed(description)


async def auto_detect_skills(message: str) -> list[str]:
    """根据消息内容自动识别需要激活的 skill 列表（向量相似度，失败时 fallback 到关键词）。"""
    try:
        await _ensure_skill_vectors()
        msg_vec = await embed(message)
        detected = []
        for skill, skill_vec in _skill_vectors.items():
            score = cosine_similarity(msg_vec, skill_vec)
            if score > 0.6:
                detected.append(skill)
        # create 和 workspace 互斥：有 create 就不加 workspace
        if "create" in detected and "workspace" in detected:
            detected.remove("workspace")
        return detected
    except Exception:
        return _keyword_detect_skills(message)


def _keyword_detect_skills(message: str) -> list[str]:
    """关键词正则匹配（fallback 逻辑）。"""
    msg_lower = message.lower()
    detected = []
    for skill, keywords in _SKILL_KEYWORDS.items():
        for kw in keywords:
            if _kw_matches(kw, msg_lower):
                detected.append(skill)
                break
    # create 和 workspace 互斥：有 create 就不加 workspace
    if "create" in detected and "workspace" in detected:
        detected.remove("workspace")
    return detected


def _kw_matches(kw: str, text: str) -> bool:
    """
    中文关键词：直接子串匹配（中文本身就是词边界）。
    英文关键词：要求前后不是路径分隔符或字母数字，避免 /Desktop/test 触发 'test'。
    """
    if not kw.isascii():
        return kw in text
    # 英文：词边界，但排除路径上下文（前面是 / 或字母数字）
    pattern = r'(?<![/a-z0-9_])' + re.escape(kw) + r'(?![/a-z0-9_])'
    return bool(re.search(pattern, text))


def load_skill(name: str) -> str | None:
    if name not in AVAILABLE_SKILLS:
        return None
    path = os.path.join(_SKILLS_DIR, f"{name}.md")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def load_skills(names: list[str]) -> str:
    """加载多个 skill 并拼接，去重。"""
    seen = set()
    parts = []
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        content = load_skill(name)
        if content:
            parts.append(content)
    return "\n\n---\n\n".join(parts)
