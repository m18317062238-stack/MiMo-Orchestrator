"""
Coordinator — 协调者层
不执行任务，只做任务拆解和 Worker 调度
最多同时调度 MAX_WORKERS 个 Worker
"""

from __future__ import annotations
import asyncio
import logging
import time
from typing import TYPE_CHECKING

from agentmesh.task_graph import TaskGraph, TaskNode, NodeStatus

if TYPE_CHECKING:
    from agentmesh.worker.worker import Worker
    from agentmesh.session.session_store import SessionStore

logger = logging.getLogger(__name__)

MAX_WORKERS = 20  # 遵循 Anthropic SDK 上限


class CoordinatorResult:
    def __init__(self, task: str, nodes: dict[str, TaskNode], elapsed: float):
        self.task = task
        self.nodes = nodes
        self.elapsed = elapsed

    @property
    def summary(self) -> str:
        done = [n for n in self.nodes.values() if n.status == NodeStatus.DONE]
        failed = [n for n in self.nodes.values() if n.status == NodeStatus.FAILED]
        lines = [
            f"✅ 任务完成: {self.task}",
            f"⏱️  耗时: {self.elapsed:.1f}s",
            f"📊 节点统计: {len(done)} 成功 / {len(failed)} 失败 / {len(self.nodes)} 总计",
        ]
        if done:
            lines.append("\n--- 各节点输出 ---")
            for n in done:
                lines.append(f"[{n.name}] {str(n.result)[:200]}")
        return "\n".join(lines)


class Coordinator:
    """
    Coordinator — 任务拆解与 Worker 调度器

    核心职责：
    1. 接收高层任务描述
    2. 将 TaskGraph 按拓扑层分组
    3. 同层并发派发给 Worker，跨层串行等待
    4. 收集结果，失败时自动重试或跳过
    """

    def __init__(
        self,
        worker_factory,          # Callable[[], Worker]
        session_store: "SessionStore",
        max_workers: int = MAX_WORKERS,
    ):
        self._worker_factory = worker_factory
        self._session_store = session_store
        self._max_workers = max_workers
        self._semaphore = asyncio.Semaphore(max_workers)

    async def run(self, task: str, graph: TaskGraph) -> CoordinatorResult:
        graph.validate()
        layers = graph.topological_layers()
        start = time.monotonic()

        logger.info(f"🎯 Coordinator 开始调度 | 任务: {task} | 共 {len(graph.nodes)} 个节点")

        for layer_idx, layer in enumerate(layers):
            logger.info(f"📋 第 {layer_idx + 1} 层 | 并发节点: {layer}")
            await asyncio.gather(*[
                self._dispatch(task, graph.nodes[name], graph.nodes)
                for name in layer
            ])

        elapsed = time.monotonic() - start
        return CoordinatorResult(task, graph.nodes, elapsed)

    async def _dispatch(
        self,
        global_task: str,
        node: TaskNode,
        all_nodes: dict[str, TaskNode],
    ):
        """为单个节点分配 Worker 并执行（带重试）"""
        context = self._build_context(node, all_nodes)

        for attempt in range(node.retry + 1):
            async with self._semaphore:
                worker = self._worker_factory(
                    node_name=node.name,
                    skill=node.skill,
                    model=node.model,
                    session_store=self._session_store,
                )
                try:
                    node.status = NodeStatus.RUNNING
                    result = await asyncio.wait_for(
                        worker.execute(
                            task=global_task,
                            instruction=f"[{node.name}] {node.skill}: {global_task}",
                            context=context,
                        ),
                        timeout=node.timeout,
                    )
                    node.result = result
                    node.status = NodeStatus.DONE
                    logger.info(f"✅ [{node.name}] 完成")
                    return
                except asyncio.TimeoutError:
                    logger.warning(f"⏰ [{node.name}] 超时 (attempt {attempt + 1})")
                except Exception as e:
                    logger.warning(f"❌ [{node.name}] 失败: {e} (attempt {attempt + 1})")
                    node.error = e
                finally:
                    # Worker 执行完毕后销毁容器（无状态化关键）
                    await worker.teardown()

        node.status = NodeStatus.FAILED
        logger.error(f"💥 [{node.name}] 所有重试均失败")

    def _build_context(
        self,
        node: TaskNode,
        all_nodes: dict[str, TaskNode],
    ) -> dict:
        """汇集上游节点输出作为当前节点的上下文"""
        upstream = {}
        for dep_name in node.depends_on:
            dep = all_nodes.get(dep_name)
            if dep and dep.status == NodeStatus.DONE:
                upstream[dep_name] = dep.result
        return upstream
