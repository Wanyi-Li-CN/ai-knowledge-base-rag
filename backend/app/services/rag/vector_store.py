from typing import List, Optional, Tuple
import re

from langchain_core.documents import Document
from langchain_postgres import PGVector
from sqlalchemy import create_engine, text

from app.core.config import settings
from app.services.rag.embedding_factory import get_embeddings

COLLECTION_NAME = "knowledge_base"


def get_vector_store():
    """获取 pgvector 向量存储实例"""
    embeddings = get_embeddings()
    return PGVector(
        embeddings=embeddings,
        collection_name=COLLECTION_NAME,
        connection=settings.DATABASE_URL,
        use_jsonb=True,
    )


def add_document_to_vector_store(texts: list, metadatas: list = None):
    """将文本块添加到向量库"""
    vector_store = get_vector_store()
    vector_store.add_texts(texts, metadatas=metadatas)
    return len(texts)


def _source_filter(sources: Optional[List[str]]):
    if not sources:
        return None
    if len(sources) == 1:
        return {"source": sources[0]}
    return {"source": {"$in": sources}}


def search_with_similarity(query: str, k: int, sources: Optional[List[str]] = None):
    """
    按余弦距离检索，并转换成 0~1 的相似度。
    PGVector 默认返回距离，数值越小越相近。
    """
    vector_store = get_vector_store()
    kwargs = {"k": k}
    source_filter = _source_filter(sources)
    if source_filter:
        kwargs["filter"] = source_filter
    pairs = vector_store.similarity_search_with_score(query, **kwargs)
    results = []
    for doc, distance in pairs:
        similarity = max(0.0, min(1.0, 1.0 - float(distance)))
        results.append((doc, similarity))
    return results


def _query_terms(query: str) -> List[str]:
    text = query or ""
    terms = re.findall(r"[A-Za-z0-9]{2,}", text)
    chinese = re.sub(r"[^\u4e00-\u9fa5]", " ", text)
    for chunk in chinese.split():
        parts = [part for part in re.split(r"[的中是和与在了吗呢吧啊]", chunk) if part]
        for part in parts:
            if len(part) >= 2:
                terms.append(part)
            if len(part) >= 4:
                for index in range(len(part) - 1):
                    terms.append(part[index:index + 2])
    unique = []
    for term in terms:
        if term not in unique:
            unique.append(term)
    unique.sort(key=len, reverse=True)
    return unique[:10]


def keyword_search(query: str, k: int, sources: Optional[List[str]] = None) -> List[Tuple[Document, float]]:
    """按关键词命中比例做全文召回，补足纯向量检索对专有名词不敏感的问题。"""
    terms = _query_terms(query)
    if not terms:
        return []

    engine = create_engine(settings.DATABASE_URL)
    clauses = " OR ".join([f"e.document ILIKE :term{i}" for i in range(len(terms))])
    params = {f"term{i}": f"%{term}%" for i, term in enumerate(terms)}
    params["collection"] = COLLECTION_NAME
    params["limit"] = max(k * 3, k)

    source_sql = ""
    if sources:
        source_sql = " AND e.cmetadata->>'source' = ANY(:sources)"
        params["sources"] = sources

    sql = text(
        f"""
        SELECT e.document, e.cmetadata
        FROM langchain_pg_embedding e
        JOIN langchain_pg_collection c ON e.collection_id = c.uuid
        WHERE c.name = :collection
          AND ({clauses})
          {source_sql}
        LIMIT :limit
        """
    )

    scored = []
    seen = set()
    with engine.connect() as conn:
        rows = conn.execute(sql, params).fetchall()

    for document, metadata in rows:
        metadata = dict(metadata or {})
        key = (metadata.get("source"), metadata.get("chunk_id"), document)
        if key in seen:
            continue
        seen.add(key)
        hit = sum(1 for term in terms if term.lower() in (document or "").lower())
        score = hit / len(terms)
        scored.append((
            Document(page_content=document or "", metadata=metadata),
            score,
        ))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:k]


def delete_by_source(filename: str) -> int:
    """删除某份文档对应的全部向量切片。"""
    engine = create_engine(settings.DATABASE_URL)
    sql = text(
        """
        DELETE FROM langchain_pg_embedding e
        USING langchain_pg_collection c
        WHERE e.collection_id = c.uuid
          AND c.name = :collection
          AND e.cmetadata->>'source' = :filename
        """
    )
    with engine.begin() as conn:
        result = conn.execute(sql, {"collection": COLLECTION_NAME, "filename": filename})
        return result.rowcount or 0
