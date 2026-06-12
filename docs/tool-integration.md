# 运维工具集成方案

## 概览

本文档详细设计 IT Manager 平台的运维工具集成方案，实现 SSH、NetConf、REST API 等多种工具的统一调用和管理。

## 工具架构

```
┌─────────────────────────────────────────────────────────────┐
│                    Agent 工具调用层                          │
│                  (统一工具接口 ITool)                         │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    工具管理层                                │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │          ToolRegistry (工具注册中心)              │      │
│  │   - 工具注册与发现                                 │      │
│  │   - 权限校验                                       │      │
│  │   - 参数验证                                       │      │
│  │   - 执行监控                                       │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    工具实现层                                │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ SSH Tool │  │NetConf   │  │REST API  │  │ SNMP Tool│  │
│  │          │  │  Tool    │  │  Tool    │  │          │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │  Docker  │  │Kubernetes│  │ Database │  │  Custom  │  │
│  │  Tool    │  │  Tool    │  │  Tool    │  │  Tool    │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 核心接口设计

### 1. 统一工具接口

```python
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class ToolStatus(str, Enum):
    """工具执行状态"""
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class ToolResult(BaseModel):
    """工具执行结果"""
    success: bool
    status: ToolStatus
    output: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0

    class Config:
        arbitrary_types_allowed = True


class ToolParameter(BaseModel):
    """工具参数定义"""
    name: str
    type: str  # string, integer, boolean, array, object
    description: str
    required: bool = True
    default: Optional[Any] = None
    enum: Optional[List[str]] = None
    pattern: Optional[str] = None  # 正则验证


class ITool(ABC):
    """工具统一接口"""

    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称"""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述"""
        pass

    @property
    @abstractmethod
    def parameters(self) -> List[ToolParameter]:
        """工具参数定义"""
        pass

    @property
    def risk_level(self) -> str:
        """风险等级：low, medium, high"""
        return "low"

    @property
    def requires_confirmation(self) -> bool:
        """是否需要用户确认"""
        return self.risk_level in ["medium", "high"]

    @abstractmethod
    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行工具"""
        pass

    def validate_parameters(self, parameters: Dict[str, Any]) -> bool:
        """验证参数"""
        # 参数类型验证逻辑
        for param in self.parameters:
            if param.required and param.name not in parameters:
                return False

            if param.name in parameters:
                value = parameters[param.name]
                # 类型检查
                if not self._check_type(value, param.type):
                    return False
                # 枚举检查
                if param.enum and value not in param.enum:
                    return False
                # 正则检查
                if param.pattern and isinstance(value, str):
                    import re
                    if not re.match(param.pattern, value):
                        return False

        return True

    def _check_type(self, value: Any, expected_type: str) -> bool:
        """检查值类型"""
        type_mapping = {
            "string": str,
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        expected = type_mapping.get(expected_type)
        if expected is None:
            return True
        return isinstance(value, expected)

    def to_openai_function(self) -> Dict[str, Any]:
        """转换为 OpenAI Function Calling 格式"""
        properties = {}
        required = []

        for param in self.parameters:
            properties[param.name] = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                properties[param.name]["enum"] = param.enum
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                }
            }
        }
```

### 2. 工具注册中心

```python
from typing import Dict, Type, List
import logging

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册中心"""

    _instance = None
    _tools: Dict[str, ITool] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def register(self, tool: ITool) -> None:
        """注册工具"""
        if tool.name in self._tools:
            logger.warning(f"Tool {tool.name} already registered, overwriting")
        self._tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")

    def get(self, name: str) -> Optional[ITool]:
        """获取工具"""
        return self._tools.get(name)

    def list_tools(self) -> List[str]:
        """列出所有工具"""
        return list(self._tools.keys())

    def get_tools_by_category(self, category: str) -> List[ITool]:
        """按类别获取工具"""
        # 可根据工具名称前缀或元数据分类
        return [
            tool for tool in self._tools.values()
            if hasattr(tool, 'category') and tool.category == category
        ]

    def get_openai_functions(self) -> List[Dict[str, Any]]:
        """获取所有工具的 OpenAI Function 格式"""
        return [tool.to_openai_function() for tool in self._tools.values()]


# 装饰器方式注册
def register_tool(tool_class: Type[ITool]) -> Type[ITool]:
    """工具注册装饰器"""
    tool = tool_class()
    ToolRegistry().register(tool)
    return tool_class
```

## 网络工具实现

### 1. SSH 工具

```python
import asyncssh
from typing import Dict, Any, Optional
import asyncio


@register_tool
class SSHTool(ITool):
    """SSH 远程执行工具"""

    @property
    def name(self) -> str:
        return "ssh_execute"

    @property
    def description(self) -> str:
        return "通过 SSH 在远程设备上执行命令"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="host",
                type="string",
                description="目标主机 IP 或主机名",
                required=True,
                pattern=r"^[\w\-\.]+$"
            ),
            ToolParameter(
                name="port",
                type="integer",
                description="SSH 端口",
                required=False,
                default=22
            ),
            ToolParameter(
                name="username",
                type="string",
                description="SSH 用户名",
                required=True
            ),
            ToolParameter(
                name="command",
                type="string",
                description="要执行的命令",
                required=True
            ),
            ToolParameter(
                name="timeout",
                type="integer",
                description="超时时间（秒）",
                required=False,
                default=30
            ),
            ToolParameter(
                name="device_type",
                type="string",
                description="设备类型（cisco_ios, huawei, juniper 等）",
                required=False,
                enum=["cisco_ios", "cisco_xe", "cisco_xr", "huawei", "juniper", "linux"]
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "medium"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 SSH 命令"""
        import time
        start_time = time.time()

        host = parameters["host"]
        port = parameters.get("port", 22)
        username = parameters["username"]
        command = parameters["command"]
        timeout = parameters.get("timeout", 30)
        device_type = parameters.get("device_type", "linux")

        try:
            # 从上下文获取密码或密钥
            credentials = context.get("credentials", {})
            password = credentials.get("password")
            private_key = credentials.get("private_key")

            # 建立 SSH 连接
            conn_params = {
                "host": host,
                "port": port,
                "username": username,
                "known_hosts": None,  # 生产环境应配置
            }

            if password:
                conn_params["password"] = password
            elif private_key:
                conn_params["client_keys"] = [private_key]

            async with asyncssh.connect(**conn_params) as conn:
                # 执行命令
                result = await asyncio.wait_for(
                    conn.run(command),
                    timeout=timeout
                )

                duration_ms = int((time.time() - start_time) * 1000)

                return ToolResult(
                    success=result.exit_status == 0,
                    status=ToolStatus.SUCCESS if result.exit_status == 0 else ToolStatus.FAILED,
                    output=result.stdout,
                    error=result.stderr if result.stderr else None,
                    metadata={
                        "exit_code": result.exit_status,
                        "host": host,
                        "command": command,
                        "device_type": device_type,
                    },
                    duration_ms=duration_ms
                )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                status=ToolStatus.TIMEOUT,
                error=f"SSH command timed out after {timeout} seconds",
                duration_ms=int((time.time() - start_time) * 1000)
            )

        except asyncssh.AuthenticationError as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"Authentication failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )

        except Exception as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"SSH execution failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )
```

### 2. NetConf 工具

```python
from ncclient import manager
from xml.etree import ElementTree as ET


@register_tool
class NetConfTool(ITool):
    """NetConf 配置管理工具"""

    @property
    def name(self) -> str:
        return "netconf_get"

    @property
    def description(self) -> str:
        return "通过 NetConf 协议获取或配置网络设备"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="host",
                type="string",
                description="目标设备 IP",
                required=True
            ),
            ToolParameter(
                name="port",
                type="integer",
                description="NetConf 端口",
                required=False,
                default=830
            ),
            ToolParameter(
                name="username",
                type="string",
                description="用户名",
                required=True
            ),
            ToolParameter(
                name="operation",
                type="string",
                description="操作类型",
                required=True,
                enum=["get", "get_config", "edit_config", "rpc"]
            ),
            ToolParameter(
                name="filter",
                type="string",
                description="XML 过滤器",
                required=False
            ),
            ToolParameter(
                name="target",
                type="string",
                description="配置目标（running/candidate）",
                required=False,
                enum=["running", "candidate"],
                default="running"
            ),
            ToolParameter(
                name="config",
                type="string",
                description="配置内容（XML 格式）",
                required=False
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "high"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 NetConf 操作"""
        import time
        start_time = time.time()

        host = parameters["host"]
        port = parameters.get("port", 830)
        username = parameters["username"]
        operation = parameters["operation"]
        target = parameters.get("target", "running")

        try:
            credentials = context.get("credentials", {})
            password = credentials.get("password")

            # NetConf 连接
            with manager.connect(
                host=host,
                port=port,
                username=username,
                password=password,
                hostkey_verify=False,
                device_params={"name": "huawei"}  # 根据设备类型调整
            ) as m:

                output = None

                if operation == "get":
                    filter_xml = parameters.get("filter")
                    result = m.get(filter=filter_xml)
                    output = result.data_xml

                elif operation == "get_config":
                    filter_xml = parameters.get("filter")
                    result = m.get_config(source=target, filter=filter_xml)
                    output = result.data_xml

                elif operation == "edit_config":
                    config_xml = parameters["config"]
                    result = m.edit_config(target=target, config=config_xml)
                    output = result.xml

                elif operation == "rpc":
                    rpc_xml = parameters["config"]
                    result = m.rpc(rpc_xml)
                    output = result.xml

                duration_ms = int((time.time() - start_time) * 1000)

                return ToolResult(
                    success=True,
                    status=ToolStatus.SUCCESS,
                    output=output,
                    metadata={
                        "host": host,
                        "operation": operation,
                        "target": target,
                    },
                    duration_ms=duration_ms
                )

        except Exception as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"NetConf operation failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )


@register_tool
class SNMPTool(ITool):
    """SNMP 数据采集工具"""

    @property
    def name(self) -> str:
        return "snmp_query"

    @property
    def description(self) -> str:
        return "通过 SNMP 协议采集设备信息"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="host",
                type="string",
                description="目标设备 IP",
                required=True
            ),
            ToolParameter(
                name="community",
                type="string",
                description="SNMP Community String",
                required=True
            ),
            ToolParameter(
                name="version",
                type="string",
                description="SNMP 版本",
                required=False,
                enum=["1", "2c", "3"],
                default="2c"
            ),
            ToolParameter(
                name="oids",
                type="array",
                description="要查询的 OID 列表",
                required=True
            ),
            ToolParameter(
                name="operation",
                type="string",
                description="操作类型",
                required=False,
                enum=["get", "walk"],
                default="get"
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "low"  # SNMP 只读操作

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 SNMP 查询"""
        # 实现略（可使用 pysnmp 库）
        pass
```

### 3. 网络设备专用解析器

```python
from typing import Dict, Any, List


class NetworkOutputParser:
    """网络设备输出解析器"""

    @staticmethod
    def parse_show_interface(output: str, device_type: str) -> List[Dict[str, Any]]:
        """解析 show interface 输出"""
        if device_type in ["cisco_ios", "cisco_xe"]:
            return CiscoParser.parse_interface(output)
        elif device_type == "huawei":
            return HuaweiParser.parse_interface(output)
        elif device_type == "juniper":
            return JuniperParser.parse_interface(output)
        else:
            raise ValueError(f"Unsupported device type: {device_type}")

    @staticmethod
    def parse_show_route(output: str, device_type: str) -> List[Dict[str, Any]]:
        """解析路由表输出"""
        pass

    @staticmethod
    def parse_show_arp(output: str, device_type: str) -> List[Dict[str, Any]]:
        """解析 ARP 表输出"""
        pass


class CiscoParser:
    """Cisco 设备输出解析器"""

    @staticmethod
    def parse_interface(output: str) -> List[Dict[str, Any]]:
        """解析 Cisco interface 输出"""
        import re

        interfaces = []
        # 解析逻辑（使用正则表达式）
        # 示例输出：
        # GigabitEthernet0/0 is up, line protocol is up
        #   Hardware is Gigabit Ethernet, address is 0050.56be.6b49

        pattern = r'^(\S+)\s+is\s+(\w+).*line protocol is (\w+)'
        current_interface = None

        for line in output.split('\n'):
            match = re.match(pattern, line)
            if match:
                if current_interface:
                    interfaces.append(current_interface)

                current_interface = {
                    "name": match.group(1),
                    "status": match.group(2),
                    "protocol": match.group(3),
                    "ip_address": None,
                    "mac_address": None,
                }

            # 提取 IP 地址
            ip_match = re.search(r'Internet address is (\d+\.\d+\.\d+\.\d+/\d+)', line)
            if ip_match and current_interface:
                current_interface["ip_address"] = ip_match.group(1)

            # 提取 MAC 地址
            mac_match = re.search(r'address is ([0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4})', line)
            if mac_match and current_interface:
                current_interface["mac_address"] = mac_match.group(1)

        if current_interface:
            interfaces.append(current_interface)

        return interfaces


class HuaweiParser:
    """Huawei 设备输出解析器"""

    @staticmethod
    def parse_interface(output: str) -> List[Dict[str, Any]]:
        """解析 Huawei interface 输出"""
        pass


class JuniperParser:
    """Juniper 设备输出解析器"""

    @staticmethod
    def parse_interface(output: str) -> List[Dict[str, Any]]:
        """解析 Juniper interface 输出"""
        pass
```

## 系统工具实现

### 1. 系统命令工具

```python
import subprocess
import asyncio


@register_tool
class SystemCommandTool(ITool):
    """本地系统命令执行工具"""

    @property
    def name(self) -> str:
        return "system_command"

    @property
    def description(self) -> str:
        return "在本地系统上执行命令"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="command",
                type="string",
                description="要执行的命令",
                required=True
            ),
            ToolParameter(
                name="timeout",
                type="integer",
                description="超时时间（秒）",
                required=False,
                default=60
            ),
            ToolParameter(
                name="shell",
                type="boolean",
                description="是否使用 shell 执行",
                required=False,
                default=True
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "high"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行系统命令"""
        import time
        start_time = time.time()

        command = parameters["command"]
        timeout = parameters.get("timeout", 60)
        shell = parameters.get("shell", True)

        try:
            # 异步执行命令
            process = await asyncio.create_subprocess_shell(
                command if shell else None,
                *[command] if not shell else [],
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout
            )

            duration_ms = int((time.time() - start_time) * 1000)

            return ToolResult(
                success=process.returncode == 0,
                status=ToolStatus.SUCCESS if process.returncode == 0 else ToolStatus.FAILED,
                output=stdout.decode('utf-8'),
                error=stderr.decode('utf-8') if stderr else None,
                metadata={
                    "command": command,
                    "exit_code": process.returncode,
                },
                duration_ms=duration_ms
            )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                status=ToolStatus.TIMEOUT,
                error=f"Command timed out after {timeout} seconds",
                duration_ms=int((time.time() - start_time) * 1000)
            )
```

### 2. 日志分析工具

```python
import re
from typing import List, Pattern
from collections import Counter


class LogEntry(BaseModel):
    """日志条目"""
    timestamp: str
    level: str
    source: str
    message: str
    raw: str


@register_tool
class LogAnalysisTool(ITool):
    """日志分析工具"""

    @property
    def name(self) -> str:
        return "log_analysis"

    @property
    def description(self) -> str:
        return "分析和解析系统日志"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="log_file",
                type="string",
                description="日志文件路径",
                required=True
            ),
            ToolParameter(
                name="pattern",
                type="string",
                description="匹配模式（正则表达式）",
                required=False
            ),
            ToolParameter(
                name="level",
                type="string",
                description="日志级别过滤",
                required=False,
                enum=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
            ),
            ToolParameter(
                name="time_range",
                type="string",
                description="时间范围（如 1h, 24h, 7d）",
                required=False
            ),
            ToolParameter(
                name="analysis_type",
                type="string",
                description="分析类型",
                required=False,
                enum=["pattern_match", "error_count", "top_errors", "anomaly_detection"],
                default="pattern_match"
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "low"  # 只读操作

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行日志分析"""
        import time
        start_time = time.time()

        log_file = parameters["log_file"]
        pattern = parameters.get("pattern")
        level = parameters.get("level")
        time_range = parameters.get("time_range")
        analysis_type = parameters.get("analysis_type", "pattern_match")

        try:
            # 读取日志文件
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            # 解析日志
            entries = self._parse_logs(lines)

            # 过滤
            if level:
                entries = [e for e in entries if e.level == level]

            if time_range:
                entries = self._filter_by_time(entries, time_range)

            # 分析
            if analysis_type == "pattern_match":
                if pattern:
                    regex = re.compile(pattern)
                    results = [e for e in entries if regex.search(e.raw)]
                else:
                    results = entries[:100]  # 返回前 100 条

            elif analysis_type == "error_count":
                error_counts = Counter([e.message for e in entries if e.level in ["ERROR", "CRITICAL"]])
                results = [{"message": msg, "count": count} for msg, count in error_counts.most_common(20)]

            elif analysis_type == "top_errors":
                error_entries = [e for e in entries if e.level in ["ERROR", "CRITICAL"]]
                results = [e.dict() for e in error_entries[:50]]

            elif analysis_type == "anomaly_detection":
                results = await self._detect_anomalies(entries)

            duration_ms = int((time.time() - start_time) * 1000)

            return ToolResult(
                success=True,
                status=ToolStatus.SUCCESS,
                output=results,
                metadata={
                    "log_file": log_file,
                    "total_entries": len(entries),
                    "analysis_type": analysis_type,
                },
                duration_ms=duration_ms
            )

        except Exception as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"Log analysis failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )

    def _parse_logs(self, lines: List[str]) -> List[LogEntry]:
        """解析日志行"""
        entries = []

        # 常见日志格式正则
        patterns = [
            # Syslog 格式
            r'^(\w{3}\s+\d+\s+\d+:\d+:\d+)\s+(\S+)\s+(\w+):\s+(.+)$',
            # 标准格式
            r'^\[(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\]\s+\[(\w+)\]\s+(.+)$',
        ]

        for line in lines:
            for pattern in patterns:
                match = re.match(pattern, line)
                if match:
                    # 根据格式提取字段
                    entries.append(LogEntry(
                        timestamp=match.group(1),
                        level=match.group(3) if len(match.groups()) > 2 else "INFO",
                        source=match.group(2) if len(match.groups()) > 1 else "system",
                        message=match.group(-1),
                        raw=line
                    ))
                    break

        return entries

    def _filter_by_time(self, entries: List[LogEntry], time_range: str) -> List[LogEntry]:
        """按时间范围过滤"""
        # 实现时间过滤逻辑
        pass

    async def _detect_anomalies(self, entries: List[LogEntry]) -> List[Dict[str, Any]]:
        """异常检测"""
        # 可以使用 ML 模型或规则引擎
        pass
```

## DevOps 工具实现

### 1. Docker 工具

```python
import docker
from docker.errors import DockerException


@register_tool
class DockerTool(ITool):
    """Docker 容器管理工具"""

    @property
    def name(self) -> str:
        return "docker_manage"

    @property
    def description(self) -> str:
        return "管理 Docker 容器"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="operation",
                type="string",
                description="操作类型",
                required=True,
                enum=["list", "inspect", "start", "stop", "restart", "logs", "exec"]
            ),
            ToolParameter(
                name="container",
                type="string",
                description="容器名称或 ID",
                required=False
            ),
            ToolParameter(
                name="command",
                type="string",
                description="要执行的命令（exec 操作时）",
                required=False
            ),
            ToolParameter(
                name="tail",
                type="integer",
                description="日志行数",
                required=False,
                default=100
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "medium"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 Docker 操作"""
        import time
        start_time = time.time()

        operation = parameters["operation"]
        container_name = parameters.get("container")
        command = parameters.get("command")
        tail = parameters.get("tail", 100)

        try:
            client = docker.from_env()
            result = None

            if operation == "list":
                containers = client.containers.list(all=True)
                result = [
                    {
                        "id": c.id[:12],
                        "name": c.name,
                        "status": c.status,
                        "image": c.attrs["Config"]["Image"],
                    }
                    for c in containers
                ]

            elif operation == "inspect":
                container = client.containers.get(container_name)
                result = container.attrs

            elif operation == "start":
                container = client.containers.get(container_name)
                container.start()
                result = {"status": "started", "container": container_name}

            elif operation == "stop":
                container = client.containers.get(container_name)
                container.stop()
                result = {"status": "stopped", "container": container_name}

            elif operation == "restart":
                container = client.containers.get(container_name)
                container.restart()
                result = {"status": "restarted", "container": container_name}

            elif operation == "logs":
                container = client.containers.get(container_name)
                logs = container.logs(tail=tail).decode('utf-8')
                result = {"logs": logs, "container": container_name}

            elif operation == "exec":
                container = client.containers.get(container_name)
                exit_code, output = container.exec_run(command)
                result = {
                    "exit_code": exit_code,
                    "output": output.decode('utf-8'),
                    "container": container_name
                }

            duration_ms = int((time.time() - start_time) * 1000)

            return ToolResult(
                success=True,
                status=ToolStatus.SUCCESS,
                output=result,
                metadata={
                    "operation": operation,
                    "container": container_name,
                },
                duration_ms=duration_ms
            )

        except DockerException as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"Docker operation failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )
```

### 2. Kubernetes 工具

```python
from kubernetes import client, config


@register_tool
class KubernetesTool(ITool):
    """Kubernetes 资源管理工具"""

    @property
    def name(self) -> str:
        return "k8s_manage"

    @property
    def description(self) -> str:
        return "管理 Kubernetes 资源"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="operation",
                type="string",
                description="操作类型",
                required=True,
                enum=["get_pods", "get_services", "describe", "logs", "scale", "restart"]
            ),
            ToolParameter(
                name="namespace",
                type="string",
                description="命名空间",
                required=False,
                default="default"
            ),
            ToolParameter(
                name="resource_type",
                type="string",
                description="资源类型",
                required=False,
                enum=["pod", "deployment", "service", "configmap", "secret"]
            ),
            ToolParameter(
                name="resource_name",
                type="string",
                description="资源名称",
                required=False
            ),
            ToolParameter(
                name="replicas",
                type="integer",
                description="副本数（scale 操作时）",
                required=False
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "high"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 K8s 操作"""
        import time
        start_time = time.time()

        operation = parameters["operation"]
        namespace = parameters.get("namespace", "default")
        resource_type = parameters.get("resource_type")
        resource_name = parameters.get("resource_name")
        replicas = parameters.get("replicas")

        try:
            # 加载 kubeconfig
            config.load_kube_config()

            v1 = client.CoreV1Api()
            apps_v1 = client.AppsV1Api()

            result = None

            if operation == "get_pods":
                pods = v1.list_namespaced_pod(namespace)
                result = [
                    {
                        "name": pod.metadata.name,
                        "status": pod.status.phase,
                        "node": pod.spec.node_name,
                        "ip": pod.status.pod_ip,
                    }
                    for pod in pods.items
                ]

            elif operation == "get_services":
                services = v1.list_namespaced_service(namespace)
                result = [
                    {
                        "name": svc.metadata.name,
                        "type": svc.spec.type,
                        "cluster_ip": svc.spec.cluster_ip,
                        "ports": [f"{p.port}:{p.target_port}" for p in svc.spec.ports],
                    }
                    for svc in services.items
                ]

            elif operation == "describe":
                if resource_type == "pod":
                    pod = v1.read_namespaced_pod(resource_name, namespace)
                    result = pod.to_dict()

            elif operation == "logs":
                logs = v1.read_namespaced_pod_log(resource_name, namespace)
                result = {"logs": logs}

            elif operation == "scale":
                if resource_type == "deployment":
                    scale = {"spec": {"replicas": replicas}}
                    apps_v1.patch_namespaced_deployment_scale(
                        resource_name, namespace, scale
                    )
                    result = {"scaled_to": replicas}

            elif operation == "restart":
                if resource_type == "deployment":
                    # 通过更新注解触发滚动重启
                    body = {
                        "spec": {
                            "template": {
                                "metadata": {
                                    "annotations": {
                                        "kubectl.kubernetes.io/restartedAt": datetime.utcnow().isoformat()
                                    }
                                }
                            }
                        }
                    }
                    apps_v1.patch_namespaced_deployment(resource_name, namespace, body)
                    result = {"status": "restarted"}

            duration_ms = int((time.time() - start_time) * 1000)

            return ToolResult(
                success=True,
                status=ToolStatus.SUCCESS,
                output=result,
                metadata={
                    "operation": operation,
                    "namespace": namespace,
                },
                duration_ms=duration_ms
            )

        except Exception as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"Kubernetes operation failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )
```

### 3. REST API 工具

```python
import httpx
from typing import Dict, Any, Optional


@register_tool
class RESTAPITool(ITool):
    """REST API 调用工具"""

    @property
    def name(self) -> str:
        return "http_request"

    @property
    def description(self) -> str:
        return "发送 HTTP 请求"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="url",
                type="string",
                description="请求 URL",
                required=True
            ),
            ToolParameter(
                name="method",
                type="string",
                description="HTTP 方法",
                required=False,
                enum=["GET", "POST", "PUT", "DELETE", "PATCH"],
                default="GET"
            ),
            ToolParameter(
                name="headers",
                type="object",
                description="请求头",
                required=False
            ),
            ToolParameter(
                name="body",
                type="object",
                description="请求体",
                required=False
            ),
            ToolParameter(
                name="timeout",
                type="integer",
                description="超时时间（秒）",
                required=False,
                default=30
            ),
        ]

    @property
    def risk_level(self) -> str:
        return "medium"

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """执行 HTTP 请求"""
        import time
        start_time = time.time()

        url = parameters["url"]
        method = parameters.get("method", "GET")
        headers = parameters.get("headers", {})
        body = parameters.get("body")
        timeout = parameters.get("timeout", 30)

        try:
            async with httpx.AsyncClient() as client:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    json=body if body else None,
                    timeout=timeout
                )

                duration_ms = int((time.time() - start_time) * 1000)

                return ToolResult(
                    success=200 <= response.status_code < 300,
                    status=ToolStatus.SUCCESS if 200 <= response.status_code < 300 else ToolStatus.FAILED,
                    output={
                        "status_code": response.status_code,
                        "headers": dict(response.headers),
                        "body": response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text
                    },
                    metadata={
                        "url": url,
                        "method": method,
                    },
                    duration_ms=duration_ms
                )

        except httpx.TimeoutException:
            return ToolResult(
                success=False,
                status=ToolStatus.TIMEOUT,
                error=f"HTTP request timed out after {timeout} seconds",
                duration_ms=int((time.time() - start_time) * 1000)
            )

        except Exception as e:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"HTTP request failed: {str(e)}",
                duration_ms=int((time.time() - start_time) * 1000)
            )
```

## 工具执行引擎

```python
import asyncio
from typing import List, Dict, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ToolExecutionEngine:
    """工具执行引擎"""

    def __init__(self, registry: ToolRegistry):
        self.registry = registry
        self.max_concurrent = 10
        self.semaphore = asyncio.Semaphore(self.max_concurrent)

    async def execute_tool(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
        require_confirmation: bool = True
    ) -> ToolResult:
        """执行单个工具"""

        tool = self.registry.get(tool_name)
        if not tool:
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error=f"Tool not found: {tool_name}"
            )

        # 参数验证
        if not tool.validate_parameters(parameters):
            return ToolResult(
                success=False,
                status=ToolStatus.FAILED,
                error="Invalid parameters"
            )

        # 需要确认的操作
        if require_confirmation and tool.requires_confirmation:
            # 这里应该集成审批流程
            logger.warning(f"Tool {tool_name} requires confirmation but auto-approved")

        async with self.semaphore:
            try:
                logger.info(f"Executing tool: {tool_name}")
                result = await tool.execute(parameters, context)

                # 记录执行日志
                await self._log_execution(tool_name, parameters, result)

                return result

            except Exception as e:
                logger.error(f"Tool execution failed: {tool_name} - {str(e)}")
                return ToolResult(
                    success=False,
                    status=ToolStatus.FAILED,
                    error=f"Tool execution error: {str(e)}"
                )

    async def execute_parallel(
        self,
        tool_calls: List[Dict[str, Any]],
        context: Dict[str, Any]
    ) -> List[ToolResult]:
        """并行执行多个工具"""

        tasks = [
            self.execute_tool(
                call["tool"],
                call["parameters"],
                context
            )
            for call in tool_calls
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 处理异常
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append(ToolResult(
                    success=False,
                    status=ToolStatus.FAILED,
                    error=str(result)
                ))
            else:
                processed_results.append(result)

        return processed_results

    async def _log_execution(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        result: ToolResult
    ):
        """记录执行日志"""
        # 这里应该写入数据库
        log_entry = {
            "tool": tool_name,
            "parameters": parameters,
            "result": result.dict(),
            "timestamp": datetime.utcnow().isoformat(),
        }
        logger.info(f"Tool execution log: {log_entry}")


class ToolExecutionMonitor:
    """工具执行监控"""

    def __init__(self):
        self.metrics = {
            "total_calls": 0,
            "success_calls": 0,
            "failed_calls": 0,
            "timeout_calls": 0,
            "total_duration_ms": 0,
            "tools": {},
        }

    def record(self, tool_name: str, result: ToolResult):
        """记录执行指标"""
        self.metrics["total_calls"] += 1

        if result.success:
            self.metrics["success_calls"] += 1
        elif result.status == ToolStatus.TIMEOUT:
            self.metrics["timeout_calls"] += 1
        else:
            self.metrics["failed_calls"] += 1

        self.metrics["total_duration_ms"] += result.duration_ms

        # 按工具统计
        if tool_name not in self.metrics["tools"]:
            self.metrics["tools"][tool_name] = {
                "calls": 0,
                "success": 0,
                "failed": 0,
                "avg_duration_ms": 0,
            }

        tool_metrics = self.metrics["tools"][tool_name]
        tool_metrics["calls"] += 1
        if result.success:
            tool_metrics["success"] += 1
        else:
            tool_metrics["failed"] += 1

        # 更新平均耗时
        tool_metrics["avg_duration_ms"] = (
            tool_metrics["avg_duration_ms"] * (tool_metrics["calls"] - 1) + result.duration_ms
        ) / tool_metrics["calls"]

    def get_metrics(self) -> Dict[str, Any]:
        """获取指标"""
        return self.metrics
```

## 自定义工具扩展

### 1. 自定义工具模板

```python
# 用户自定义工具示例

class CustomToolTemplate(ITool):
    """自定义工具模板"""

    @property
    def name(self) -> str:
        return "custom_tool"

    @property
    def description(self) -> str:
        return "用户自定义工具描述"

    @property
    def parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="param1",
                type="string",
                description="参数1描述",
                required=True
            ),
        ]

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolResult:
        """自定义执行逻辑"""
        # 用户在这里实现自己的逻辑
        pass
```

### 2. 工具插件系统

```python
import importlib
import inspect
from pathlib import Path


class ToolPluginLoader:
    """工具插件加载器"""

    def __init__(self, plugin_dir: str = "plugins/tools"):
        self.plugin_dir = Path(plugin_dir)

    def load_plugins(self, registry: ToolRegistry):
        """加载所有插件"""
        if not self.plugin_dir.exists():
            return

        for plugin_file in self.plugin_dir.glob("**/*.py"):
            if plugin_file.name.startswith("_"):
                continue

            try:
                # 动态导入模块
                module_name = plugin_file.stem
                spec = importlib.util.spec_from_file_location(module_name, plugin_file)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                # 查找并注册所有工具类
                for name, obj in inspect.getmembers(module):
                    if (
                        inspect.isclass(obj) and
                        issubclass(obj, ITool) and
                        obj != ITool and
                        not inspect.isabstract(obj)
                    ):
                        tool = obj()
                        registry.register(tool)
                        logger.info(f"Loaded plugin tool: {tool.name}")

            except Exception as e:
                logger.error(f"Failed to load plugin {plugin_file}: {str(e)}")
```

## 工具权限控制

```python
from typing import Set


class ToolPermissionManager:
    """工具权限管理"""

    # 角色权限映射
    ROLE_PERMISSIONS = {
        "viewer": {
            "ssh_execute", "netconf_get", "snmp_query",
            "log_analysis", "http_request", "docker_manage",
            "k8s_manage", "system_command"
        },
        "operator": {
            "ssh_execute", "netconf_get", "snmp_query",
            "log_analysis", "http_request", "docker_manage",
            "k8s_manage"
        },
        "engineer": {
            "ssh_execute", "netconf_get", "snmp_query",
            "log_analysis", "http_request", "docker_manage",
            "k8s_manage", "system_command"
        },
        "admin": {"*"},  # 管理员拥有所有权限
    }

    # 工具风险等级限制
    RISK_LEVEL_LIMITS = {
        "viewer": ["low"],
        "operator": ["low", "medium"],
        "engineer": ["low", "medium", "high"],
        "admin": ["low", "medium", "high"],
    }

    def check_permission(
        self,
        user_role: str,
        tool_name: str,
        tool_risk_level: str
    ) -> bool:
        """检查权限"""

        # 检查工具访问权限
        allowed_tools = self.ROLE_PERMISSIONS.get(user_role, set())
        if "*" not in allowed_tools and tool_name not in allowed_tools:
            return False

        # 检查风险等级
        allowed_risks = self.RISK_LEVEL_LIMITS.get(user_role, [])
        if tool_risk_level not in allowed_risks:
            return False

        return True
```

## 最佳实践

### 1. 错误处理

- 所有工具必须捕获异常并返回 `ToolResult`
- 提供清晰的错误信息，便于调试
- 记录详细的执行日志

### 2. 超时控制

- 所有 I/O 操作必须设置超时
- 超时时间应合理（网络操作 30s，本地操作 60s）
- 支持用户自定义超时

### 3. 安全考虑

- 敏感参数（密码、密钥）从 `context` 获取，不直接传参
- 高风险操作需要审批
- 详细的审计日志

### 4. 性能优化

- 使用连接池复用连接
- 异步执行，支持并行调用
- 缓存频繁访问的数据

## 下一步

- [知识库 RAG 设计](./rag-design.md) - 知识库系统设计
- [工作流引擎设计](./workflow-engine.md) - 工作流编排
