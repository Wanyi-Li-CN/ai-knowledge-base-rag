from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from app.services.agents.orchestration import AgentOrchestrator

router = APIRouter()

# 全局编排器实例
orchestrator = AgentOrchestrator()

class ChatRequest(BaseModel):
    question: str
    knowledge_base_id: Optional[int] = None
    history: Optional[List[dict]] = []

class Source(BaseModel):
    content: str
    source: str

class ChatResponse(BaseModel):
    answer: str
    sources: List[Source] = []
    agent_status: Optional[dict] = None

@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        print("=" * 50)
        print("=== Agent 协同问答 ===")
        print(f"问题: {request.question}")
        
        # 使用 Agent 编排器处理问答
        result = await orchestrator.chat(
            question=request.question,
            history=request.history
        )
        
        # 提取回答和来源
        answer = result.get('answer', '未获取到回答')
        sources_data = result.get('sources', [])
        
        sources = [
            Source(
                content=s.get('content', ''),
                source=s.get('source', '未知')
            )
            for s in sources_data
        ]
        
        print(f"回答: {answer[:100]}...")
        print(f"Agent 执行历史: {orchestrator.get_execution_history()}")
        print("=" * 50)
        
        return ChatResponse(
            answer=answer,
            sources=sources,
            agent_status=orchestrator.get_agent_status()
        )
        
    except Exception as e:
        print(f"!!! 异常发生: {type(e).__name__}: {str(e)}")
        import traceback
        traceback.print_exc()
        print("=" * 50)
        raise HTTPException(status_code=500, detail=f"问答失败: {str(e)}")