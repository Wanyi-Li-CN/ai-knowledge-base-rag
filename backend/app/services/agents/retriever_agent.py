import re
from typing import List, Optional, Tuple

from app.services.agents.base_agent import BaseAgent, AgentContext
from app.services.rag.vector_store import _query_terms, keyword_search, search_with_similarity
from app.core.config import settings


class RetrieverAgent(BaseAgent):
    """
    检索增强 Agent
    负责：向量召回 + 关键词召回 → 融合去重 → 相似度过滤 → 重排 → 截取 Top-K
    """

    def __init__(self):
        super().__init__(name="RetrieverAgent", priority=3)

        self.top_k = settings.TOP_K
        self.similarity_threshold = settings.SIMILARITY_THRESHOLD
        self.candidate_k = max(self.top_k * 2, self.top_k + 2)

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        query = kwargs.get('query', context.user_query)
        sources = kwargs.get('sources', context.metadata.get('document_names'))

        if not query:
            raise ValueError("缺少查询内容")

        vector_hits = search_with_similarity(query, k=self.candidate_k, sources=sources)
        keyword_hits = keyword_search(query, k=self.candidate_k, sources=sources)
        candidates = self._merge(vector_hits, keyword_hits)
        ranked = self._rerank(query, candidates)

        passed = [
            item for item in ranked
            if item[1] >= self.similarity_threshold or item[3] >= 0.5
        ]
        low_confidence = False
        if not passed and ranked:
            passed = ranked[:1]
            low_confidence = True

        selected = passed[: self.top_k]
        docs = [item[0] for item in selected]

        contexts = [doc.page_content for doc in docs]
        sources_payload = [
            {
                'content': doc.page_content[:280] + ('...' if len(doc.page_content) > 280 else ''),
                'full_content': doc.page_content,
                'source': doc.metadata.get('source', '未知'),
                'chunk_id': doc.metadata.get('chunk_id', 0),
                'score': round(item[1], 3),
                'rerank_score': round(item[2], 3),
                'cite_id': index + 1,
            }
            for index, (doc, item) in enumerate(zip(docs, selected))
        ]

        context.metadata['query'] = query
        context.metadata['retrieved_count'] = len(docs)
        context.metadata['candidate_count'] = len(candidates)
        context.metadata['vector_hits'] = len(vector_hits)
        context.metadata['keyword_hits'] = len(keyword_hits)
        context.metadata['top_k'] = self.top_k
        context.metadata['similarity_threshold'] = self.similarity_threshold
        context.metadata['low_confidence'] = low_confidence
        context.metadata['document_names'] = sources or []
        context.retrieved_docs = docs
        context.metadata['sources'] = sources_payload
        context.metadata['contexts'] = contexts

        return context

    def _merge(self, vector_hits: List[Tuple], keyword_hits: List[Tuple]) -> List[Tuple]:
        merged = {}
        for doc, similarity in vector_hits:
            key = self._doc_key(doc)
            merged[key] = [doc, similarity, 0.0]
        for doc, keyword_score in keyword_hits:
            key = self._doc_key(doc)
            if key in merged:
                merged[key][2] = max(merged[key][2], keyword_score)
            else:
                merged[key] = [doc, 0.45 * keyword_score, keyword_score]
        return [(item[0], item[1], item[2]) for item in merged.values()]

    def _doc_key(self, doc) -> tuple:
        return (
            doc.metadata.get('source'),
            doc.metadata.get('chunk_id'),
            (doc.page_content or "")[:80],
        )

    def _rerank(self, query: str, candidates: List[Tuple]) -> List[Tuple]:
        """向量相似度、关键词覆盖和召回通道综合排序。"""
        query_terms = set(_query_terms(query))
        ranked = []
        for doc, similarity, keyword_score in candidates:
            overlap = self._term_overlap(query_terms, doc.page_content)
            rerank_score = 0.6 * similarity + 0.25 * overlap + 0.15 * keyword_score
            ranked.append((doc, similarity, rerank_score, keyword_score))
        ranked.sort(key=lambda item: item[2], reverse=True)
        return ranked

    def _term_overlap(self, query_terms: set, text: str) -> float:
        if not query_terms:
            return 0.0
        hit = sum(1 for term in query_terms if term in text)
        return hit / len(query_terms)
