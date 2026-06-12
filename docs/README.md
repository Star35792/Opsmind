# OpsMind - 智能运维平台

## 项目概览

**OpsMind** 是一个智能运维 Agent 平台，基于 HCIE-DataCom 网络知识和 Linux 系统经验构建，为运维工作注入智能。

## 设计文档

### 核心架构

1. **[Agent 架构设计](./agent-architecture.md)**
   - 多 Agent 协作架构
   - 网络运维、系统运维、DevOps 三类 Agent
   - 状态机设计和工作流程
   - Agent 协作机制和冲突解决

### 工具集成

2. **[运维工具集成方案](./tool-integration.md)**
   - SSH、NetConf、SNMP 网络工具
   - Docker、Kubernetes 容器管理
   - 日志分析和系统命令工具
   - 统一工具接口和权限控制

### 知识库系统

3. **[知识库 RAG 设计](./rag-design.md)**
   - 基于 Qdrant 的向量检索
   - 文档处理和分块策略
   - 混合检索（向量 + 关键词）
   - 知识导入和管理

### 用户配置

4. **[用户自定义 API 配置](./user-api-config.md)**
   - 支持 OpenAI、Claude、本地模型等
   - 统一 LLM 接口适配
   - 成本跟踪和速率限制
   - 安全的凭证管理

### 工作流引擎

5. **[工作流引擎设计](./workflow-engine.md)**
   - 可视化流程编排
   - DAG 任务调度
   - 多种触发器支持
   - 预定义工作流模板

## 技术栈

- **后端**: Python 3.11+ / FastAPI
- **Agent 框架**: LangGraph + LangChain
- **前端**: Vue 3 + TypeScript + Element Plus
- **LLM**: 用户自定义 API
- **数据库**: PostgreSQL + Qdrant
- **消息队列**: Redis
- **部署**: Docker Compose / Kubernetes

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 18+
- PostgreSQL 15+
- Redis 7+
- Qdrant 1.7+

### 开发计划

1. **第一阶段**：基础设施搭建
2. **第二阶段**：核心功能开发
3. **第三阶段**：前端界面实现
4. **第四阶段**：测试和优化

## 贡献指南

待补充

## 许可证

待定
