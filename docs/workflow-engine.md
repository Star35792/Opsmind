# 工作流引擎设计

## 概览

本文档设计 IT Manager 平台的工作流引擎，支持可视化编排、执行和监控运维流程。

## 架构设计

```
┌─────────────────────────────────────────────────────────────┐
│                    工作流设计器                              │
│          (Vue 3 + 拖拽式流程编排)                            │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    工作流引擎                                │
│          (Workflow Engine + Task Scheduler)                 │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │          工作流执行器                              │      │
│  │   - 解析 DAG                                      │      │
│  │   - 调度任务                                      │      │
│  │   - 状态管理                                      │      │
│  │   - 错误处理                                      │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    任务执行层                                │
│          (Task Workers + Tool Integration)                  │
└─────────────────────────────────────────────────────────────┘
```

## 核心模型设计

### 1. 工作流定义模型

```python
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from enum import Enum
from datetime import datetime


class TaskType(str, Enum):
    """任务类型"""
    AGENT = "agent"              # Agent 任务
    TOOL = "tool"                # 工具任务
    CONDITION = "condition"      # 条件分支
    PARALLEL = "parallel"        # 并行执行
    LOOP = "loop"                # 循环
    DELAY = "delay"              # 延迟
    HUMAN_INPUT = "human_input"  # 人工输入
    WEBHOOK = "webhook"          # Webhook 触发
    SUB_WORKFLOW = "sub_workflow"  # 子工作流


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class WorkflowStatus(str, Enum):
    """工作流状态"""
    DRAFT = "draft"
    PUBLISHED = "published"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskDefinition(BaseModel):
    """任务定义"""
    id: str
    name: str
    type: TaskType
    description: Optional[str] = None

    # 任务配置
    config: Dict[str, Any] = Field(default_factory=dict)

    # 依赖关系
    dependencies: List[str] = Field(default_factory=list)

    # 条件分支
    conditions: Optional[Dict[str, Any]] = None

    # 重试策略
    retry_policy: Optional[Dict[str, Any]] = None

    # 超时设置
    timeout: Optional[int] = None  # 秒

    # 位置信息（用于前端显示）
    position: Optional[Dict[str, float]] = None


class WorkflowDefinition(BaseModel):
    """工作流定义"""
    id: str
    name: str
    description: Optional[str] = None
    version: str = "1.0.0"

    # 任务列表
    tasks: List[TaskDefinition]

    # 触发器
    triggers: List[Dict[str, Any]] = Field(default_factory=list)

    # 输入参数定义
    input_schema: Optional[Dict[str, Any]] = None

    # 输出定义
    output_schema: Optional[Dict[str, Any]] = None

    # 全局配置
    config: Dict[str, Any] = Field(default_factory=dict)

    # 元数据
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    tags: List[str] = Field(default_factory=list)

    status: WorkflowStatus = WorkflowStatus.DRAFT


class WorkflowInstance(BaseModel):
    """工作流实例"""
    id: str
    workflow_id: str
    version: str

    # 输入参数
    input: Dict[str, Any] = Field(default_factory=dict)

    # 执行状态
    status: WorkflowStatus
    current_task: Optional[str] = None

    # 任务执行记录
    task_executions: Dict[str, "TaskExecution"] = Field(default_factory=dict)

    # 输出结果
    output: Optional[Dict[str, Any]] = None

    # 时间信息
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # 错误信息
    error: Optional[str] = None

    # 触发源
    triggered_by: Optional[str] = None


class TaskExecution(BaseModel):
    """任务执行记录"""
    task_id: str
    status: TaskStatus

    # 输入输出
    input: Dict[str, Any] = Field(default_factory=dict)
    output: Optional[Dict[str, Any]] = None

    # 时间信息
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # 重试次数
    retry_count: int = 0

    # 错误信息
    error: Optional[str] = None

    # 日志
    logs: List[str] = Field(default_factory=list)
```

### 2. 工作流执行引擎

```python
from typing import Dict, Any, Optional, List
import asyncio
from datetime import datetime
import logging
from collections import defaultdict

logger = logging.getLogger(__name__)


class WorkflowEngine:
    """工作流执行引擎"""

    def __init__(
        self,
        db_session,
        task_executor: "TaskExecutor",
        event_bus: "EventBus"
    ):
        self.db = db_session
        self.task_executor = task_executor
        self.event_bus = event_bus
        self.running_instances: Dict[str, asyncio.Task] = {}

    async def start_workflow(
        self,
        workflow_id: str,
        input_data: Dict[str, Any],
        triggered_by: Optional[str] = None
    ) -> WorkflowInstance:
        """启动工作流"""
        import uuid

        # 获取工作流定义
        workflow = await self._get_workflow(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow not found: {workflow_id}")

        if workflow.status != WorkflowStatus.PUBLISHED:
            raise ValueError(f"Workflow is not published: {workflow_id}")

        # 创建实例
        instance = WorkflowInstance(
            id=str(uuid.uuid4()),
            workflow_id=workflow_id,
            version=workflow.version,
            input=input_data,
            status=WorkflowStatus.RUNNING,
            started_at=datetime.utcnow(),
            triggered_by=triggered_by
        )

        # 初始化任务执行状态
        for task in workflow.tasks:
            instance.task_executions[task.id] = TaskExecution(
                task_id=task.id,
                status=TaskStatus.PENDING
            )

        # 保存实例
        await self._save_instance(instance)

        # 发送事件
        await self.event_bus.publish("workflow.started", {
            "instance_id": instance.id,
            "workflow_id": workflow_id
        })

        # 异步执行
        task = asyncio.create_task(
            self._execute_workflow(workflow, instance)
        )
        self.running_instances[instance.id] = task

        return instance

    async def _execute_workflow(
        self,
        workflow: WorkflowDefinition,
        instance: WorkflowInstance
    ):
        """执行工作流"""
        try:
            logger.info(f"Starting workflow execution: {instance.id}")

            # 构建任务依赖图
            dag = self._build_dag(workflow.tasks)

            # 拓扑排序
            execution_order = self._topological_sort(dag)

            # 上下文
            context = {
                "workflow": workflow,
                "instance": instance,
                "variables": dict(instance.input),
                "task_outputs": {}
            }

            # 执行任务
            for task_id in execution_order:
                task = next(t for t in workflow.tasks if t.id == task_id)

                # 检查依赖是否完成
                if not await self._check_dependencies(task, instance):
                    instance.task_executions[task_id].status = TaskStatus.SKIPPED
                    continue

                # 检查条件
                if task.conditions:
                    condition_met = self._evaluate_conditions(
                        task.conditions,
                        context
                    )
                    if not condition_met:
                        instance.task_executions[task_id].status = TaskStatus.SKIPPED
                        continue

                # 执行任务
                instance.current_task = task_id
                await self._save_instance(instance)

                try:
                    execution = await self._execute_task(task, context)
                    instance.task_executions[task_id] = execution
                    context["task_outputs"][task_id] = execution.output

                    # 更新变量
                    if execution.output:
                        context["variables"].update(execution.output)

                except Exception as e:
                    logger.error(f"Task execution failed: {task_id} - {str(e)}")
                    instance.task_executions[task_id].status = TaskStatus.FAILED
                    instance.task_executions[task_id].error = str(e)

                    # 错误处理策略
                    if not await self._handle_task_failure(task, instance, e):
                        instance.status = WorkflowStatus.FAILED
                        instance.error = f"Task failed: {task_id}"
                        break

            # 完成
            if instance.status == WorkflowStatus.RUNNING:
                instance.status = WorkflowStatus.COMPLETED
                instance.output = context["variables"]

            instance.completed_at = datetime.utcnow()
            await self._save_instance(instance)

            # 发送事件
            await self.event_bus.publish("workflow.completed", {
                "instance_id": instance.id,
                "status": instance.status
            })

        except Exception as e:
            logger.error(f"Workflow execution error: {instance.id} - {str(e)}")
            instance.status = WorkflowStatus.FAILED
            instance.error = str(e)
            instance.completed_at = datetime.utcnow()
            await self._save_instance(instance)

        finally:
            # 清理
            if instance.id in self.running_instances:
                del self.running_instances[instance.id]

    async def _execute_task(
        self,
        task: TaskDefinition,
        context: Dict[str, Any]
    ) -> TaskExecution:
        """执行单个任务"""
        execution = TaskExecution(
            task_id=task.id,
            status=TaskStatus.RUNNING,
            started_at=datetime.utcnow()
        )

        # 准备输入
        task_input = self._prepare_task_input(task, context)

        # 重试策略
        max_retries = task.retry_policy.get("max_retries", 0) if task.retry_policy else 0
        retry_delay = task.retry_policy.get("delay", 1) if task.retry_policy else 1

        for attempt in range(max_retries + 1):
            try:
                # 执行任务
                output = await self.task_executor.execute(
                    task.type,
                    task.config,
                    task_input,
                    timeout=task.timeout
                )

                execution.status = TaskStatus.SUCCESS
                execution.output = output
                execution.completed_at = datetime.utcnow()
                break

            except Exception as e:
                execution.retry_count = attempt
                execution.error = str(e)
                execution.logs.append(f"Attempt {attempt + 1} failed: {str(e)}")

                if attempt < max_retries:
                    await asyncio.sleep(retry_delay * (2 ** attempt))
                else:
                    execution.status = TaskStatus.FAILED
                    execution.completed_at = datetime.utcnow()
                    raise

        return execution

    def _build_dag(self, tasks: List[TaskDefinition]) -> Dict[str, List[str]]:
        """构建依赖图"""
        dag = defaultdict(list)
        for task in tasks:
            dag[task.id] = task.dependencies
        return dag

    def _topological_sort(self, dag: Dict[str, List[str]]) -> List[str]:
        """拓扑排序"""
        in_degree = defaultdict(int)
        for node, deps in dag.items():
            for dep in deps:
                in_degree[node] += 1

        queue = [node for node in dag.keys() if in_degree[node] == 0]
        result = []

        while queue:
            node = queue.pop(0)
            result.append(node)

            for other, deps in dag.items():
                if node in deps:
                    in_degree[other] -= 1
                    if in_degree[other] == 0:
                        queue.append(other)

        return result

    async def _check_dependencies(
        self,
        task: TaskDefinition,
        instance: WorkflowInstance
    ) -> bool:
        """检查依赖是否满足"""
        for dep_id in task.dependencies:
            if dep_id in instance.task_executions:
                dep_status = instance.task_executions[dep_id].status
                if dep_status != TaskStatus.SUCCESS:
                    return False
        return True

    def _evaluate_conditions(
        self,
        conditions: Dict[str, Any],
        context: Dict[str, Any]
    ) -> bool:
        """评估条件"""
        # 简单的条件评估（可扩展）
        for key, value in conditions.items():
            if key == "expression":
                # 执行表达式
                return eval(value, {}, context["variables"])
            elif key == "variable":
                # 变量检查
                var_name = value["name"]
                var_value = context["variables"].get(var_name)
                expected = value.get("equals")
                if expected is not None:
                    return var_value == expected

        return True

    async def _handle_task_failure(
        self,
        task: TaskDefinition,
        instance: WorkflowInstance,
        error: Exception
    ) -> bool:
        """处理任务失败"""
        # 可以实现各种错误处理策略
        # - 重试
        # - 跳过
        # - 回滚
        # - 补偿任务
        return False

    async def cancel_workflow(self, instance_id: str):
        """取消工作流"""
        if instance_id in self.running_instances:
            task = self.running_instances[instance_id]
            task.cancel()

        instance = await self._get_instance(instance_id)
        if instance:
            instance.status = WorkflowStatus.CANCELLED
            instance.completed_at = datetime.utcnow()
            await self._save_instance(instance)

    async def get_workflow_status(self, instance_id: str) -> Optional[WorkflowInstance]:
        """获取工作流状态"""
        return await self._get_instance(instance_id)
```

### 3. 任务执行器

```python
from typing import Dict, Any, Optional
from abc import ABC, abstractmethod
import asyncio


class TaskExecutor:
    """任务执行器"""

    def __init__(self):
        self.executors: Dict[TaskType, "BaseTaskExecutor"] = {}

    def register_executor(self, task_type: TaskType, executor: "BaseTaskExecutor"):
        """注册执行器"""
        self.executors[task_type] = executor

    async def execute(
        self,
        task_type: TaskType,
        config: Dict[str, Any],
        input_data: Dict[str, Any],
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """执行任务"""
        executor = self.executors.get(task_type)
        if not executor:
            raise ValueError(f"No executor for task type: {task_type}")

        if timeout:
            return await asyncio.wait_for(
                executor.execute(config, input_data),
                timeout=timeout
            )
        else:
            return await executor.execute(config, input_data)


class BaseTaskExecutor(ABC):
    """任务执行器基类"""

    @abstractmethod
    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行任务"""
        pass


class AgentTaskExecutor(BaseTaskExecutor):
    """Agent 任务执行器"""

    def __init__(self, agent_orchestrator):
        self.orchestrator = agent_orchestrator

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行 Agent 任务"""
        agent_type = config.get("agent_type")
        query = input_data.get("query")

        result = await self.orchestrator.process_request(query, agent_type)

        return {
            "success": result.success,
            "output": result.output,
            "metadata": result.metadata
        }


class ToolTaskExecutor(BaseTaskExecutor):
    """工具任务执行器"""

    def __init__(self, tool_execution_engine):
        self.engine = tool_execution_engine

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行工具任务"""
        tool_name = config.get("tool_name")
        parameters = {**config.get("parameters", {}), **input_data}

        result = await self.engine.execute_tool(
            tool_name,
            parameters,
            context={}
        )

        return {
            "success": result.success,
            "output": result.output,
            "error": result.error
        }


class ConditionTaskExecutor(BaseTaskExecutor):
    """条件任务执行器"""

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行条件判断"""
        expression = config.get("expression")

        # 安全执行表达式
        result = eval(expression, {}, input_data)

        return {
            "result": bool(result)
        }


class ParallelTaskExecutor(BaseTaskExecutor):
    """并行任务执行器"""

    def __init__(self, task_executor: TaskExecutor):
        self.task_executor = task_executor

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """并行执行多个任务"""
        tasks = config.get("tasks", [])

        async def execute_task(task_config):
            return await self.task_executor.execute(
                task_config["type"],
                task_config["config"],
                input_data
            )

        results = await asyncio.gather(
            *[execute_task(t) for t in tasks],
            return_exceptions=True
        )

        return {
            "results": [
                {"success": not isinstance(r, Exception), "output": r}
                for r in results
            ]
        }


class LoopTaskExecutor(BaseTaskExecutor):
    """循环任务执行器"""

    def __init__(self, task_executor: TaskExecutor):
        self.task_executor = task_executor

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行循环任务"""
        items = input_data.get(config.get("items_var", "items"), [])
        task_config = config.get("task")
        max_iterations = config.get("max_iterations", 100)

        results = []

        for i, item in enumerate(items[:max_iterations]):
            task_input = {**input_data, "current_item": item, "index": i}

            result = await self.task_executor.execute(
                task_config["type"],
                task_config["config"],
                task_input
            )

            results.append(result)

            # 检查是否应该停止
            if config.get("stop_condition"):
                if eval(config["stop_condition"], {}, {"result": result, "index": i}):
                    break

        return {"results": results}


class DelayTaskExecutor(BaseTaskExecutor):
    """延迟任务执行器"""

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """执行延迟"""
        delay_seconds = config.get("seconds", 0)
        await asyncio.sleep(delay_seconds)
        return {"delayed": delay_seconds}


class HumanInputTaskExecutor(BaseTaskExecutor):
    """人工输入任务执行器"""

    def __init__(self, notification_service):
        self.notification_service = notification_service

    async def execute(
        self,
        config: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """等待人工输入"""
        # 发送通知
        await self.notification_service.notify(
            config.get("user_id"),
            {
                "type": "human_input_required",
                "message": config.get("message", "Please provide input"),
                "options": config.get("options", [])
            }
        )

        # 等待输入（通过 webhook 或其他方式）
        result = await self._wait_for_input(config.get("timeout", 3600))

        return {"input": result}

    async def _wait_for_input(self, timeout: int) -> Any:
        """等待用户输入"""
        # 实现等待逻辑（使用 Redis 或数据库轮询）
        pass
```

### 4. 工作流触发器

```python
from typing import Dict, Any, Optional
from abc import ABC, abstractmethod
import asyncio
from datetime import datetime, timedelta
from croniter import croniter


class TriggerType(str, Enum):
    """触发器类型"""
    MANUAL = "manual"
    SCHEDULE = "schedule"
    WEBHOOK = "webhook"
    EVENT = "event"
    API = "api"


class WorkflowTrigger(ABC):
    """工作流触发器基类"""

    @abstractmethod
    async def start(self):
        """启动触发器"""
        pass

    @abstractmethod
    async def stop(self):
        """停止触发器"""
        pass


class ScheduleTrigger(WorkflowTrigger):
    """定时触发器"""

    def __init__(
        self,
        workflow_engine: WorkflowEngine,
        workflow_id: str,
        cron_expression: str,
        input_data: Optional[Dict[str, Any]] = None
    ):
        self.engine = workflow_engine
        self.workflow_id = workflow_id
        self.cron_expression = cron_expression
        self.input_data = input_data or {}
        self.running = False
        self.task: Optional[asyncio.Task] = None

    async def start(self):
        """启动定时器"""
        self.running = True
        self.task = asyncio.create_task(self._run())

    async def stop(self):
        """停止定时器"""
        self.running = False
        if self.task:
            self.task.cancel()

    async def _run(self):
        """运行定时任务"""
        cron = croniter(self.cron_expression, datetime.utcnow())

        while self.running:
            next_run = cron.get_next(datetime)
            wait_seconds = (next_run - datetime.utcnow()).total_seconds()

            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)

            if self.running:
                try:
                    await self.engine.start_workflow(
                        self.workflow_id,
                        self.input_data,
                        triggered_by="schedule"
                    )
                except Exception as e:
                    logger.error(f"Scheduled workflow failed: {str(e)}")


class WebhookTrigger(WorkflowTrigger):
    """Webhook 触发器"""

    def __init__(
        self,
        workflow_engine: WorkflowEngine,
        workflow_id: str,
        path: str,
        method: str = "POST"
    ):
        self.engine = workflow_engine
        self.workflow_id = workflow_id
        self.path = path
        self.method = method

    async def handle_request(self, request_data: Dict[str, Any]):
        """处理 Webhook 请求"""
        return await self.engine.start_workflow(
            self.workflow_id,
            request_data,
            triggered_by="webhook"
        )

    async def start(self):
        """注册 Webhook 路由"""
        # 由 FastAPI 路由处理
        pass

    async def stop(self):
        """移除 Webhook 路由"""
        pass


class EventTrigger(WorkflowTrigger):
    """事件触发器"""

    def __init__(
        self,
        workflow_engine: WorkflowEngine,
        event_bus: "EventBus",
        workflow_id: str,
        event_type: str,
        condition: Optional[str] = None
    ):
        self.engine = workflow_engine
        self.event_bus = event_bus
        self.workflow_id = workflow_id
        self.event_type = event_type
        self.condition = condition
        self.subscription_id: Optional[str] = None

    async def start(self):
        """订阅事件"""
        self.subscription_id = await self.event_bus.subscribe(
            self.event_type,
            self._handle_event
        )

    async def stop(self):
        """取消订阅"""
        if self.subscription_id:
            await self.event_bus.unsubscribe(self.subscription_id)

    async def _handle_event(self, event_data: Dict[str, Any]):
        """处理事件"""
        # 检查条件
        if self.condition:
            if not eval(self.condition, {}, event_data):
                return

        await self.engine.start_workflow(
            self.workflow_id,
            event_data,
            triggered_by="event"
        )


class TriggerManager:
    """触发器管理器"""

    def __init__(self):
        self.triggers: Dict[str, WorkflowTrigger] = {}

    async def register_trigger(
        self,
        trigger_id: str,
        trigger: WorkflowTrigger
    ):
        """注册触发器"""
        self.triggers[trigger_id] = trigger
        await trigger.start()

    async def unregister_trigger(self, trigger_id: str):
        """注销触发器"""
        if trigger_id in self.triggers:
            await self.triggers[trigger_id].stop()
            del self.triggers[trigger_id]
```

### 5. 工作流模板

```python
# 预定义工作流模板
WORKFLOW_TEMPLATES = {
    "network_device_inspection": {
        "name": "网络设备巡检",
        "description": "自动巡检网络设备状态并生成报告",
        "tasks": [
            {
                "id": "discover_devices",
                "name": "发现设备",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "snmp_query",
                    "parameters": {
                        "operation": "walk",
                        "oids": ["1.3.6.1.2.1.1.1"]  # sysDescr
                    }
                }
            },
            {
                "id": "check_interfaces",
                "name": "检查接口状态",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "ssh_execute",
                    "parameters": {
                        "command": "show interface status"
                    }
                },
                "dependencies": ["discover_devices"]
            },
            {
                "id": "check_cpu_memory",
                "name": "检查 CPU/内存",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "snmp_query",
                    "parameters": {
                        "operation": "get",
                        "oids": [
                            "1.3.6.1.4.1.9.9.109.1.1.1.1.8",  # CPU
                            "1.3.6.1.4.1.9.9.48.1.1.1.6.1"   # Memory
                        ]
                    }
                },
                "dependencies": ["discover_devices"]
            },
            {
                "id": "analyze_results",
                "name": "分析结果",
                "type": TaskType.AGENT,
                "config": {
                    "agent_type": "network"
                },
                "dependencies": ["check_interfaces", "check_cpu_memory"]
            },
            {
                "id": "generate_report",
                "name": "生成报告",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "report_generator"
                },
                "dependencies": ["analyze_results"]
            }
        ]
    },

    "incident_response": {
        "name": "故障响应流程",
        "description": "自动化故障检测、诊断和修复",
        "tasks": [
            {
                "id": "detect_anomaly",
                "name": "检测异常",
                "type": TaskType.AGENT,
                "config": {
                    "agent_type": "system"
                }
            },
            {
                "id": "gather_info",
                "name": "收集信息",
                "type": TaskType.PARALLEL,
                "config": {
                    "tasks": [
                        {
                            "type": TaskType.TOOL,
                            "config": {"tool_name": "log_analysis"}
                        },
                        {
                            "type": TaskType.TOOL,
                            "config": {"tool_name": "system_metrics"}
                        }
                    ]
                },
                "dependencies": ["detect_anomaly"]
            },
            {
                "id": "diagnose",
                "name": "故障诊断",
                "type": TaskType.AGENT,
                "config": {
                    "agent_type": "system"
                },
                "dependencies": ["gather_info"]
            },
            {
                "id": "check_auto_fix",
                "name": "检查是否可自动修复",
                "type": TaskType.CONDITION,
                "config": {
                    "expression": "diagnose.output.auto_fixable == True"
                },
                "dependencies": ["diagnose"]
            },
            {
                "id": "auto_fix",
                "name": "自动修复",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "auto_remediation"
                },
                "dependencies": ["check_auto_fix"],
                "conditions": {"expression": "check_auto_fix.output.result == True"}
            },
            {
                "id": "escalate",
                "name": "升级处理",
                "type": TaskType.HUMAN_INPUT,
                "config": {
                    "message": "故障无法自动修复，请人工介入",
                    "timeout": 1800
                },
                "dependencies": ["check_auto_fix"],
                "conditions": {"expression": "check_auto_fix.output.result == False"}
            }
        ]
    },

    "deployment_pipeline": {
        "name": "部署流水线",
        "description": "自动化应用部署流程",
        "tasks": [
            {
                "id": "build",
                "name": "构建镜像",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "docker_build"
                }
            },
            {
                "id": "test",
                "name": "运行测试",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "run_tests"
                },
                "dependencies": ["build"]
            },
            {
                "id": "check_test_result",
                "name": "检查测试结果",
                "type": TaskType.CONDITION,
                "config": {
                    "expression": "test.output.success == True"
                },
                "dependencies": ["test"]
            },
            {
                "id": "deploy_staging",
                "name": "部署到测试环境",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "k8s_manage",
                    "parameters": {
                        "operation": "apply",
                        "namespace": "staging"
                    }
                },
                "dependencies": ["check_test_result"]
            },
            {
                "id": "validate_staging",
                "name": "验证测试环境",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "health_check"
                },
                "dependencies": ["deploy_staging"]
            },
            {
                "id": "approve_production",
                "name": "生产环境审批",
                "type": TaskType.HUMAN_INPUT,
                "config": {
                    "message": "是否部署到生产环境？",
                    "options": ["approve", "reject"],
                    "timeout": 3600
                },
                "dependencies": ["validate_staging"]
            },
            {
                "id": "deploy_production",
                "name": "部署到生产环境",
                "type": TaskType.TOOL,
                "config": {
                    "tool_name": "k8s_manage",
                    "parameters": {
                        "operation": "apply",
                        "namespace": "production"
                    }
                },
                "dependencies": ["approve_production"],
                "conditions": {"expression": "approve_production.output.input == 'approve'"}
            }
        ]
    }
}
```

### 6. 工作流 API

```python
from fastapi import APIRouter, Depends, HTTPException
from typing import List, Optional

router = APIRouter(prefix="/api/v1/workflows", tags=["Workflow"])


@router.post("/", response_model=WorkflowDefinition)
async def create_workflow(
    workflow: WorkflowDefinition,
    user_id: str = Depends(get_current_user_id)
):
    """创建工作流"""
    # 保存到数据库
    pass


@router.get("/", response_model=List[WorkflowDefinition])
async def list_workflows(
    user_id: str = Depends(get_current_user_id)
):
    """列出工作流"""
    pass


@router.get("/{workflow_id}", response_model=WorkflowDefinition)
async def get_workflow(
    workflow_id: str,
    user_id: str = Depends(get_current_user_id)
):
    """获取工作流详情"""
    pass


@router.post("/{workflow_id}/publish")
async def publish_workflow(
    workflow_id: str,
    user_id: str = Depends(get_current_user_id)
):
    """发布工作流"""
    pass


@router.post("/{workflow_id}/start", response_model=WorkflowInstance)
async def start_workflow(
    workflow_id: str,
    input_data: Dict[str, Any],
    user_id: str = Depends(get_current_user_id),
    engine: WorkflowEngine = Depends(get_workflow_engine)
):
    """启动工作流"""
    return await engine.start_workflow(workflow_id, input_data)


@router.get("/instances/{instance_id}", response_model=WorkflowInstance)
async def get_instance(
    instance_id: str,
    user_id: str = Depends(get_current_user_id),
    engine: WorkflowEngine = Depends(get_workflow_engine)
):
    """获取工作流实例状态"""
    instance = await engine.get_workflow_status(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Instance not found")
    return instance


@router.post("/instances/{instance_id}/cancel")
async def cancel_instance(
    instance_id: str,
    user_id: str = Depends(get_current_user_id),
    engine: WorkflowEngine = Depends(get_workflow_engine)
):
    """取消工作流实例"""
    await engine.cancel_workflow(instance_id)
    return {"message": "Workflow cancelled"}


@router.get("/templates")
async def get_workflow_templates():
    """获取工作流模板"""
    return WORKFLOW_TEMPLATES
```

## 数据库表结构

```sql
-- 工作流定义表
CREATE TABLE workflows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    version VARCHAR(50) NOT NULL,
    definition JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'draft',
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    tags TEXT[]
);

-- 工作流实例表
CREATE TABLE workflow_instances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id UUID NOT NULL REFERENCES workflows(id),
    version VARCHAR(50) NOT NULL,
    input JSONB,
    output JSONB,
    status VARCHAR(50) NOT NULL,
    current_task VARCHAR(255),
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    error TEXT,
    triggered_by VARCHAR(255),
    created_at TIMESTAMP DEFAULT NOW()
);

-- 任务执行记录表
CREATE TABLE task_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    instance_id UUID NOT NULL REFERENCES workflow_instances(id),
    task_id VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL,
    input JSONB,
    output JSONB,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    retry_count INTEGER DEFAULT 0,
    error TEXT,
    logs TEXT[],
    created_at TIMESTAMP DEFAULT NOW()
);

-- 触发器表
CREATE TABLE workflow_triggers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id UUID NOT NULL REFERENCES workflows(id),
    type VARCHAR(50) NOT NULL,
    config JSONB NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- 创建索引
CREATE INDEX idx_workflows_status ON workflows(status);
CREATE INDEX idx_instances_workflow ON workflow_instances(workflow_id);
CREATE INDEX idx_instances_status ON workflow_instances(status);
CREATE INDEX idx_task_executions_instance ON task_executions(instance_id);
```

## 下一步

- [API 接口文档](./api-reference.md) - 完整 API 文档
- [部署指南](./deployment.md) - 部署和运维
