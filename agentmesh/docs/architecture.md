# AgentMesh 架构详解

## 设计背景

### 旧范式的问题

在传统单 Agent 架构中，工程师常常需要：

1. **编写大量补丁代码** 弥补模型的短板（记忆管理、工具调用失败重试、上下文压缩）
2. **环境污染** 多个 Agent 共享一个 Python 进程，一个 Agent 崩溃影响全局
3. **模型升级成本极高** 旧模型的补丁代码一旦模型升级就全部失效

### AgentMesh 的破局思路

> "大脑只管发指令，底层的双手全是无状态的独立沙盒，哪怕某个沙盒代码跑崩了、配置冲突了，没关系，直接干掉，新拉起一个干净的沙盒接着干。"
> — 启发自 Anthropic Agent Architecture Blog

---

## 四层架构详解

### 第一层：大脑与沙盒解耦

```
高层任务描述
     ↓
  大脑（Coordinator）
  - 只做规划，不执行
  - 将任务拆解为 TaskGraph
     ↓
  沙盒（Worker Docker 容器）
  - 只做执行，不保状态
  - 执行完毕立即销毁
```

**核心收益**：模型升级时，只需更新 `harness.py` 中的模型调用，无需修改任何业务逻辑。

---

### 第二层：Coordinator 编排

Coordinator 是一个"不干活的指挥官"，它的唯一职责：

1. 接收任务描述
2. 解析 TaskGraph 的拓扑层级
3. 同层并发派发 Worker
4. 跨层串行等待（尊重依赖关系）
5. 聚合结果

```python
# Coordinator 伪代码
for layer in graph.topological_layers():
    # 同层并发
    await asyncio.gather(*[dispatch_worker(node) for node in layer])
```

**关键设计**：最多同时调度 20 个 Worker（遵循 Anthropic SDK 上限），防止 API 速率限制。

---

### 第三层：Session 与 Agent 解耦

| 概念 | 类型 | 说明 |
|------|------|------|
| Agent Template | 静态 | 定义工具列表、模型、系统提示词（类比"类"） |
| Session | 动态 | 承载实际对话历史、中间结果（类比"实例"） |

```python
# Agent Template（静态定义）
worker = Worker(skill="code_review", model="claude-sonnet-4-5")

# Session（动态运行时）
session_id = "task_123.node_review"
history = await store.load(session_id)   # 从 Redis 恢复
result = await worker.execute(task, history=history)
await store.save(session_id, updated_history)  # 写回 Redis
```

---

### 第四层：Memory Store（云端无状态化）

```
本地内存（旧）              Redis（新）
┌──────────────┐           ┌──────────────────────┐
│  Worker A    │           │  Redis               │
│  messages=[] │  →  →  → │  session:worker_a    │
│  （随容器消亡）│           │  session:worker_b    │
└──────────────┘           │  （永久/TTL 可配置）   │
                           └──────────────────────┘
                                     ↑
                           Worker B（新容器）恢复同一上下文
```

**Session 克隆**（回到 Agent 最聪明的瞬间）：
```python
# 将 Agent 在某个历史节点克隆，用于高难度子任务
await store.clone(src_id="task_123.plan", dst_id="task_123.plan_fork_1")
```

---

## 异构模型路由策略

| 任务类型 | 示例技能 | 推荐模型 | 理由 |
|---------|---------|---------|------|
| 复杂推理 | architecture_plan | claude-opus-4 | 最强推理能力 |
| 代码生成 | code_gen, code_review | claude-sonnet-4-5 | 效果/成本平衡 |
| 简单任务 | unit_test, web_search | gpt-4o-mini / deepseek | 成本最低 |

**Token 效率提升原理**：
- 将 70% 的简单子任务路由到低成本模型
- 仅将 30% 的核心推理保留给高成本模型
- 实测综合成本可降低 50-65%

---

## 与 OpenClaw 的对比

| 维度 | OpenClaw | AgentMesh |
|------|---------|-----------|
| Agent 生命周期 | 长期运行（有状态） | 按需创建、立即销毁 |
| 上下文存储 | 本地内存 | Redis（云端） |
| 模型绑定 | 单一模型 | 异构路由 |
| 故障隔离 | 单进程共享 | Docker 容器隔离 |
| 并发能力 | 有限 | DAG 全并发 |
| 模型升级成本 | 高（需重写补丁） | 低（只改 harness） |
