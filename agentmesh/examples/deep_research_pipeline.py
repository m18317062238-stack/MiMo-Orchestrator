"""
示例：深度调研并发流程
类 Deep Research — 多节点并发搜索 + 汇总生成报告

运行方式：
    python examples/deep_research_pipeline.py "AI Agent 2025 市场趋势"
"""

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentmesh import AgentMesh, TaskGraph

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


RESEARCH_DIMENSIONS = [
    ("market_size",     "市场规模与增长趋势"),
    ("competitors",     "主要竞争对手分析"),
    ("tech_trends",     "核心技术发展趋势"),
    ("user_needs",      "用户痛点与需求"),
    ("policy",          "政策法规与合规要求"),
    ("investment",      "融资与投资热点"),
]


async def deep_research(topic: str) -> str:
    """
    并发多维度调研 → 综合报告

    架构（每个维度一个 Worker，全部并发）：

    search_market_size ──┐
    search_competitors ──┤
    search_tech_trends ──┼──→ synthesize (Claude Opus)
    search_user_needs  ──┤
    search_policy      ──┤
    search_investment  ──┘
    """
    mesh = AgentMesh.from_env()
    graph = TaskGraph()

    # 第一层：并发搜索各维度（全部用小模型，节省成本）
    node_names = []
    for dim_key, dim_label in RESEARCH_DIMENSIONS:
        name = f"search_{dim_key}"
        graph.add_node(
            name,
            skill="web_search",
            model="gpt-4o-mini",   # 搜索用小模型
            metadata={"dimension": dim_label, "topic": topic},
        )
        node_names.append(name)

    # 第二层：大模型综合分析（汇总所有搜索结果）
    graph.add_node(
        "synthesize",
        skill="report_writer",
        model="claude-opus-4",    # 综合推理用大模型
        depends_on=node_names,
    )

    print(f"\n🔍 开始深度调研: {topic}")
    print(f"📊 并发搜索维度: {len(RESEARCH_DIMENSIONS)} 个\n")

    result = await mesh.run(
        task=f"对主题「{topic}」进行全面深度调研，从多个维度收集信息并综合分析",
        graph=graph,
        session_prefix="research",
    )

    print(result.summary)
    return result


if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "AI Agent 2025 市场趋势"
    asyncio.run(deep_research(topic))
