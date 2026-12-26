import re
from typing import Any, Dict, List


def _content_terms(text: str) -> List[str]:
    terms = re.findall(r"[A-Za-z0-9]{2,}", text or "")
    chinese = re.sub(r"[^\u4e00-\u9fa5]", " ", text or "")
    for chunk in chinese.split():
        parts = [part for part in re.split(r"[的中是和与在了吗呢吧啊]", chunk) if len(part) >= 2]
        terms.extend(parts)
    unique = []
    for term in terms:
        if term not in unique:
            unique.append(term)
    return unique


def build_claim_cards(answer: str, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sentences = [
        item.strip()
        for item in re.split(r"[。！？\n]", answer or "")
        if item.strip()
        and not item.strip().startswith("依据核对")
        and not item.strip().startswith("结论：")
    ]
    cards = []
    for sentence in sentences[:6]:
        clean = re.sub(r"\[\d+\]", "", sentence).strip().lstrip("-• ").strip()
        if len(clean) < 8 or clean in {"一致点", "差异点", "结论"} or clean.endswith("："):
            continue
        best = None
        best_score = 0.0
        terms = set(_content_terms(clean))
        for source in sources or []:
            text = source.get("full_content") or source.get("content") or ""
            if not terms:
                score = 0.0
            else:
                score = sum(1 for term in terms if term in text) / len(terms)
            if score > best_score:
                best_score = score
                best = source
        status = "supported" if best_score >= 0.34 else "weak"
        cards.append({
            "claim": clean,
            "status": status,
            "cite_id": (best or {}).get("cite_id"),
            "source": (best or {}).get("source"),
            "evidence": ((best or {}).get("full_content") or (best or {}).get("content") or "")[:160],
            "overlap": round(best_score, 2),
        })
    return cards


def build_knowledge_gaps(question: str, sources: List[Dict[str, Any]]) -> List[str]:
    terms = [term for term in _content_terms(question) if len(term) >= 2][:6]
    corpus = "\n".join(
        (item.get("full_content") or item.get("content") or "")
        for item in (sources or [])
    )
    stopwords = {"多少", "什么", "怎么", "是否", "哪些", "如何", "请问", "一致", "对比", "是否一致"}
    missing = [term for term in terms if term not in corpus and term not in stopwords]
    gaps = []
    if missing:
        gaps.append("当前依据里没有直接出现：" + "、".join(missing[:4]))
    if not sources:
        gaps.append("没有检索到可引用的原文片段")
    return gaps
