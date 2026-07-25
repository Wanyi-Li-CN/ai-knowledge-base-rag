from fastapi import APIRouter
from app.services.agents.orchestration import AgentOrchestrator

router = APIRouter()
orchestrator = AgentOrchestrator()

@router.get("/status")
async def get_all_agent_status():
    """获取所有 Agent 状态"""
    return {
        "agents": orchestrator.get_agent_status(),
        "history": orchestrator.get_execution_history()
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
    return {
        "message": "所有 Agent 已重置",
        "agents": orchestrator.get_agent_status()
    }