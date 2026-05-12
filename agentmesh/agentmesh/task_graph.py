"""
TaskGraph — 有向无环图任务定义
支持并发节点、依赖关系、节点级模型与技能配置
"""

from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class NodeStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class TaskNode:
    """单个任务节点"""
    name: str
    skill: str
    model: str = "claude-sonnet-4-5"
    depends_on: list[str] = field(default_factory=list)
    timeout: int = 300          # 秒
    retry: int = 2
    metadata: dict = field(default_factory=dict)

    # 运行时状态（不参与构造）
    status: NodeStatus = field(default=NodeStatus.PENDING, init=False)
    result: Any = field(default=None, init=False)
    error: Optional[Exception] = field(default=None, init=False)


class TaskGraph:
    """
    DAG 任务图 — 定义多 Agent 协作流程

    Example::

        graph = TaskGraph()
        graph.add_node("search", skill="web_search", model="gpt-4o-mini")
        graph.add_node("write",  skill="report_writer", model="claude-opus-4",
                       depends_on=["search"])
    """

    def __init__(self):
        self._nodes: dict[str, TaskNode] = {}

    def add_node(
        self,
        name: str,
        skill: str,
        model: str = "claude-sonnet-4-5",
        depends_on: Optional[list[str]] = None,
        timeout: int = 300,
        retry: int = 2,
        **metadata,
    ) -> "TaskGraph":
        node = TaskNode(
            name=name,
            skill=skill,
            model=model,
            depends_on=depends_on or [],
            timeout=timeout,
            retry=retry,
            metadata=metadata,
        )
        self._nodes[name] = node
        return self  # 支持链式调用

    @property
    def nodes(self) -> dict[str, TaskNode]:
        return self._nodes

    def topological_layers(self) -> list[list[str]]:
        """
        按依赖关系分层，同层节点可并发执行

        Returns:
            list[list[str]]: 每层节点名称列表
        """
        in_degree = {n: set(node.depends_on) for n, node in self._nodes.items()}
        layers: list[list[str]] = []

        while in_degree:
            # 找到当前无依赖的节点
            ready = [n for n, deps in in_degree.items() if not deps]
            if not ready:
                raise ValueError("TaskGraph 存在循环依赖，请检查 depends_on 配置")
            layers.append(ready)
            for n in ready:
                del in_degree[n]
            # 从剩余节点的依赖中移除已完成节点
            for deps in in_degree.values():
                deps -= set(ready)

        return layers

    def validate(self):
        """校验图的合法性"""
        for name, node in self._nodes.items():
            for dep in node.depends_on:
                if dep not in self._nodes:
                    raise ValueError(f"节点 '{name}' 依赖了不存在的节点 '{dep}'")
        self.topological_layers()  # 检测循环依赖
        return self

    def __repr__(self):
        return f"TaskGraph(nodes={list(self._nodes.keys())})"
