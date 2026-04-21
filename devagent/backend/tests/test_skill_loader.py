import pytest
from unittest.mock import AsyncMock, patch

from agent.skill_loader import auto_detect_skills, _keyword_detect_skills


def _make_vec(dim: int, index: int) -> list[float]:
    """Return a unit vector with 1.0 at position `index`."""
    v = [0.0] * dim
    v[index] = 1.0
    return v


@pytest.mark.asyncio
async def test_auto_detect_skills_with_embedding():
    """mock embed 返回固定向量，验证相似度 > 0.6 的 skill 被激活。"""
    skills = ["debug", "tdd", "refactor", "plan", "create", "workspace", "execute"]
    dim = len(skills)

    # Each skill description maps to a unique unit vector.
    # The message vector is identical to the "debug" skill vector → similarity == 1.0.
    skill_vecs = {skill: _make_vec(dim, i) for i, skill in enumerate(skills)}

    async def fake_embed(text: str) -> list[float]:
        # Return the skill's own vector if the text matches a description,
        # otherwise return the "debug" unit vector (simulating the user message).
        for skill, vec in skill_vecs.items():
            from agent.skill_loader import _SKILL_DESCRIPTIONS
            if text == _SKILL_DESCRIPTIONS.get(skill):
                return vec
        # user message → same as "debug"
        return skill_vecs["debug"]

    # Clear cached vectors so _ensure_skill_vectors runs fresh.
    import agent.skill_loader as sl
    sl._skill_vectors.clear()

    with patch("agent.skill_loader.embed", side_effect=fake_embed):
        result = await auto_detect_skills("代码报错了")

    assert "debug" in result
    # Other skills should NOT be activated (similarity == 0.0 < 0.6)
    for skill in skills:
        if skill != "debug":
            assert skill not in result, f"Unexpected skill activated: {skill}"


@pytest.mark.asyncio
async def test_auto_detect_skills_fallback():
    """embed 抛出异常时，fallback 到关键词匹配。"""
    import agent.skill_loader as sl
    sl._skill_vectors.clear()

    with patch("agent.skill_loader.embed", side_effect=Exception("Ollama not available")):
        result = await auto_detect_skills("代码报错了")

    assert "debug" in result


@pytest.mark.asyncio
async def test_auto_detect_skills_create_workspace_mutex():
    """create 和 workspace 互斥：同时匹配时只保留 create。"""
    skills = ["debug", "tdd", "refactor", "plan", "create", "workspace", "execute"]
    dim = len(skills)
    skill_vecs = {skill: _make_vec(dim, i) for i, skill in enumerate(skills)}

    async def fake_embed(text: str) -> list[float]:
        from agent.skill_loader import _SKILL_DESCRIPTIONS
        for skill, vec in skill_vecs.items():
            if text == _SKILL_DESCRIPTIONS.get(skill):
                return vec
        # user message → average of create and workspace vectors (both > 0.6 after normalisation)
        create_idx = skills.index("create")
        workspace_idx = skills.index("workspace")
        v = [0.0] * dim
        v[create_idx] = 1.0
        v[workspace_idx] = 1.0
        return v

    import agent.skill_loader as sl
    sl._skill_vectors.clear()

    with patch("agent.skill_loader.embed", side_effect=fake_embed):
        result = await auto_detect_skills("从零创建新项目并修改文件")

    assert "create" in result
    assert "workspace" not in result


def test_keyword_detect_skills_debug():
    result = _keyword_detect_skills("程序报错了，有 bug")
    assert "debug" in result


def test_keyword_detect_skills_tdd():
    result = _keyword_detect_skills("帮我写单元测试")
    assert "tdd" in result


def test_keyword_detect_skills_no_false_positive_path():
    """路径中的 'test' 不应触发 tdd skill。"""
    result = _keyword_detect_skills("/home/user/Desktop/test_project/main.py")
    assert "tdd" not in result
