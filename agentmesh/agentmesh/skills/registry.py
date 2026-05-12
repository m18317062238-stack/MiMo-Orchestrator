"""
SkillRegistry — 技能注册表
工具/技能以插件形式注册，热插拔不重启
"""

from __future__ import annotations
import asyncio
import functools
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class SkillContext:
    """技能执行上下文"""
    worker_id: str
    session_id: str
    upstream: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillDefinition:
    name: str
    description: str
    fn: Callable
    is_async: bool


class SkillRegistry:
    """全局技能注册表"""

    _instance: Optional["SkillRegistry"] = None

    def __init__(self):
        self._skills: dict[str, SkillDefinition] = {}

    @classmethod
    def global_instance(cls) -> "SkillRegistry":
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._register_builtins()
        return cls._instance

    def register(self, name: str, description: str, fn: Callable):
        is_async = asyncio.iscoroutinefunction(fn)
        self._skills[name] = SkillDefinition(
            name=name,
            description=description,
            fn=fn,
            is_async=is_async,
        )
        logger.debug(f"📌 技能注册: {name}")

    async def invoke(self, skill_name: str, ctx: SkillContext, **kwargs) -> Any:
        defn = self._skills.get(skill_name)
        if defn is None:
            raise KeyError(f"技能 '{skill_name}' 未注册，请先调用 register()")
        if defn.is_async:
            return await defn.fn(ctx, **kwargs)
        return await asyncio.get_event_loop().run_in_executor(
            None, functools.partial(defn.fn, ctx, **kwargs)
        )

    def list_skills(self) -> list[dict]:
        return [
            {"name": d.name, "description": d.description}
            for d in self._skills.values()
        ]

    def _register_builtins(self):
        """注册内置技能"""
        from agentmesh.skills import builtins
        for name, meta in builtins.BUILTIN_SKILLS.items():
            self.register(name, meta["description"], meta["fn"])


def skill(name: str, description: str = ""):
    """
    技能装饰器 — 将函数注册到全局 SkillRegistry

    Example::

        @skill(name="my_skill", description="我的自定义技能")
        async def my_skill(ctx: SkillContext, query: str) -> str:
            return f"Result for {query}"
    """
    def decorator(fn: Callable) -> Callable:
        SkillRegistry.global_instance().register(name, description, fn)

        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            return await fn(*args, **kwargs)

        wrapper._skill_name = name
        return wrapper

    return decorator
