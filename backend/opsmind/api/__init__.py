"""
OpsMind API 模块
"""

from fastapi import FastAPI
from opsmind.api.routers import auth, agents, workflows, knowledge

def create_app() -> FastAPI:
    """创建 FastAPI 应用"""
    app = FastAPI(
        title="OpsMind API",
        description="智能运维平台 API",
        version="0.1.0",
    )

    # 注册路由
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
    app.include_router(agents.router, prefix="/api/v1/agents", tags=["Agents"])
    app.include_router(workflows.router, prefix="/api/v1/workflows", tags=["Workflows"])
    app.include_router(knowledge.router, prefix="/api/v1/knowledge", tags=["Knowledge"])

    return app