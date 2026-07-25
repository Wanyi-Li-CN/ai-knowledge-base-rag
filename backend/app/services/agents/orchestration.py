from typing import Optional, List, Dict, Any
from app.services.agents.base_agent import AgentContext
from app.services.agents.scheduler import SchedulerAgent
from app.services.agents.doc_parser_agent import DocParserAgent
from app.services.agents.retriever_agent import RetrieverAgent
from app.services.agents.qa_agent import QAAgent
from app.services.agents.hallucination_detector import HallucinationDetector  # 新增
from app.core.config import settings


class AgentOrchestrator:
    """
    Agent 协同编排器
    负责：统一入口 → 场景路由 → 执行调度 → 结果返回
    """
    
    def __init__(self):
        self.scheduler = SchedulerAgent()
        self._register_default_agents()
    
    def _register_default_agents(self):
        """
        注册默认 Agent
        """
        agents = [
            DocParserAgent(),
            RetrieverAgent(),
            QAAgent(),
            HallucinationDetector(),  # 新增：幻觉检测 Agent
        ]
        self.scheduler.register_agents(agents)
    
    async def process_document(
        self, 
        file_path: str, 
        filename: str
    ) -> AgentContext:
        """
        处理文档场景
        流程：DocParserAgent → (向量入库由外部调用)
        """
        context = AgentContext()
        context.metadata['file_path'] = file_path
        context.metadata['filename'] = filename
        
        # 执行文档解析
        context = await self.scheduler.run_single_agent(
            'DocParserAgent',
            context,
            file_path=file_path,
            filename=filename
        )
        
        return context
    
    async def chat(
        self, 
        question: str,
        history: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        问答场景
        流程：RetrieverAgent → QAAgent → HallucinationDetector
        """
        context = AgentContext()
        context.user_query = question
        context.metadata['history'] = history or []
        
        # 1. 检索
        context = await self.scheduler.run_single_agent(
            'RetrieverAgent',
            context,
            query=question
        )
        
        # 2. 检查是否有检索结果
        if not context.metadata.get('contexts'):
            return {
                'answer': '知识库中暂无相关内容，请先上传文档。',
                'sources': [],
                'status': 'no_results',
                'hallucination_check': None
            }
        
        # 3. 问答生成
        context = await self.scheduler.run_single_agent(
            'QAAgent',
            context,
            query=question,
            contexts=context.metadata.get('contexts', [])
        )
        
        # 4. 🔥 幻觉检测（新增）
        context = await self.scheduler.run_single_agent(
            'HallucinationDetector',
            context,
            answer=context.answer,
            query=question,
            contexts=context.metadata.get('contexts', []),
            sources=context.metadata.get('sources', [])
        )
        
        # 5. 构建返回结果
        sources = context.metadata.get('sources', [])
        hallucination_check = context.metadata.get('hallucination_check', {})
        
        return {
            'answer': context.answer,
            'sources': sources,
            'status': 'success',
            'agent_history': self.scheduler.get_history(),
            'hallucination_check': hallucination_check  # 返回检测结果
        }
    
    async def full_pipeline(
        self,
        file_path: str,
        filename: str,
        question: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        完整流程（文档处理 + 问答）
        """
        # 1. 处理文档
        context = await self.process_document(file_path, filename)
        
        if not context.chunks:
            return {
                'status': 'failed',
                'error': '文档解析失败',
                'chunk_count': 0
            }
        
        # 2. 如果有问题，执行问答
        if question:
            chat_result = await self.chat(question)
            return {
                'status': 'success',
                'chunk_count': len(context.chunks),
                'chat': chat_result,
                'agent_history': self.scheduler.get_history()
            }
        
        return {
            'status': 'success',
            'chunk_count': len(context.chunks),
            'message': '文档处理完成，可以进行问答',
            'agent_history': self.scheduler.get_history()
        }
    
    def get_agent_status(self) -> Dict[str, str]:
        """
        获取所有 Agent 状态
        """
        return self.scheduler.get_agent_status()
    
    def get_execution_history(self) -> List[Dict]:
        """
        获取执行历史
        """
        return self.scheduler.get_history()
    
    def clear_history(self) -> None:
        """
        清空执行历史
        """
        self.scheduler.clear_history()