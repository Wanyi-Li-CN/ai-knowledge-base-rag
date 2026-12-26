import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRY_PATH = os.path.join(BASE_DIR, "data", "documents.json")


def _ensure_parent() -> None:
    os.makedirs(os.path.dirname(REGISTRY_PATH), exist_ok=True)


def load_documents() -> List[Dict[str, Any]]:
    if not os.path.exists(REGISTRY_PATH):
        return []
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_documents(documents: List[Dict[str, Any]]) -> None:
    _ensure_parent()
    with open(REGISTRY_PATH, "w", encoding="utf-8") as handle:
        json.dump(documents, handle, ensure_ascii=False, indent=2)


def upsert_document(record: Dict[str, Any]) -> Dict[str, Any]:
    documents = load_documents()
    filename = record.get("filename")
    updated = False
    for index, item in enumerate(documents):
        if item.get("filename") == filename:
            documents[index] = {**item, **record, "updated_at": datetime.now().isoformat(timespec="seconds")}
            updated = True
            break
    if not updated:
        record = {**record, "updated_at": datetime.now().isoformat(timespec="seconds")}
        documents.append(record)
    save_documents(documents)
    return record


def get_document(filename: str) -> Optional[Dict[str, Any]]:
    for item in load_documents():
        if item.get("filename") == filename:
            return item
    return None


def delete_document(filename: str) -> bool:
    documents = load_documents()
    kept = [item for item in documents if item.get("filename") != filename]
    if len(kept) == len(documents):
        return False
    save_documents(kept)
    return True


def build_suggested_questions(documents: Optional[List[Dict[str, Any]]] = None, limit: int = 6) -> List[str]:
    items = documents if documents is not None else load_documents()
    questions: List[str] = []
    for item in items:
        if item.get("status") not in (None, "ready"):
            continue
        filename = item.get("filename") or "这份文档"
        stem = os.path.splitext(filename)[0]
        for point in item.get("key_points") or []:
            text = str(point).strip().rstrip("。；;")
            if not text:
                continue
            question = f"{stem}中，{text}是什么？"
            if question not in questions:
                questions.append(question)
            if len(questions) >= limit:
                return questions
        summary = (item.get("summary") or "").strip()
        question = f"{stem}主要讲了什么？"
        if question not in questions:
            questions.append(question)
        if len(questions) >= limit:
            return questions
    return questions
