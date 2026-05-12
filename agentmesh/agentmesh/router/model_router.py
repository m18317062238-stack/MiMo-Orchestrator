"""
ModelRouter — 智能模型路由
按任务复杂度自动选择最优模型，最大化 Token 效率
"""

from __future__ import annotations
from enum import Enum
from dataclasses import dataclass


class TaskComplexity(Enum):
    LOW    = "low"     # 简单任务：格式转换、单元测试、文本摘要
    MEDIUM = "medium"  # 中等任务：代码生成、代码审查、信息整合
    HIGH   = "high"    # 复杂任务：架构设计、复杂推理、长链路规划


@dataclass
class ModelConfig:
    model_id: str
    provider: str
    input_cost_per_1m: float   # 美元/百万 tokens
    output_cost_per_1m: float
    context_window: int
    strengths: list[str]


# 模型能力注册表（按实际定价维护）
MODEL_REGISTRY: dict[str, ModelConfig] = {
    "claude-opus-4": ModelConfig(
        model_id="claude-opus-4",
        provider="anthropic",
        input_cost_per_1m=15.0,
        output_cost_per_1m=75.0,
        context_window=200_000,
        strengths=["complex_reasoning", "architecture", "long_context"],
    ),
    "claude-sonnet-4-5": ModelConfig(
        model_id="claude-sonnet-4-5",
        provider="anthropic",
        input_cost_per_1m=3.0,
        output_cost_per_1m=15.0,
        context_window=200_000,
        strengths=["code_gen", "code_review", "balanced"],
    ),
    "gpt-4o-mini": ModelConfig(
        model_id="gpt-4o-mini",
        provider="openai",
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.6,
        context_window=128_000,
        strengths=["simple_tasks", "unit_test", "summarize"],
    ),
    "deepseek-coder": ModelConfig(
        model_id="deepseek-coder",
        provider="deepseek",
        input_cost_per_1m=0.14,
        output_cost_per_1m=0.28,
        context_window=64_000,
        strengths=["code_analysis", "security_scan", "syntax_check"],
    ),
}

# 技能 → 复杂度映射
SKILL_COMPLEXITY: dict[str, TaskComplexity] = {
    # 简单任务 → 小模型
    "unit_test":       TaskComplexity.LOW,
    "syntax_check":    TaskComplexity.LOW,
    "format_convert":  TaskComplexity.LOW,
    "summarize":       TaskComplexity.LOW,
    "web_search":      TaskComplexity.LOW,
    "security_scan":   TaskComplexity.LOW,

    # 中等任务 → 中等模型
    "code_gen":        TaskComplexity.MEDIUM,
    "code_review":     TaskComplexity.MEDIUM,
    "code_rewrite":    TaskComplexity.MEDIUM,
    "pr_generator":    TaskComplexity.MEDIUM,
    "report_writer":   TaskComplexity.MEDIUM,

    # 复杂任务 → 大模型
    "architecture_plan": TaskComplexity.HIGH,
    "code_analysis":     TaskComplexity.HIGH,
    "complex_reasoning": TaskComplexity.HIGH,
}

# 复杂度 → 推荐模型
COMPLEXITY_MODEL_MAP: dict[TaskComplexity, str] = {
    TaskComplexity.LOW:    "gpt-4o-mini",
    TaskComplexity.MEDIUM: "claude-sonnet-4-5",
    TaskComplexity.HIGH:   "claude-opus-4",
}


class ModelRouter:
    """
    智能模型路由器

    根据技能类型自动匹配最优模型，
    在效果与成本之间取得平衡。
    """

    def __init__(self, override_map: dict[str, str] | None = None):
        """
        Args:
            override_map: 手动指定技能→模型映射，优先级最高
                          e.g. {"code_review": "claude-opus-4"}
        """
        self._override = override_map or {}

    def route(self, skill: str, explicit_model: str | None = None) -> str:
        """
        为给定技能选择最优模型

        优先级：显式指定 > 手动覆盖 > 自动路由
        """
        if explicit_model:
            return explicit_model
        if skill in self._override:
            return self._override[skill]

        complexity = SKILL_COMPLEXITY.get(skill, TaskComplexity.MEDIUM)
        return COMPLEXITY_MODEL_MAP[complexity]

    def estimate_cost(
        self,
        skill: str,
        input_tokens: int,
        output_tokens: int,
        model: str | None = None,
    ) -> float:
        """预估 Token 费用（美元）"""
        model_id = self.route(skill, model)
        cfg = MODEL_REGISTRY.get(model_id)
        if not cfg:
            return 0.0
        cost = (
            input_tokens / 1_000_000 * cfg.input_cost_per_1m
            + output_tokens / 1_000_000 * cfg.output_cost_per_1m
        )
        return round(cost, 6)

    def complexity_of(self, skill: str) -> TaskComplexity:
        return SKILL_COMPLEXITY.get(skill, TaskComplexity.MEDIUM)
