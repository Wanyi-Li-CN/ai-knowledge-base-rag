from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException
from typing import List
import os
from urllib.parse import unquote
from app.services.agents.runtime import orchestrator
from app.services.document_registry import (
    load_documents,
    upsert_document,
    delete_document,
    build_suggested_questions,
)
from app.services.rag.vector_store import add_document_to_vector_store, delete_by_source

router = APIRouter()

async def process_document(file_path: str, filename: str, size: int):
    """后台处理文档：解析 Agent -> 加工 Agent -> 向量入库"""
    upsert_document({
        "filename": filename,
        "size": size,
        "status": "processing",
        "chunk_count": 0,
        "summary": "",
        "key_points": [],
    })
    try:
        print(f"=== 开始处理文档: {filename} ===")
        delete_by_source(filename)
        context = await orchestrator.process_document(file_path, filename)
        chunks = context.chunks or []
        print(f"文档解析完成，切片数: {len(chunks)}")

        if not chunks:
            upsert_document({
                "filename": filename,
                "size": size,
                "status": "failed",
                "chunk_count": 0,
                "summary": "",
                "key_points": [],
                "error": "切片结果为空",
            })
            return

        metadatas = [{"source": filename, "chunk_id": i} for i in range(len(chunks))]
        count = add_document_to_vector_store(chunks, metadatas)
        print(f"向量入库完成: {count} 个向量")

        upsert_document({
            "filename": filename,
            "size": size,
            "status": "ready",
            "chunk_count": count,
            "summary": context.metadata.get("summary", ""),
            "key_points": context.metadata.get("key_points", []),
        })
    except Exception as e:
        print(f"文档处理失败: {str(e)}")
        upsert_document({
            "filename": filename,
            "size": size,
            "status": "failed",
            "chunk_count": 0,
            "summary": "",
            "key_points": [],
            "error": str(e),
        })

@router.post("/upload")
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...)
):
    os.makedirs("uploads", exist_ok=True)
    results = []
    for file in files:
        content = await file.read()
        file_path = os.path.join("uploads", file.filename)
        with open(file_path, "wb") as f:
            f.write(content)

        background_tasks.add_task(process_document, file_path, file.filename, len(content))

        results.append({
            "filename": file.filename,
            "size": len(content),
            "status": "processing"
        })
    return {"message": f"成功上传 {len(results)} 个文件，正在后台处理", "files": results}

@router.get("/list")
async def list_documents():
    documents = load_documents()
    known = {item.get("filename") for item in documents}
    upload_dir = "uploads"
    if os.path.isdir(upload_dir):
        for name in os.listdir(upload_dir):
            path = os.path.join(upload_dir, name)
            if not os.path.isfile(path) or name in known or name.startswith("."):
                continue
            record = {
                "filename": name,
                "size": os.path.getsize(path),
                "status": "ready",
                "chunk_count": None,
                "summary": "",
                "key_points": [],
            }
            documents.append(record)
            upsert_document(record)
    return {"documents": documents}

@router.get("/suggestions")
async def suggested_questions():
    listed = await list_documents()
    return {"questions": build_suggested_questions(listed.get("documents") or [])}

@router.delete("/item")
async def remove_document(filename: str):
    filename = unquote(filename)
    if not filename:
        raise HTTPException(status_code=400, detail="缺少文件名")

    deleted_vectors = delete_by_source(filename)
    delete_document(filename)

    upload_path = os.path.join("uploads", filename)
    if os.path.isfile(upload_path):
        os.remove(upload_path)

    return {
        "message": f"已删除 {filename}",
        "deleted_vectors": deleted_vectors,
    }
