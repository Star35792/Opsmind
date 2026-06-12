# OpsMind - Intelligent Operations Platform

<div align="center">

**Inject Intelligence into Operations**

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue-3.3+-brightgreen.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

English | [简体中文](./README.md)

</div>

---

## 📖 Overview

**OpsMind** is an AI Agent-based intelligent operations platform that combines HCIE-DataCom network knowledge with Linux system experience to provide intelligent IT operations solutions for enterprises.

### Key Features

- 🤖 **Multi-Agent Collaboration** - Network, System, and DevOps specialized agents
- 🔧 **Tool Integration** - SSH, NetConf, SNMP, Docker, Kubernetes and more
- 📚 **Knowledge Enhancement** - RAG-based operations knowledge base with intelligent retrieval
- 🔄 **Workflow Engine** - Visual workflow orchestration with automated execution
- 🔐 **Security & Control** - Comprehensive permission management and audit logs
- 💰 **Cost Control** - Support for custom LLM APIs with flexible model selection

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    User Interface Layer                  │
│              (Vue 3 + WebSocket Real-time)               │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    Agent Orchestration Layer             │
│            (LangGraph + Workflow Engine)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│  │ Network  │  │  System  │  │  DevOps  │            │
│  │  Agent   │  │  Agent   │  │  Agent   │            │
│  └──────────┘  └──────────┘  └──────────┘            │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    Tool Execution Layer                  │
│   SSH | NetConf | SNMP | Docker | K8s | REST API      │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                    Knowledge Enhancement Layer           │
│              (Qdrant + RAG Retrieval)                    │
└─────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Requirements

- Python 3.11+
- Node.js 18+
- PostgreSQL 15+
- Redis 7+
- Qdrant 1.7+

### Installation

```bash
# Clone repository
git clone https://github.com/Star35792/OpsMind.git
cd OpsMind

# Backend setup
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Frontend setup
cd ../frontend
npm install

# Configure environment
cp .env.example .env
# Edit .env file to configure database, Redis, etc.

# Start services
docker-compose up -d
```

### Access

- Frontend: http://localhost:3000
- API Docs: http://localhost:8000/docs
- API Endpoint: http://localhost:8000/api/v1

## 📚 Documentation

Detailed design documents in [docs](./docs/) directory:

- [Agent Architecture](./docs/agent-architecture.md)
- [Tool Integration](./docs/tool-integration.md)
- [Knowledge RAG Design](./docs/rag-design.md)
- [User API Config](./docs/user-api-config.md)
- [Workflow Engine](./docs/workflow-engine.md)

## 🛠️ Tech Stack

### Backend
- **Framework**: FastAPI
- **Agent**: LangGraph + LangChain
- **Database**: PostgreSQL
- **Vector Store**: Qdrant
- **Cache**: Redis
- **Task Queue**: Celery

### Frontend
- **Framework**: Vue 3 + TypeScript
- **UI**: Element Plus
- **State**: Pinia
- **Build**: Vite

### Deployment
- **Container**: Docker + Docker Compose
- **Orchestration**: Kubernetes (optional)
- **Monitoring**: Prometheus + Grafana

## 🎯 Roadmap

- [x] Requirement analysis and architecture design
- [ ] Infrastructure setup
  - [ ] Project structure
  - [ ] Database models
  - [ ] API framework
- [ ] Core features
  - [ ] Agent framework
  - [ ] Tool integration
  - [ ] Knowledge system
- [ ] Frontend UI
  - [ ] Agent chat interface
  - [ ] Workflow designer
  - [ ] Monitoring dashboard
- [ ] Testing & optimization
  - [ ] Unit tests
  - [ ] Integration tests
  - [ ] Performance tuning

## 🤝 Contributing

Contributions are welcome!

1. Fork the repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request

## 📄 License

MIT License - see [LICENSE](LICENSE) file

## 📞 Contact

- Project: https://github.com/Star35792/OpsMind
- Issues: https://github.com/Star35792/OpsMind/issues

---

<div align="center">

**OpsMind - Intelligent Decisions for Every Operation**

Made with ❤️ by OpsMind Team

</div>