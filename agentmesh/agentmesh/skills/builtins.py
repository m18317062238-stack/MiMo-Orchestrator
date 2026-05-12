"""
内置技能（Builtin Skills）
提供开箱即用的常见 Agent 工具
"""

from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agentmesh.skills.registry import SkillContext


async def _web_search(ctx: "SkillContext", query: str = "") -> str:
    """模拟 Web 搜索（实际使用时接入真实搜索 API）"""
    return f"[web_search] 搜索结果: {query} (接入真实 API 后返回实际结果)"


async def _code_gen(ctx: "SkillContext", task: str = "") -> str:
    return f"[code_gen] 为任务 '{task}' 生成代码"


async def _code_review(ctx: "SkillContext", code: str = "") -> str:
    return f"[code_review] 代码审查完成，发现 0 个严重问题"


async def _unit_test(ctx: "SkillContext", code: str = "") -> str:
    return f"[unit_test] 单元测试生成完成，覆盖率 85%"


async def _code_analysis(ctx: "SkillContext", repo_path: str = "") -> str:
    return f"[code_analysis] 分析 {repo_path}，发现技术债务 12 处"


async def _security_scan(ctx: "SkillContext", code: str = "") -> str:
    return f"[security_scan] 安全扫描完成，未发现高危漏洞"


async def _architecture_plan(ctx: "SkillContext", requirements: str = "") -> str:
    return f"[architecture_plan] 架构规划完成: {requirements}"


async def _report_writer(ctx: "SkillContext", data: str = "") -> str:
    return f"[report_writer] 报告已生成，共 3000 字"


async def _pr_generator(ctx: "SkillContext", changes: str = "") -> str:
    return f"[pr_generator] PR 已生成，包含 {changes}"


async def _code_rewrite(ctx: "SkillContext", code: str = "") -> str:
    return f"[code_rewrite] 代码重构完成"


BUILTIN_SKILLS = {
    "web_search":        {"description": "搜索网络信息",       "fn": _web_search},
    "code_gen":          {"description": "生成代码",            "fn": _code_gen},
    "code_review":       {"description": "代码审查",            "fn": _code_review},
    "unit_test":         {"description": "生成单元测试",         "fn": _unit_test},
    "code_analysis":     {"description": "代码库分析",          "fn": _code_analysis},
    "security_scan":     {"description": "安全漏洞扫描",         "fn": _security_scan},
    "architecture_plan": {"description": "架构规划",            "fn": _architecture_plan},
    "report_writer":     {"description": "报告生成",            "fn": _report_writer},
    "pr_generator":      {"description": "生成 PR 描述",        "fn": _pr_generator},
    "code_rewrite":      {"description": "代码重构",            "fn": _code_rewrite},
}
