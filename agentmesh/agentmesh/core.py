"""
AgentMesh — 主入口
提供简洁的 high-level API，隐藏四层架构复杂度
"""

from __future__ import annotations
import asyncio
import functools
import os
import logging
from typing import Optional

from agentmesh.coordinator.coordinator import Coordinator, CoordinatorResult
from agentmesh.worker.worker import Worker
from agentmesh.session.session_store import SessionStore
from agentmesh.skills.registry import SkillRegistry
from agentmesh.router.model_router import ModelRouter
from agentmesh.task_graph import TaskGraph

logger = logging.getLogger(__name__)


class AgentMesh:
    """
    AgentMesh 主入口

    Example::

        mesh = AgentMesh.from_env()

        graph = TaskGraph()
        graph.add_node("search", skill="web_search", model="gpt-4o-mini")
        graph.add_node("write",  skill="report_writer", depends_on=["search"])

        result = await mesh.run(
            task="调研 2025 年 AI Agent 市场趋势",
            graph=graph,
        )
        print(result.summary)
    """

    def __init__(
        self,
        session_store: Optional[SessionStore] = None,
        skill_registry: Optional[SkillRegistry] = None,
        model_router: Optional[ModelRouter] = None,
        max_workers: int = 20,
    ):
        self._store = session_store or SessionStore()
        self._registry = skill_registry or SkillRegistry.global_instance()
        self._router = model_router or ModelRouter()
        self._max_workers = max_workers

    @classmethod
    def from_env(cls, max_workers: int = 20) -> "AgentMesh":
        """从环境变量初始化（推荐用于生产）"""
        redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
        store = SessionStore(redis_url=redis_url)
        return cls(session_store=store, max_workers=max_workers)

    def register_skill(self, fn, name: str = None, description: str = ""):
        """动态注册自定义技能"""
        skill_name = name or getattr(fn, "_skill_name", fn.__name__)
        self._registry.register(skill_name, description, fn)
        return self

    async def run(
        self,
        task: str,
        graph: TaskGraph,
        session_prefix: str = "default",
    ) -> CoordinatorResult:
        """
        启动多 Agent 协作任务

        Args:
            task:           高层任务描述（自然语言）
            graph:          TaskGraph 任务图
            session_prefix: Session 命名空间前缀

        Returns:
            CoordinatorResult: 包含所有节点结果和统计信息
        """
        logger.info(f"🚀 AgentMesh 启动 | task={task[:60]}...")

        # 为每个节点自动路由模型（若未显式指定）
        for node in graph.nodes.values():
            if not node.model:
                node.model = self._router.route(node.skill)

        # 构建 Coordinator
        coordinator = Coordinator(
            worker_factory=functools.partial(self._make_worker, session_prefix=session_prefix),
            session_store=self._store,
            max_workers=self._max_workers,
        )

        return await coordinator.run(task, graph)

    def _make_worker(
        self,
        node_name: str,
        skill: str,
        model: str,
        session_store: SessionStore,
        session_prefix: str = "default",
    ) -> Worker:
        return Worker(
            node_name=f"{session_prefix}.{node_name}",
            skill=skill,
            model=model,
            session_store=session_store,
            skill_registry=self._registry,
        )

    # ---- 同步便捷入口 ----

    def run_sync(self, task: str, graph: TaskGraph) -> CoordinatorResult:
        """同步版本（适合脚本/测试场景）"""
        return asyncio.run(self.run(task, graph))
