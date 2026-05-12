"""
示例：代码重构流水线
演示异构模型协作 + 并发扫描 + 汇总生成 PR

运行方式：
    python examples/refactor_pipeline.py
"""

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentmesh import AgentMesh, TaskGraph

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)


async def refactor_codebase(repo_path: str, target_modules: list[str] | None = None):
    """
    多 Agent 代码重构流水线

    架构：
    ┌─ scan_tech_debt (DeepSeek) ─┐
    ├─ scan_security  (GPT-mini)  ─┼─→ plan_refactor (Claude Opus)
    └─────────────────────────────┘
                                       ↓ (并发)
              refactor_auth / refactor_api / refactor_db / refactor_cache
                         (Claude Sonnet — 中等模型)
                                       ↓
                          generate_pr (Claude Sonnet)
    """
    modules = target_modules or ["auth", "api", "db", "cache"]
    mesh = AgentMesh.from_env()

    graph = TaskGraph()

    # 第一层：并发扫描（用小模型节省 Token）
    graph.add_node(
        "scan_tech_debt",
        skill="code_analysis",
        model="deepseek-coder",
        metadata={"repo_path": repo_path},
    )
    graph.add_node(
        "scan_security",
        skill="security_scan",
        model="gpt-4o-mini",
        metadata={"repo_path": repo_path},
    )

    # 第二层：规划重构方案（用大模型做复杂推理）
    graph.add_node(
        "plan_refactor",
        skill="architecture_plan",
        model="claude-opus-4",
        depends_on=["scan_tech_debt", "scan_security"],
    )

    # 第三层：并发重构各模块（中等模型 + 并行）
    for module in modules:
        graph.add_node(
            f"refactor_{module}",
            skill="code_rewrite",
            model="claude-sonnet-4-5",
            depends_on=["plan_refactor"],
            metadata={"module": module},
        )

    # 第四层：汇总生成 PR
    graph.add_node(
        "generate_pr",
        skill="pr_generator",
        model="claude-sonnet-4-5",
        depends_on=[f"refactor_{m}" for m in modules],
    )

    print(f"\n🚀 开始重构: {repo_path}")
    print(f"📦 目标模块: {modules}")
    print(f"📊 任务节点总数: {len(graph.nodes)}\n")

    result = await mesh.run(
        task=f"对代码仓库 {repo_path} 进行全面重构，消除技术债务，提升代码质量",
        graph=graph,
        session_prefix="refactor",
    )

    print(result.summary)
    return result


if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else "./my_project"
    asyncio.run(refactor_codebase(repo))
