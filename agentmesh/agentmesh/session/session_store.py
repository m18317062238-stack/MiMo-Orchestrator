"""
SessionStore — 第四层：云端无状态会话存储
将 Agent 上下文从本地内存搬到 Redis，实现任意节点恢复
"""

from __future__ import annotations
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class SessionStore:
    """
    云端 Session 存储（Redis 后端）

    设计意图：
    - Agent 本身是无状态的静态模板
    - 所有对话历史、中间结果存于 Redis
    - Worker 销毁后，新 Worker 可从相同 session_id 恢复完整上下文
    """

    def __init__(self, redis_url: str = "redis://localhost:6379", ttl: int = 3600):
        self._url = redis_url
        self._ttl = ttl
        self._client = None
        self._fallback: dict = {}   # Redis 不可用时的内存降级

    async def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import redis.asyncio as aioredis
            self._client = aioredis.from_url(self._url, decode_responses=True)
            await self._client.ping()
            logger.info("✅ Redis 连接成功")
        except Exception as e:
            logger.warning(f"⚠️  Redis 不可用，降级为内存存储: {e}")
            self._client = None
        return self._client

    async def save(self, session_id: str, messages: list[dict]) -> bool:
        """持久化对话历史"""
        payload = json.dumps(messages, ensure_ascii=False)
        client = await self._get_client()
        if client:
            try:
                await client.setex(f"session:{session_id}", self._ttl, payload)
                return True
            except Exception as e:
                logger.warning(f"Redis 写入失败: {e}")
        # 内存降级
        self._fallback[session_id] = messages
        return True

    async def load(self, session_id: str) -> Optional[list[dict]]:
        """恢复对话历史"""
        client = await self._get_client()
        if client:
            try:
                raw = await client.get(f"session:{session_id}")
                if raw:
                    return json.loads(raw)
            except Exception as e:
                logger.warning(f"Redis 读取失败: {e}")
        return self._fallback.get(session_id)

    async def delete(self, session_id: str):
        """清除 Session"""
        client = await self._get_client()
        if client:
            await client.delete(f"session:{session_id}")
        self._fallback.pop(session_id, None)

    async def clone(self, src_id: str, dst_id: str) -> bool:
        """
        克隆 Session — 将 Agent 恢复到历史某个"聪明瞬间"
        类似操作系统的进程 Fork
        """
        messages = await self.load(src_id)
        if messages is None:
            return False
        await self.save(dst_id, messages)
        logger.info(f"📋 Session 克隆: {src_id} → {dst_id}")
        return True
