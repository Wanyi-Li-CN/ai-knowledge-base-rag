from app.services.agents.orchestration import AgentOrchestrator

# 问答、文档处理和状态查询共用同一个编排器，前端轮询才能看到真实执行进度
orchestrator = AgentOrchestrator()
