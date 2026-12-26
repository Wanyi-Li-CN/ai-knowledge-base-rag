from fastapi import APIRouter
from app.services.agents.runtime import orchestrator

router = APIRouter()

@router.get("/status")
async def get_all_agent_status():
    """获取所有 Agent 状态"""
    history = [
        {"agent": item.get("agent"), "status": item.get("status")}
        for item in orchestrator.get_execution_history()
    ]
    return {
        "agents": orchestrator.get_agent_status(),
        "history": history,
    }

@router.post("/clear-history")
async def clear_history():
    """清空执行历史"""
    orchestrator.clear_history()
    return {"message": "执行历史已清空"}

@router.post("/reset")
async def reset_agents():
    """重置所有 Agent"""
    orchestrator.clear_history()
    orchestrator.scheduler.reset_status()
    return {
        "message": "所有 Agent 已重置",
        "agents": orchestrator.get_agent_status()
    }
