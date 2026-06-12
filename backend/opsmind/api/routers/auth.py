"""
认证路由 - 占位符
"""

from fastapi import APIRouter

router = APIRouter()

@router.post("/login")
async def login():
    """登录"""
    return {"message": "Login endpoint - to be implemented"}

@router.post("/register")
async def register():
    """注册"""
    return {"message": "Register endpoint - to be implemented"}