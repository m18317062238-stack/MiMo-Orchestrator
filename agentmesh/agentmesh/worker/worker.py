"""
Worker — 无状态执行单元
每个 Worker 对应一个独立的 Docker 沙盒 + 模型会话
执行完毕后销毁，不保留任何本地状态
"""

from __future__ import annotations
import asyncio
import logging
import os
import uuid
from typing import Any, Optional

import anthropic

from agentmesh.session.session_store import SessionStore
from agentmesh.skills.registry import SkillRegistry

logger = logging.getLogger(__name__)


class WorkerHarness:
    """
    Agent Harness — 模型适配层
    屏蔽不同模型 API 差异，统一 Worker 调用接口
    """

    MODEL_PROVIDERS = {
        "claude": "anthropic",
        "gpt":    "openai",
        "deepseek": "deepseek",
    }

    def __init__(self, model: str, api_key: Optional[str] = None):
        self.model = model
        self._provider = self._detect_provider(model)
        self._client = self._build_client(api_key)

    def _detect_provider(self, model: str) -> str:
        for prefix, provider in self.MODEL_PROVIDERS.items():
            if model.startswith(prefix):
                return provider
        return "anthropic"  # 默认

    def _build_client(self, api_key: Optional[str]):
        if self._provider == "anthropic":
            return anthropic.AsyncAnthropic(
                api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
            )
        # 其他 provider 的客户端可在此扩展
        return None

    async def complete(self, messages: list[dict], system: str = "") -> str:
        if self._provider == "anthropic":
            resp = await self._client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system,
                messages=messages,
            )
            return resp.content[0].text
        raise NotImplementedError(f"Provider '{self._provider}' 暂未实现")


class Worker:
    """
    Worker — 无状态 Agent 执行单元

    设计原则：
    - 每次任务独立创建，完成后 teardown
    - 上下文通过 SessionStore 传递，不依赖本地内存
    - Docker 沙盒隔离执行环境
    """

    def __init__(
        self,
        node_name: str,
        skill: str,
        model: str,
        session_store: SessionStore,
        skill_registry: Optional[SkillRegistry] = None,
    ):
        self.id = f"worker-{node_name}-{uuid.uuid4().hex[:8]}"
        self.node_name = node_name
        self.skill = skill
        self.model = model
        self._store = session_store
        self._registry = skill_registry or SkillRegistry.global_instance()
        self._harness = WorkerHarness(model)
        self._container_id: Optional[str] = None

        logger.debug(f"🔧 Worker 创建: {self.id} | model={model} | skill={skill}")

    async def execute(
        self,
        task: str,
        instruction: str,
        context: dict[str, Any],
    ) -> Any:
        """
        执行任务
        1. 从 SessionStore 恢复上下文
        2. 调用 Skill 获取工具定义
        3. 调用模型完成任务
        4. 将结果写回 SessionStore
        """
        # 恢复历史上下文
        history = await self._store.load(self.id) or []

        # 构建系统提示
        system = self._build_system_prompt(task, context)

        # 构建消息
        messages = history + [{"role": "user", "content": instruction}]

        # 调用模型
        result = await self._harness.complete(messages, system=system)

        # 将本轮对话写回 SessionStore（云端持久化）
        messages.append({"role": "assistant", "content": result})
        await self._store.save(self.id, messages)

        return result

    def _build_system_prompt(self, task: str, context: dict) -> str:
        lines = [
            f"你是一个专注于 [{self.skill}] 的专业 Agent。",
            f"全局任务: {task}",
            f"你的职责: 仅完成 [{self.skill}] 这一环节，输出结构化结果供下游节点使用。",
        ]
        if context:
            lines.append("\n--- 上游节点输出（可参考）---")
            for node_name, output in context.items():
                lines.append(f"[{node_name}]: {str(output)[:500]}")
        return "\n".join(lines)

    async def teardown(self):
        """
        销毁 Worker 执行环境
        如使用 Docker，则停止并删除容器
        """
        if self._container_id:
            try:
                proc = await asyncio.create_subprocess_exec(
                    "docker", "rm", "-f", self._container_id,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await proc.wait()
                logger.debug(f"🗑️  容器 {self._container_id} 已销毁")
            except Exception as e:
                logger.warning(f"容器销毁失败: {e}")
        logger.debug(f"♻️  Worker {self.id} 已回收")

    def __repr__(self):
        return f"Worker(id={self.id}, skill={self.skill}, model={self.model})"
