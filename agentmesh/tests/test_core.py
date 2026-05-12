"""
AgentMesh 基础测试
"""

import pytest
import asyncio
from agentmesh.task_graph import TaskGraph, NodeStatus
from agentmesh.router.model_router import ModelRouter, TaskComplexity
from agentmesh.session.session_store import SessionStore


# ---- TaskGraph 测试 ----

def test_task_graph_add_nodes():
    graph = TaskGraph()
    graph.add_node("a", skill="web_search")
    graph.add_node("b", skill="code_gen", depends_on=["a"])
    assert len(graph.nodes) == 2
    assert graph.nodes["b"].depends_on == ["a"]


def test_task_graph_topological_layers():
    graph = TaskGraph()
    graph.add_node("a", skill="web_search")
    graph.add_node("b", skill="web_search")
    graph.add_node("c", skill="code_gen", depends_on=["a", "b"])
    graph.add_node("d", skill="report_writer", depends_on=["c"])

    layers = graph.topological_layers()
    assert set(layers[0]) == {"a", "b"}
    assert layers[1] == ["c"]
    assert layers[2] == ["d"]


def test_task_graph_circular_dependency():
    graph = TaskGraph()
    graph.add_node("a", skill="code_gen", depends_on=["b"])
    graph.add_node("b", skill="code_gen", depends_on=["a"])
    with pytest.raises(ValueError, match="循环依赖"):
        graph.topological_layers()


def test_task_graph_missing_dependency():
    graph = TaskGraph()
    graph.add_node("a", skill="code_gen", depends_on=["nonexistent"])
    with pytest.raises(ValueError, match="不存在的节点"):
        graph.validate()


def test_task_graph_chain():
    """测试链式调用"""
    graph = (
        TaskGraph()
        .add_node("search", skill="web_search")
        .add_node("write", skill="report_writer", depends_on=["search"])
    )
    assert len(graph.nodes) == 2


# ---- ModelRouter 测试 ----

def test_router_explicit_model():
    router = ModelRouter()
    assert router.route("web_search", explicit_model="claude-opus-4") == "claude-opus-4"


def test_router_auto_route():
    router = ModelRouter()
    assert router.route("unit_test") == "gpt-4o-mini"           # LOW → 小模型
    assert router.route("code_gen") == "claude-sonnet-4-5"      # MEDIUM
    assert router.route("architecture_plan") == "claude-opus-4"  # HIGH → 大模型


def test_router_override():
    router = ModelRouter(override_map={"code_gen": "claude-opus-4"})
    assert router.route("code_gen") == "claude-opus-4"


def test_router_cost_estimate():
    router = ModelRouter()
    cost = router.estimate_cost("unit_test", input_tokens=1000, output_tokens=500)
    assert cost > 0


# ---- SessionStore 测试（内存降级）----

@pytest.mark.asyncio
async def test_session_store_save_load():
    store = SessionStore(redis_url="redis://nonexistent:9999")  # 强制降级为内存
    messages = [{"role": "user", "content": "hello"}]
    await store.save("test-session", messages)
    loaded = await store.load("test-session")
    assert loaded == messages


@pytest.mark.asyncio
async def test_session_store_clone():
    store = SessionStore(redis_url="redis://nonexistent:9999")
    messages = [{"role": "user", "content": "hello"}]
    await store.save("src", messages)
    ok = await store.clone("src", "dst")
    assert ok
    loaded = await store.load("dst")
    assert loaded == messages


@pytest.mark.asyncio
async def test_session_store_missing():
    store = SessionStore(redis_url="redis://nonexistent:9999")
    result = await store.load("does-not-exist")
    assert result is None
