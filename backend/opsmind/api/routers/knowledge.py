"""
知识库路由 - 占位符
"""

from fastapi import APIRouter

router = APIRouter()

@router.post("/documents")
async def add_document():
    """添加文档"""
    return {"message": "Add document endpoint - to be implemented"}

@router.post("/search")
async def search_knowledge():
    """搜索知识"""
    return {"results": [], "message": "Search knowledge endpoint - to be implemented"}

@router.get("/collections")
async def list_collections():
    """列出知识集合"""
    return {
        "collections": [
            {"name": "network_config", "description": "网络配置模板"},
            {"name": "troubleshooting", "description": "故障案例"},
            {"name": "best_practices", "description": "最佳实践"},
            {"name": "device_manuals", "description": "设备手册"},
        ]
    }