# OpsMind - 智能运维平台

<div align="center">

**为运维工作注入智能**

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue-3.3+-brightgreen.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](./README_EN.md) | 简体中文

</div>

---

## 📖 项目简介

**OpsMind** 是一个基于 AI Agent 的智能运维平台，结合 HCIE-DataCom 网络知识和 Linux 系统经验，为企业提供智能化的 IT 运维解决方案。

### 核心特性

- 🤖 **多 Agent 协作** - 网络运维、系统运维、DevOps 三类专业 Agent
- 🔧 **工具集成** - SSH、NetConf、SNMP、Docker、Kubernetes 等运维工具
- 📚 **知识增强** - 基于 RAG 的运维知识库，支持智能检索
- 🔄 **工作流引擎** - 可视化编排运维流程，自动化执行
- 🔐 **安全可控** - 完善的权限管理和审计日志
- 💰 **成本可控** - 支持自定义 LLM API，灵活选择模型

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    用户交互层                            │
│              (Vue 3 + WebSocket 实时通信)                │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    Agent 编排层                          │
│            (LangGraph + 工作流引擎)                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│  │ Network  │  │  System  │  │  DevOps  │            │
│  │  Agent   │  │  Agent   │  │  Agent   │            │
│  └──────────┘  └──────────┘  └──────────┘            │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    工具执行层                            │
│   SSH | NetConf | SNMP | Docker | K8s | REST API      │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    知识增强层                            │
│              (Qdrant + RAG 检索)                        │
└─────────────────────────────────────────────────────────┘
```

## 🚀 快速开始

### 环境要求

- Python 3.11+
- uv（Python 包管理工具）
- Node.js 18+
- PostgreSQL 15+
- Redis 7+
- Milvus 2.3+

### 安装 uv

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 安装步骤

```bash
# 克隆仓库
git clone https://github.com/Star35792/OpsMind.git
cd OpsMind

# 创建虚拟环境并安装依赖（使用 uv）
uv venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
uv pip install -e .

# 或直接同步依赖
uv sync

# 前端安装
cd frontend
npm install

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件配置 PostgreSQL、Milvus、Redis 等

# 启动服务
docker-compose up -d
```

### 访问系统

- 前端界面：http://localhost:3000
- API 文档：http://localhost:8000/docs
- API 接口：http://localhost:8000/api/v1

## 📚 文档

详细的设计文档请查看 [docs](./docs/) 目录：

- [Agent 架构设计](./docs/agent-architecture.md)
- [工具集成方案](./docs/tool-integration.md)
- [知识库 RAG 设计](./docs/rag-design.md)
- [用户 API 配置](./docs/user-api-config.md)
- [工作流引擎设计](./docs/workflow-engine.md)

## 🛠️ 技术栈

### 后端
- **框架**: FastAPI
- **Agent**: LangGraph + LangChain
- **数据库**: PostgreSQL
- **向量库**: Milvus
- **缓存**: Redis
- **包管理**: uv

### 前端
- **框架**: Vue 3 + TypeScript
- **UI**: Element Plus
- **状态管理**: Pinia
- **构建工具**: Vite

### 部署
- **容器化**: Docker + Docker Compose
- **编排**: Kubernetes（可选）
- **监控**: Prometheus + Grafana

## 🎯 开发路线

- [x] 需求分析和架构设计
- [ ] 基础设施搭建
  - [ ] 项目结构
  - [ ] 数据库模型
  - [ ] API 框架
- [ ] 核心功能开发
  - [ ] Agent 框架
  - [ ] 工具集成
  - [ ] 知识库系统
- [ ] 前端界面
  - [ ] Agent 对话界面
  - [ ] 工作流设计器
  - [ ] 监控大屏
- [ ] 测试和优化
  - [ ] 单元测试
  - [ ] 集成测试
  - [ ] 性能优化

## 🤝 贡献指南

欢迎贡献代码、报告问题或提出建议！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

## 📄 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

## 📞 联系方式

- 项目主页：https://github.com/Star35792/OpsMind
- 问题反馈：https://github.com/Star35792/OpsMind/issues

---

<div align="center">

**OpsMind - 让每一次运维决策都充满智慧**

Made with ❤️ by OpsMind Team

</div>
