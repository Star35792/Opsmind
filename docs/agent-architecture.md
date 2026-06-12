# Agent 架构详细设计

## 架构概览

```
┌─────────────────────────────────────────────────────────────┐
│                      用户交互层                              │
│                  (Vue 3 + WebSocket 实时通信)                 │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    Agent 编排层                              │
│          (LangGraph 状态机 + 工作流引擎)                      │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ 网络 Agent    │  │ 系统 Agent    │  │ DevOps Agent │      │
│  │ NetworkOps   │  │ SystemOps    │  │ DevOpsAgent  │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │            Agent 协作管理器                       │      │
│  │   - 任务分解与分配                                 │      │
│  │   - 结果汇聚与综合                                 │      │
│  │   - 冲突检测与解决                                 │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    工具执行层                                │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │  SSH     │  │ NetConf  │  │ REST API │  │ 自定义   │  │
│  │  Tool    │  │  Tool    │  │  Tool    │  │  Tool    │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    知识增强层                                │
│          (Qdrant 向量库 + RAG 检索)                          │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │  运维知识库                                       │      │
│  │  - 设备手册 / 配置模板 / 故障案例                 │      │
│  │  - 最佳实践 / 操作规程                            │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

## 核心 Agent 设计

### 1. NetworkOps Agent (网络运维 Agent)

**职责范围：**
- 网络设备巡检（交换机、路由器、防火墙）
- 配置备份与版本管理
- 网络拓扑发现与可视化
- 故障诊断与修复建议
- 性能监控与容量规划

**状态机设计：**

```python
class NetworkAgentState(TypedDict):
    # 用户输入
    user_query: str
    task_type: Literal["inspection", "config", "troubleshoot", "monitor"]

    # 执行上下文
    target_devices: List[str]
    credentials: Dict[str, str]

    # 工作状态
    current_step: str
    tool_calls: List[ToolCall]
    tool_results: List[ToolResult]

    # 知识检索
    relevant_knowledge: List[Document]

    # 输出
    analysis: str
    recommendations: List[str]
    actions_taken: List[Action]

    # 元数据
    confidence_score: float
    needs_human_review: bool
```

**状态转移图：**

```
START
  ↓
[理解任务] → 分析用户意图，识别设备类型和操作类型
  ↓
[检索知识] → 从向量库检索相关配置模板、故障案例
  ↓
[选择工具] → 根据设备类型选择 SSH/NetConf/SNMP 工具
  ↓
[执行操作] → 调用工具执行网络操作
  ↓
[分析结果] → 解析设备输出，提取关键信息
  ↓
[生成建议] → 结合知识库生成修复建议或巡检报告
  ↓
END
```

**关键工具能力：**

| 工具 | 功能 | 支持设备 |
|------|------|----------|
| `ssh_execute` | 执行 CLI 命令 | Cisco/Huawei/H3C/Juniper |
| `netconf_get` | NetConf 配置获取 | 支持 NetConf 的设备 |
| `snmp_query` | SNMP 数据采集 | 所有支持 SNMP 的设备 |
| `ping_test` | 网络连通性测试 | 通用 |
| `config_diff` | 配置差异对比 | 通用 |

**Prompt 模板示例：**

```python
NETWORK_TROUBLESHOOT_PROMPT = """
你是一名经验丰富的网络工程师，持有 HCIE-DataCom 认证。

用户问题：{user_query}

目标设备：{target_devices}
设备类型：{device_types}

相关知识点：
{relevant_knowledge}

已收集信息：
{collected_data}

请分析故障原因并提供：
1. 根因分析（可能的故障点）
2. 诊断步骤（需要进一步收集的信息）
3. 修复方案（分步骤的操作指南）
4. 预防措施（避免再次发生的建议）

注意：
- 所有操作需确认用户授权后执行
- 高风险操作需要二次确认
- 提供回滚方案
"""
```

### 2. SystemOps Agent (系统运维 Agent)

**职责范围：**
- 服务器健康检查（CPU/内存/磁盘/网络）
- 日志分析与异常检测
- 服务状态监控与自动恢复
- 性能瓶颈识别与优化建议
- 安全漏洞扫描与修复

**状态机设计：**

```python
class SystemAgentState(TypedDict):
    user_query: str
    task_type: Literal["health_check", "log_analysis", "service_manage", "performance"]

    target_hosts: List[str]
    os_type: Literal["linux", "windows", "mixed"]

    # 监控数据
    metrics: Dict[str, Any]
    logs: List[LogEntry]

    # 分析结果
    anomalies: List[Anomaly]
    root_cause: str

    # 输出
    report: str
    actions: List[SystemAction]
```

**核心能力：**

| 模块 | 功能 | 实现方式 |
|------|------|----------|
| **日志分析** | 多格式日志解析、模式识别、异常检测 | 正则表达式 + LLM 分析 |
| **性能监控** | 实时指标采集、阈值告警、趋势分析 | Prometheus + 自定义查询 |
| **服务管理** | 服务启停、状态检查、依赖分析 | systemd/Windows Service API |
| **安全扫描** | 漏洞检测、配置审计、合规检查 | OpenSCAP + 自定义规则 |

**日志分析 Pipeline：**

```
原始日志 → 预处理 → 结构化 → 异常检测 → 根因分析 → 告警/报告
    ↓         ↓         ↓          ↓          ↓
 [归一化]  [字段提取] [模式匹配] [ML检测]  [知识库匹配]
```

### 3. DevOps Agent (DevOps Agent)

**职责范围：**
- CI/CD 流程管理
- 容器编排与调度
- 环境配置管理
- 部署自动化
- 告警处理与自动化响应

**状态机设计：**

```python
class DevOpsAgentState(TypedDict):
    user_query: str
    task_type: Literal["deploy", "rollback", "scale", "alert", "config"]

    # 部署信息
    application: str
    environment: Literal["dev", "staging", "prod"]
    version: str

    # 资源状态
    containers: List[ContainerInfo]
    services: List[ServiceInfo]

    # 告警信息
    alert: Optional[Alert]

    # 执行计划
    plan: List[DeploymentStep]
    rollback_plan: List[DeploymentStep]

    # 输出
    execution_log: List[ExecutionRecord]
    status: DeploymentStatus
```

**CI/CD 集成：**

```python
class CICDIntegration:
    """CI/CD 平台集成"""

    platforms = {
        "jenkins": JenkinsClient,
        "gitlab": GitLabCIClient,
        "github": GitHubActionsClient,
        "azure": AzureDevOpsClient,
    }

    async def trigger_pipeline(
        self,
        platform: str,
        pipeline_name: str,
        parameters: Dict[str, Any]
    ) -> str:
        """触发 CI/CD 流水线"""
        client = self.platforms[platform]()
        return await client.trigger(pipeline_name, parameters)

    async def get_pipeline_status(self, run_id: str) -> PipelineStatus:
        """获取流水线状态"""
        pass

    async def cancel_pipeline(self, run_id: str) -> bool:
        """取消流水线"""
        pass
```

**告警处理自动化：**

```
告警接收 → 去重降噪 → 根因分类 → 自动化响应 → 执行验证
    ↓          ↓           ↓            ↓           ↓
 [Webhook]  [指纹算法]  [规则匹配]   [执行Playbook] [状态检查]
```

**自动化响应规则示例：**

```yaml
- name: high_cpu_auto_scale
  condition:
    metric: cpu_usage
    threshold: 80
    duration: 5m
  actions:
    - type: scale_out
      target: "{{ application }}"
      count: 1
    - type: notify
      channel: slack
      message: "自动扩容：{{ application }} CPU 使用率 {{ value }}%"

- name: service_restart_on_crash
  condition:
    alert_type: service_down
    service_criticality: high
  actions:
    - type: restart_service
      service: "{{ service_name }}"
    - type: notify
      channel: pagerduty
```

## Agent 协作机制

### 1. 任务分解与分配

**编排器架构：**

```python
class AgentOrchestrator:
    """Agent 编排器"""

    def __init__(self):
        self.agents = {
            "network": NetworkOpsAgent(),
            "system": SystemOpsAgent(),
            "devops": DevOpsAgent(),
        }
        self.llm = get_llm_client()

    async def process_request(self, user_query: str) -> Response:
        """处理用户请求"""

        # 1. 意图识别
        intent = await self.classify_intent(user_query)

        # 2. 任务分解
        subtasks = await self.decompose_task(user_query, intent)

        # 3. Agent 分配
        assignments = self.assign_agents(subtasks)

        # 4. 并行执行
        results = await self.execute_parallel(assignments)

        # 5. 结果汇聚
        final_response = await self.synthesize_results(results)

        return final_response

    async def decompose_task(
        self,
        query: str,
        intent: Intent
    ) -> List[SubTask]:
        """使用 LLM 分解复杂任务"""

        prompt = f"""
        用户请求：{query}
        意图类型：{intent.type}

        请将此请求分解为具体的子任务，并标注每个子任务应由哪个 Agent 处理：
        - network: 网络相关操作
        - system: 系统相关操作
        - devops: DevOps 相关操作

        输出 JSON 格式：
        {{
          "subtasks": [
            {{
              "description": "子任务描述",
              "agent": "network|system|devops",
              "dependencies": ["依赖的子任务ID"],
              "priority": 1-10
            }}
          ]
        }}
        """

        response = await self.llm.generate(prompt)
        return parse_subtasks(response)
```

### 2. 结果汇聚策略

```python
class ResultSynthesizer:
    """结果汇聚器"""

    async def synthesize(
        self,
        results: List[AgentResult]
    ) -> FinalResponse:
        """汇聚多个 Agent 的结果"""

        # 1. 去重和去冲突
        deduplicated = self.deduplicate(results)

        # 2. 优先级排序
        prioritized = self.prioritize(deduplicated)

        # 3. 生成综合报告
        report = await self.generate_report(prioritized)

        # 4. 提取关键行动项
        actions = self.extract_actions(prioritized)

        return FinalResponse(
            summary=report,
            actions=actions,
            details=results,
            confidence=self.calculate_confidence(results)
        )
```

### 3. 冲突检测与解决

**冲突类型：**

| 类型 | 描述 | 解决策略 |
|------|------|----------|
| **资源冲突** | 多个 Agent 竞争同一资源 | 资源锁 + 队列调度 |
| **操作冲突** | 对同一目标执行相反操作 | 优先级判断 + 用户确认 |
| **知识冲突** | 不同知识来源给出矛盾建议 | 时效性权重 + 来源可信度 |
| **时序冲突** | 依赖关系未满足就执行 | DAG 拓扑排序 |

**冲突解决流程：**

```python
class ConflictResolver:
    """冲突解决器"""

    async def detect_conflicts(
        self,
        actions: List[Action]
    ) -> List[Conflict]:
        """检测操作之间的冲突"""

        conflicts = []

        for i, action_a in enumerate(actions):
            for action_b in actions[i+1:]:
                if self.are_conflicting(action_a, action_b):
                    conflicts.append(Conflict(
                        action_a=action_a,
                        action_b=action_b,
                        type=self.classify_conflict(action_a, action_b)
                    ))

        return conflicts

    async def resolve(
        self,
        conflict: Conflict
    ) -> Resolution:
        """解决冲突"""

        if conflict.type == "resource":
            # 资源冲突：加锁顺序执行
            return Resolution(
                strategy="sequential",
                order=self.determine_order([conflict.action_a, conflict.action_b])
            )

        elif conflict.type == "operation":
            # 操作冲突：用户确认
            return Resolution(
                strategy="user_confirm",
                message="检测到操作冲突，请选择执行方案"
            )

        elif conflict.type == "knowledge":
            # 知识冲突：取最新或可信度高的
            return Resolution(
                strategy="priority",
                winner=self.select_by_confidence([conflict.action_a, conflict.action_b])
            )
```

## 状态持久化

**PostgreSQL 表结构：**

```sql
-- Agent 会话表
CREATE TABLE agent_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    agent_type VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    state JSONB NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Agent 操作日志
CREATE TABLE agent_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES agent_sessions(id),
    action_type VARCHAR(100) NOT NULL,
    target VARCHAR(255),
    parameters JSONB,
    result JSONB,
    duration_ms INTEGER,
    timestamp TIMESTAMP DEFAULT NOW()
);

-- 工具调用记录
CREATE TABLE tool_calls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action_id UUID REFERENCES agent_actions(id),
    tool_name VARCHAR(100) NOT NULL,
    input JSONB NOT NULL,
    output JSONB,
    success BOOLEAN,
    error_message TEXT,
    timestamp TIMESTAMP DEFAULT NOW()
);
```

## 安全与权限

### 1. 权限分级

| 角色 | 权限范围 | 示例操作 |
|------|----------|----------|
| **查看者** | 只读访问 | 查看设备状态、日志 |
| **操作员** | 低风险操作 | 配置备份、服务重启 |
| **工程师** | 中风险操作 | 配置变更、服务部署 |
| **管理员** | 所有操作 | 系统配置、用户管理 |

### 2. 操作审批流程

```python
class ActionApproval:
    """操作审批"""

    APPROVAL_RULES = {
        "config_change": {
            "risk_level": "medium",
            "requires_approval": True,
            "approvers": ["engineer", "admin"],
            "timeout_minutes": 30
        },
        "service_restart": {
            "risk_level": "low",
            "requires_approval": False,
            "auto_approve_after": "5m"
        },
        "system_reboot": {
            "risk_level": "high",
            "requires_approval": True,
            "approvers": ["admin"],
            "timeout_minutes": 60
        }
    }

    async def check_approval_needed(
        self,
        action: Action
    ) -> ApprovalRequirement:
        """检查操作是否需要审批"""

        rule = self.APPROVAL_RULES.get(action.type)

        if not rule:
            return ApprovalRequirement(approval_needed=False)

        return ApprovalRequirement(
            approval_needed=rule["requires_approval"],
            approvers=rule.get("approvers", []),
            timeout=rule.get("timeout_minutes", 30)
        )
```

### 3. 敏感信息保护

```python
class SecretManager:
    """敏感信息管理"""

    def __init__(self):
        self.vault_client = hvac.Client(url=VAULT_URL)

    async def get_credential(
        self,
        user_id: str,
        device_id: str
    ) -> Credential:
        """获取设备凭证"""

        # 从 Vault 获取加密凭证
        secret = self.vault_client.secrets.kv.v2.read_secret_version(
            path=f"users/{user_id}/devices/{device_id}"
        )

        return Credential(
            username=secret["username"],
            password=secret["password"],
            # 凭证只在内存中短暂存在
            ttl_seconds=300
        )

    async def store_credential(
        self,
        user_id: str,
        device_id: str,
        credential: Credential
    ):
        """存储设备凭证（加密）"""

        self.vault_client.secrets.kv.v2.create_or_update_secret(
            path=f"users/{user_id}/devices/{device_id}",
            secret={
                "username": credential.username,
                "password": credential.password
            }
        )
```

## 性能优化

### 1. 响应流式输出

```python
from fastapi import WebSocket

class StreamingAgent:
    """支持流式输出的 Agent"""

    async def execute_with_streaming(
        self,
        websocket: WebSocket,
        state: AgentState
    ):
        """执行并实时推送进度"""

        await websocket.send_json({
            "type": "status",
            "message": "正在分析任务..."
        })

        # 检索知识
        knowledge = await self.retrieve_knowledge(state)
        await websocket.send_json({
            "type": "knowledge",
            "count": len(knowledge),
            "sources": [k.source for k in knowledge]
        })

        # 调用工具
        async for tool_result in self.execute_tools(state):
            await websocket.send_json({
                "type": "tool_result",
                "tool": tool_result.tool_name,
                "status": "success" if tool_result.success else "failed"
            })

        # 生成结果
        result = await self.generate_result(state)
        await websocket.send_json({
            "type": "result",
            "content": result
        })
```

### 2. 缓存策略

```python
class AgentCache:
    """Agent 缓存管理"""

    def __init__(self, redis: Redis):
        self.redis = redis

    @cache(ttl=300, key="knowledge:{query_hash}")
    async def get_knowledge(self, query: str) -> List[Document]:
        """缓存知识检索结果"""
        pass

    @cache(ttl=600, key="device_status:{device_id}")
    async def get_device_status(self, device_id: str) -> DeviceStatus:
        """缓存设备状态"""
        pass
```

## 监控与可观测性

### Prometheus 指标

```python
from prometheus_client import Counter, Histogram, Gauge

# Agent 执行计数
AGENT_EXECUTIONS = Counter(
    'agent_executions_total',
    'Agent 执行次数',
    ['agent_type', 'status']
)

# 执行延迟
AGENT_LATENCY = Histogram(
    'agent_execution_latency_seconds',
    'Agent 执行延迟',
    ['agent_type'],
    buckets=[1, 5, 10, 30, 60, 120, 300]
)

# 工具调用次数
TOOL_CALLS = Counter(
    'tool_calls_total',
    '工具调用次数',
    ['tool_name', 'success']
)

# LLM Token 消耗
LLM_TOKENS = Counter(
    'llm_tokens_total',
    'LLM Token 消耗',
    ['model', 'type']  # type: input/output
)
```

## 下一步

- [工具集成方案](./tool-integration.md) - 运维工具集成实现细节
- [知识库 RAG 设计](./rag-design.md) - 知识库 RAG 系统设计
- [工作流引擎设计](./workflow-engine.md) - 工作流引擎设计
