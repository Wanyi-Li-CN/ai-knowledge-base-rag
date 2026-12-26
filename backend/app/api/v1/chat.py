from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import time
from app.services.agents.runtime import orchestrator
from app.services.metrics import record_chat

router = APIRouter()

class ChatRequest(BaseModel):
    question: str
    knowledge_base_id: Optional[int] = None
    history: Optional[List[dict]] = []
    document_names: Optional[List[str]] = None
    mode: Optional[str] = "qa"

class Source(BaseModel):
    content: str
    source: str
    score: Optional[float] = None
    rerank_score: Optional[float] = None
    chunk_id: Optional[int] = None
    cite_id: Optional[int] = None
    full_content: Optional[str] = None

class ChatResponse(BaseModel):
    answer: str
    sources: List[Source] = []
    status: str = "success"
    agent_status: Optional[dict] = None
    agent_history: Optional[List[dict]] = None
    hallucination_check: Optional[dict] = None
    follow_ups: Optional[List[str]] = None
    retrieval: Optional[dict] = None
    latency_ms: Optional[int] = None
    mode: Optional[str] = "qa"
    conflicts: Optional[List[dict]] = None
    claim_cards: Optional[List[dict]] = None
    knowledge_gaps: Optional[List[str]] = None
    compliance: Optional[dict] = None

@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest):
    started = time.perf_counter()
    try:
        print("=" * 50)
        print("=== Agent 协同问答 ===")
        print(f"问题: {request.question}")

        result = await orchestrator.chat(
            question=request.question,
            history=request.history,
            document_names=request.document_names,
            mode=request.mode or "qa",
        )

        answer = result.get('answer', '未获取到回答')
        sources_data = result.get('sources', [])

        sources = [
            Source(
                content=s.get('content', ''),
                source=s.get('source', '未知'),
                score=s.get('score'),
                rerank_score=s.get('rerank_score'),
                chunk_id=s.get('chunk_id'),
                cite_id=s.get('cite_id'),
                full_content=s.get('full_content'),
            )
            for s in sources_data
        ]

        latency_ms = int((time.perf_counter() - started) * 1000)
        hallucination_check = result.get('hallucination_check') or {}
        record_chat(
            latency_ms=latency_ms,
            status=result.get('status', 'success'),
            retrieved_count=len(sources),
            hallucination_action=hallucination_check.get('action'),
            hybrid_hits={
                "vector": (result.get("retrieval") or {}).get("vector_hits", 0),
                "keyword": (result.get("retrieval") or {}).get("keyword_hits", 0),
            },
        )

        print(f"回答: {answer[:100]}...")
        print(f"Agent 执行历史: {orchestrator.get_execution_history()}")
        print("=" * 50)

        return ChatResponse(
            answer=answer,
            sources=sources,
            status=result.get('status', 'success'),
            agent_status=orchestrator.get_agent_status(),
            agent_history=result.get('agent_history') or orchestrator.get_execution_history(),
            hallucination_check=result.get('hallucination_check'),
            follow_ups=result.get('follow_ups') or [],
            retrieval=result.get('retrieval'),
            latency_ms=latency_ms,
            mode=result.get('mode') or request.mode or "qa",
            conflicts=result.get('conflicts') or [],
            claim_cards=result.get('claim_cards') or [],
            knowledge_gaps=result.get('knowledge_gaps') or [],
            compliance=result.get('compliance'),
        )

    except Exception as e:
        print(f"!!! 异常发生: {type(e).__name__}: {str(e)}")
        import traceback
        traceback.print_exc()
        print("=" * 50)
        message = str(e)
        if "Free quota exhausted" in message or "AllocationQuota" in message:
            message = "阿里云向量模型免费额度已用完，请在百炼控制台开通付费或更换可用的 Embedding Key。"
        elif "Connection refused" in message or "Failed to create vector extension" in message:
            message = "数据库未启动，请先启动本机 PostgreSQL。"
        raise HTTPException(status_code=500, detail=message)
