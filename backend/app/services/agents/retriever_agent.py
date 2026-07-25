from typing import Optional, List
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.services.rag.vector_store import get_vector_store
from app.core.config import settings


class RetrieverAgent(BaseAgent):
    """
    检索增强 Agent
    负责：向量检索 → 重排序 → 相关文档筛选
    """
    
    def __init__(self):
        super().__init__(name="RetrieverAgent", priority=3)  # HIGH priority
        
        self.top_k = settings.TOP_K
        self.similarity_threshold = settings.SIMILARITY_THRESHOLD
    
    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行向量检索
        """
        query = kwargs.get('query', context.user_query)
        
        if not query:
            raise ValueError("缺少查询内容")
        
        # 1. 获取向量存储
        vector_store = get_vector_store()
        
        # 2. 执行检索
        retriever = vector_store.as_retriever(
            search_kwargs={"k": self.top_k}
        )
        docs = retriever.invoke(query)
        
        # 3. 相似度过滤（如果支持）
        # 注意：PGVector 的相似度过滤需要额外实现
        filtered_docs = docs  # 暂时不过滤
        
        # 4. 提取文档内容和元数据
        contexts = [doc.page_content for doc in filtered_docs]
        sources = [
            {
                'content': doc.page_content[:200] + '...',
                'source': doc.metadata.get('source', '未知'),
                'chunk_id': doc.metadata.get('chunk_id', 0)
            }
            for doc in filtered_docs
        ]
        
        # 5. 保存到上下文
        context.metadata['query'] = query
        context.metadata['retrieved_count'] = len(filtered_docs)
        context.metadata['top_k'] = self.top_k
        context.retrieved_docs = filtered_docs
        context.metadata['sources'] = sources
        context.metadata['contexts'] = contexts
        
        return context