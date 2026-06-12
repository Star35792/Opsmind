"""
Agent 路由 - 占位符
"""

from fastapi import APIRouter

router = APIRouter()

@router.post("/execute")
async def execute_agent():
    """执行 Agent"""
    return {"message": "Agent execute endpoint - to be implemented"}

@router.get("/types")
async def get_agent_types():
    """获取 Agent 类型列表"""
    return {
        "agents": [
            {"type": "network", "name": "NetworkOps Agent", "description": "网络运维 Agent"},
            {"type": "system", "name": "SystemOps Agent", "description": "系统运维 Agent"},
            {"type": "devops", "name": "DevOps Agent", "description": "DevOps Agent"},
        ]
    }