from typing import Optional, List, Dict, Any
from app.services.agents.base_agent import AgentContext
from app.services.agents.scheduler import SchedulerAgent
from app.services.agents.doc_parser_agent import DocParserAgent
from app.services.agents.retriever_agent import RetrieverAgent
from app.services.agents.qa_agent import QAAgent
from app.services.agents.hallucination_detector import HallucinationDetector
from app.services.agents.processor_agent import ProcessorAgent
from app.services.agents.conflict_agent import ConflictAgent
from app.services.agents.compliance_agent import ComplianceAgent
from app.services.agents.compare_agent import CompareAgent
from app.services.insights import build_claim_cards, build_knowledge_gaps
from app.services.rag.vector_store import search_with_similarity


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
            HallucinationDetector(),
            ProcessorAgent(),
            ConflictAgent(),
            ComplianceAgent(),
            CompareAgent(),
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
        self.scheduler.reset_status()
        self.scheduler.clear_history()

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
        
        # 解析完成后做摘要和要点提取
        text = ""
        if context.chunks:
            text = "\n".join(context.chunks)
        context = await self.scheduler.run_single_agent(
            'ProcessorAgent',
            context,
            text=text,
            filename=filename
        )
        
        return context
    
    def _retrieval_query(self, question: str, history: Optional[List[Dict]]) -> str:
        """追问时把上一轮用户问题拼进检索，避免“那二线城市呢”这类指代丢失。"""
        previous_questions = [
            (item.get("content") or "").strip()
            for item in (history or [])
            if item.get("role") == "user" and (item.get("content") or "").strip()
        ]
        if not previous_questions:
            return question
        last_question = previous_questions[-1]
        if last_question == question:
            return question
        return f"{last_question} {question}"

    async def chat(
        self, 
        question: str,
        history: Optional[List[Dict]] = None,
        document_names: Optional[List[str]] = None,
        mode: str = "qa",
    ) -> Dict[str, Any]:
        """
        问答场景
        流程：RetrieverAgent → QAAgent → HallucinationDetector
        """
        self.scheduler.reset_status()
        self.scheduler.clear_history()

        context = AgentContext()
        context.user_query = question
        context.metadata['history'] = history or []
        context.metadata['document_names'] = document_names or []
        retrieval_query = self._retrieval_query(question, history)
        mode = mode or "qa"

        if mode == "compare":
            return await self._compare(question, document_names or [])
        
        # 1. 检索
        context = await self.scheduler.run_single_agent(
            'RetrieverAgent',
            context,
            query=retrieval_query,
            sources=document_names or None
        )
        
        # 2. 检查是否有检索结果
        if not context.metadata.get('contexts'):
            scope = "所选文档" if document_names else "知识库"
            return {
                'answer': f'{scope}中暂无相关内容，请换个问法或调整文档范围。',
                'sources': [],
                'status': 'no_results',
                'hallucination_check': None,
                'follow_ups': [],
                'retrieval': {
                    'query': retrieval_query,
                    'vector_hits': context.metadata.get('vector_hits', 0),
                    'keyword_hits': context.metadata.get('keyword_hits', 0),
                    'retrieved_count': 0,
                }
            }
        
        # 3. 问答生成或合规核对
        if mode == "compliance":
            context = await self.scheduler.run_single_agent(
                'ComplianceAgent',
                context,
                statement=question,
                contexts=context.metadata.get('contexts', []),
                sources=context.metadata.get('sources', []),
            )
        else:
            context = await self.scheduler.run_single_agent(
                'QAAgent',
                context,
                query=question,
                contexts=context.metadata.get('contexts', []),
                sources=context.metadata.get('sources', []),
                history=history or []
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
        
        # 5. 跨文档冲突检测
        context = await self.scheduler.run_single_agent(
            'ConflictAgent',
            context,
            sources=context.metadata.get('sources', []),
        )

        # 6. 构建返回结果
        sources = context.metadata.get('sources', [])
        hallucination_check = context.metadata.get('hallucination_check', {})
        
        return {
            'answer': context.answer,
            'sources': sources,
            'status': 'success',
            'mode': mode,
            'agent_history': self.scheduler.get_history(),
            'hallucination_check': hallucination_check,
            'follow_ups': self._build_follow_ups(question, sources),
            'conflicts': context.metadata.get('conflicts', []),
            'claim_cards': build_claim_cards(context.answer or "", sources),
            'knowledge_gaps': build_knowledge_gaps(question, sources),
            'compliance': context.metadata.get('compliance'),
            'retrieval': {
                'query': retrieval_query,
                'vector_hits': context.metadata.get('vector_hits', 0),
                'keyword_hits': context.metadata.get('keyword_hits', 0),
                'retrieved_count': context.metadata.get('retrieved_count', 0),
                'low_confidence': context.metadata.get('low_confidence', False),
            }
        }

    async def _compare(self, question: str, document_names: List[str]) -> Dict[str, Any]:
        if len(document_names) < 2:
            return {
                'answer': '文档对比需要先勾选至少两份文档。',
                'sources': [],
                'status': 'no_results',
                'mode': 'compare',
                'follow_ups': [],
                'conflicts': [],
                'claim_cards': [],
                'knowledge_gaps': ['请在资料库中勾选两份文档后再对比'],
            }

        left_name, right_name = document_names[0], document_names[1]
        left_hits = search_with_similarity(question, k=3, sources=[left_name])
        right_hits = search_with_similarity(question, k=3, sources=[right_name])
        left_contexts = [doc.page_content for doc, _ in left_hits]
        right_contexts = [doc.page_content for doc, _ in right_hits]

        context = AgentContext()
        context.user_query = question
        context = await self.scheduler.run_single_agent(
            'CompareAgent',
            context,
            query=question,
            left_name=left_name,
            right_name=right_name,
            left_contexts=left_contexts,
            right_contexts=right_contexts,
        )

        sources = []
        cite_id = 1
        for doc, score in left_hits + right_hits:
            sources.append({
                'content': doc.page_content[:280],
                'full_content': doc.page_content,
                'source': doc.metadata.get('source', '未知'),
                'chunk_id': doc.metadata.get('chunk_id', 0),
                'score': round(score, 3),
                'cite_id': cite_id,
            })
            cite_id += 1

        context.metadata['sources'] = sources
        context = await self.scheduler.run_single_agent(
            'ConflictAgent',
            context,
            sources=sources,
        )

        return {
            'answer': context.answer,
            'sources': sources,
            'status': 'success',
            'mode': 'compare',
            'agent_history': self.scheduler.get_history(),
            'hallucination_check': None,
            'follow_ups': [f"{left_name}和{right_name}还有哪些不同？"],
            'conflicts': context.metadata.get('conflicts', []),
            'claim_cards': build_claim_cards(context.answer or "", sources),
            'knowledge_gaps': build_knowledge_gaps(question, sources),
        }

    def _build_follow_ups(self, question: str, sources: List[Dict[str, Any]]) -> List[str]:
        follow_ups = []
        seen_docs = []
        for item in sources:
            name = item.get("source")
            if name and name not in seen_docs:
                seen_docs.append(name)
        if seen_docs:
            follow_ups.append(f"{seen_docs[0]}里还有哪些相关规定？")
        if len(seen_docs) > 1:
            follow_ups.append(f"{seen_docs[0]}和{seen_docs[1]}的说法是否一致？")
        follow_ups.append("请把刚才的回答再压缩成三条要点。")
        return [item for item in follow_ups if item != question][:3]
    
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