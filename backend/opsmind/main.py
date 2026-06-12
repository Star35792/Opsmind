"""
OpsMind 应用入口
"""

from opsmind.api import create_app
from opsmind.config import get_settings
import uvicorn

# 创建应用
app = create_app()

# 根路径
@app.get("/")
async def root():
    """根路径"""
    return {
        "name": "OpsMind API",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }

# 健康检查
@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "healthy"}

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.APP_DEBUG,
    )
