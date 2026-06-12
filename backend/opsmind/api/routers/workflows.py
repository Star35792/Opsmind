"""
工作流路由 - 占位符
"""

from fastapi import APIRouter

router = APIRouter()

@router.post("/")
async def create_workflow():
    """创建工作流"""
    return {"message": "Create workflow endpoint - to be implemented"}

@router.get("/")
async def list_workflows():
    """列出工作流"""
    return {"workflows": [], "message": "List workflows endpoint - to be implemented"}

@router.post("/{workflow_id}/start")
async def start_workflow(workflow_id: str):
    """启动工作流"""
    return {"message": f"Start workflow {workflow_id} - to be implemented"}