

# import os
# import tempfile
# import time
# from pathlib import Path
# from typing import Any

# from fastapi import FastAPI, File, HTTPException, Query, UploadFile
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.responses import FileResponse
# from fastapi.staticfiles import StaticFiles
# from pydantic import BaseModel, Field

# from src.agent import run_agent
# from src.config import GROQ_MODEL, MAX_CHAT_HISTORY, validate_config
# from src.embeddings import get_embeddings
# from src.grounding import verify_grounding
# from src.ingestion import build_document_records
# from src.memory import get_audit_logs, get_chat_history
# from src.retriever import get_supabase_client, hybrid_retrieve, invalidate_doc_cache
# from src.telemetry import StageTimer

# BASE_DIR = Path(__file__).resolve().parent
# STATIC_DIR = BASE_DIR / "static"
# STATIC_DIR.mkdir(parents=True, exist_ok=True)

# app = FastAPI(
#     title="AegisAI — Agentic Hybrid RAG API",
#     version="1.0.0",
#     description="Backend API for hybrid retrieval, evidence grading, conflict detection, and sliding-window memory.",
# )

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# class ChatRequest(BaseModel):
#     query: str = Field(..., min_length=1, description="User question or message")
#     session_id: str = Field(default="default_session", min_length=1)
#     top_k: int = Field(default=6, ge=1, le=15)


# @app.get("/")
# def serve_frontend():
#     index_file = STATIC_DIR / "index.html"
#     if not index_file.exists():
#         return {"message": "AegisAI API is running. Add static/index.html to view the UI."}
#     return FileResponse(index_file)


# @app.get("/health")
# def health_check():
#     missing_keys = validate_config()
#     return {
#         "status": "ready" if not missing_keys else "missing_env_keys",
#         "model": GROQ_MODEL,
#         "max_chat_history": MAX_CHAT_HISTORY,
#         "missing_env_keys": missing_keys,
#     }


# @app.post("/ingest")
# async def ingest_document(
#     file: UploadFile = File(...),
#     chunk_size: int = Query(default=700, ge=200, le=1500),
#     overlap: int = Query(default=120, ge=0, le=400),
# ):
#     if not file.filename:
#         raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

#     ext = Path(file.filename).suffix.lower()
#     if ext not in {".pdf", ".txt", ".md"}:
#         raise HTTPException(
#             status_code=400,
#             detail=f"Unsupported file type '{ext}'. Allowed formats: .pdf, .txt, .md",
#         )

#     t_start = time.perf_counter()
#     tmp_path: str | None = None
#     try:
#         with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
#             content = await file.read()
#             tmp.write(content)
#             tmp_path = tmp.name

#         records = build_document_records(
#             file_path=tmp_path,
#             file_name=file.filename,
#             chunk_size=chunk_size,
#             overlap=overlap,
#         )
#         if not records:
#             raise HTTPException(
#                 status_code=400,
#                 detail="No extractable text found in the uploaded document.",
#             )

#         t_embed_start = time.perf_counter()
#         texts = [rec["content"] for rec in records]
#         vectors = get_embeddings(texts)
#         embed_ms = int(round((time.perf_counter() - t_embed_start) * 1000))

#         if len(vectors) != len(records):
#             raise HTTPException(
#                 status_code=502,
#                 detail="Embedding count mismatch with generated chunks.",
#             )

#         rows_to_insert = []
#         for rec, emb in zip(records, vectors):
#             rows_to_insert.append(
#                 {
#                     "source_file": rec["file_name"],
#                     "page_number": rec["page_number"],
#                     "chunk_index": rec["chunk_index"],
#                     "content": rec["content"],
#                     "embedding": emb,
#                     "metadata": {"source": "fastapi_ingest", "file_name": rec["file_name"]},
#                 }
#             )

#         t_db_start = time.perf_counter()
#         client = get_supabase_client()
#         batch_size = 50
#         inserted_count = 0
#         for i in range(0, len(rows_to_insert), batch_size):
#             batch = rows_to_insert[i : i + batch_size]
#             client.table("rag_documents").insert(batch).execute()
#             inserted_count += len(batch)
#         db_insert_ms = int(round((time.perf_counter() - t_db_start) * 1000))
#         invalidate_doc_cache()

#         total_ms = int(round((time.perf_counter() - t_start) * 1000))
#         return {
#             "status": "ingested",
#             "file_name": file.filename,
#             "chunks_inserted": inserted_count,
#             "timings_ms": {
#                 "embed_ms": embed_ms,
#                 "db_insert_ms": db_insert_ms,
#                 "total_ms": total_ms,
#             },
#         }
#     except HTTPException:
#         raise
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc
#     finally:
#         if tmp_path and os.path.exists(tmp_path):
#             os.remove(tmp_path)


# @app.post("/chat")
# def chat_endpoint(payload: ChatRequest):
#     timer = StageTimer()
#     try:
#         timer.start("llm")
#         result: dict[str, Any] = run_agent(
#             query=payload.query,
#             session_id=payload.session_id,
#             top_k=payload.top_k,
#         )
#         llm_ms = timer.stop("llm")

#         # Collect evidence chunks & run deterministic grounding check if not already present
#         evidence_chunks: list[dict[str, Any]] = []
#         timer.start("retrieval")
#         try:
#             raw_chunks = hybrid_retrieve(query=payload.query, top_k=payload.top_k)
#             for idx, ch in enumerate(raw_chunks):
#                 evidence_chunks.append(
#                     {
#                         "id": ch.get("id", idx + 1),
#                         "file_name": ch.get("file_name") or ch.get("source_file") or "Uploaded Document",
#                         "page_number": ch.get("page_number", 1),
#                         "chunk_index": ch.get("chunk_index", idx),
#                         "rrf_score": ch.get("rrf_score"),
#                         "similarity": ch.get("similarity"),
#                         "matched_by": ch.get("matched_by", []),
#                         "content": ch.get("content", ""),
#                     }
#                 )
#         except Exception:
#             evidence_chunks = []
#         retrieval_ms = timer.stop("retrieval")

#         answer_text = str(result.get("answer", ""))
#         grounding_report = result.get("grounding") or verify_grounding(answer_text, evidence_chunks)

#         stage_dict = timer.to_dict()
#         timings_ms = result.get("timings_ms") or {
#             "embed_ms": stage_dict["embed_ms"],
#             "retrieval_ms": retrieval_ms,
#             "llm_ms": llm_ms,
#             "latency_ms": result.get("latency_ms", stage_dict["latency_ms"]),
#         }

#         enriched = dict(result)
#         enriched.setdefault("source_chunks", evidence_chunks)
#         enriched["grounding"] = grounding_report
#         enriched["timings_ms"] = timings_ms
#         return enriched
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc


# @app.get("/history/{session_id}")
# def history_endpoint(session_id: str, limit: int = Query(default=MAX_CHAT_HISTORY, ge=1, le=50)):
#     try:
#         messages = get_chat_history(session_id=session_id, limit=limit)
#         return {"session_id": session_id, "count": len(messages), "messages": messages}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch history: {exc}") from exc


# @app.get("/logs")
# def logs_endpoint(limit: int = Query(default=25, ge=1, le=100)):
#     try:
#         logs = get_audit_logs(limit=limit)
#         return {"count": len(logs), "logs": logs}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch logs: {exc}") from exc









# import os
# import tempfile
# import time
# from pathlib import Path
# from typing import Any

# from fastapi import FastAPI, File, HTTPException, Query, UploadFile
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.responses import FileResponse
# from fastapi.staticfiles import StaticFiles
# from pydantic import BaseModel, Field

# from src.agent import run_agent
# from src.config import GROQ_MODEL, MAX_CHAT_HISTORY, validate_config
# from src.embeddings import get_embeddings
# from src.grounding import verify_grounding
# from src.ingestion import build_document_records
# from src.memory import get_audit_logs, get_chat_history
# from src.retriever import get_supabase_client, hybrid_retrieve, invalidate_doc_cache
# from src.telemetry import StageTimer

# BASE_DIR = Path(__file__).resolve().parent
# STATIC_DIR = BASE_DIR / "static"
# STATIC_DIR.mkdir(parents=True, exist_ok=True)

# app = FastAPI(
#     title="AegisAI — Agentic Hybrid RAG API",
#     version="1.0.0",
#     description="Backend API for hybrid retrieval, evidence grading, conflict detection, and sliding-window memory.",
# )

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# class ChatRequest(BaseModel):
#     query: str = Field(..., min_length=1, description="User question or message")
#     session_id: str = Field(default="default_session", min_length=1)
#     top_k: int = Field(default=6, ge=1, le=15)


# @app.get("/")
# def serve_frontend():
#     index_file = STATIC_DIR / "index.html"
#     if not index_file.exists():
#         return {"message": "AegisAI API is running. Add static/index.html to view the UI."}
#     return FileResponse(index_file)


# @app.get("/health")
# def health_check():
#     missing_keys = validate_config()
#     return {
#         "status": "ready" if not missing_keys else "missing_env_keys",
#         "model": GROQ_MODEL,
#         "max_chat_history": MAX_CHAT_HISTORY,
#         "missing_env_keys": missing_keys,
#     }


# @app.post("/ingest")
# async def ingest_document(
#     file: UploadFile = File(...),
#     chunk_size: int = Query(default=700, ge=200, le=1500),
#     overlap: int = Query(default=120, ge=0, le=400),
# ):
#     if not file.filename:
#         raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

#     ext = Path(file.filename).suffix.lower()
#     if ext not in {".pdf", ".txt", ".md"}:
#         raise HTTPException(
#             status_code=400,
#             detail=f"Unsupported file type '{ext}'. Allowed formats: .pdf, .txt, .md",
#         )

#     t_start = time.perf_counter()
#     tmp_path: str | None = None
#     try:
#         with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
#             content = await file.read()
#             tmp.write(content)
#             tmp_path = tmp.name

#         records = build_document_records(
#             file_path=tmp_path,
#             file_name=file.filename,
#             chunk_size=chunk_size,
#             overlap=overlap,
#         )
#         if not records:
#             raise HTTPException(
#                 status_code=400,
#                 detail="No extractable text found in the uploaded document.",
#             )

#         t_embed_start = time.perf_counter()
#         texts = [rec["content"] for rec in records]
#         vectors = get_embeddings(texts)
#         embed_ms = int(round((time.perf_counter() - t_embed_start) * 1000))

#         if len(vectors) != len(records):
#             raise HTTPException(
#                 status_code=502,
#                 detail="Embedding count mismatch with generated chunks.",
#             )

#         rows_to_insert = []
#         for rec, emb in zip(records, vectors):
#             rows_to_insert.append(
#                 {
#                     "source_file": rec["file_name"],
#                     "page_number": rec["page_number"],
#                     "chunk_index": rec["chunk_index"],
#                     "content": rec["content"],
#                     "embedding": emb,
#                     "metadata": {"source": "fastapi_ingest", "file_name": rec["file_name"]},
#                 }
#             )

#         t_db_start = time.perf_counter()
#         client = get_supabase_client()
#         batch_size = 50
#         inserted_count = 0
#         for i in range(0, len(rows_to_insert), batch_size):
#             batch = rows_to_insert[i : i + batch_size]
#             client.table("rag_documents").insert(batch).execute()
#             inserted_count += len(batch)
#         db_insert_ms = int(round((time.perf_counter() - t_db_start) * 1000))
#         invalidate_doc_cache()

#         total_ms = int(round((time.perf_counter() - t_start) * 1000))
#         return {
#             "status": "ingested",
#             "file_name": file.filename,
#             "chunks_inserted": inserted_count,
#             "timings_ms": {
#                 "embed_ms": embed_ms,
#                 "db_insert_ms": db_insert_ms,
#                 "total_ms": total_ms,
#             },
#         }
#     except HTTPException:
#         raise
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc
#     finally:
#         if tmp_path and os.path.exists(tmp_path):
#             os.remove(tmp_path)


# @app.post("/chat")
# def chat_endpoint(payload: ChatRequest):
#     timer = StageTimer()
#     try:
#         timer.start("llm")
#         result: dict[str, Any] = run_agent(
#             query=payload.query,
#             session_id=payload.session_id,
#             top_k=payload.top_k,
#         )
#         llm_ms = timer.stop("llm")

#         # Collect evidence chunks & run deterministic grounding check if not already present
#         evidence_chunks: list[dict[str, Any]] = []
#         timer.start("retrieval")
#         try:
#             raw_chunks = hybrid_retrieve(query=payload.query, top_k=payload.top_k)
#             for idx, ch in enumerate(raw_chunks):
#                 evidence_chunks.append(
#                     {
#                         "id": ch.get("id", idx + 1),
#                         "file_name": ch.get("file_name") or ch.get("source_file") or "Uploaded Document",
#                         "page_number": ch.get("page_number", 1),
#                         "chunk_index": ch.get("chunk_index", idx),
#                         "rrf_score": ch.get("rrf_score"),
#                         "similarity": ch.get("similarity"),
#                         "matched_by": ch.get("matched_by", []),
#                         "content": ch.get("content", ""),
#                     }
#                 )
#         except Exception:
#             evidence_chunks = []
#         retrieval_ms = timer.stop("retrieval")

#         answer_text = str(result.get("answer", ""))
#         grounding_report = result.get("grounding") or verify_grounding(answer_text, evidence_chunks)

#         stage_dict = timer.to_dict()
#         timings_ms = result.get("timings_ms") or {
#             "embed_ms": stage_dict["embed_ms"],
#             "retrieval_ms": retrieval_ms,
#             "llm_ms": llm_ms,
#             "latency_ms": result.get("latency_ms", stage_dict["latency_ms"]),
#         }

#         try:
#             if answer_text.strip():
#                 sb = get_supabase_client()
#                 recent = (
#                     sb.table("rag_audit_logs")
#                     .select("id, question, answer")
#                     .eq("session_id", payload.session_id)
#                     .order("id", desc=True)
#                     .limit(1)
#                     .execute()
#                 )
#                 rows = recent.data or []
#                 if rows and rows[0].get("id") is not None:
#                     sb.table("rag_audit_logs").update(
#                         {"answer": answer_text[:3500]}
#                     ).eq("id", rows[0]["id"]).execute()
#         except Exception:
#             pass

#         enriched = dict(result)
#         enriched.setdefault("source_chunks", evidence_chunks)
#         enriched["grounding"] = grounding_report
#         enriched["timings_ms"] = timings_ms
#         return enriched
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc


# @app.get("/history/{session_id}")
# def history_endpoint(session_id: str, limit: int = Query(default=MAX_CHAT_HISTORY, ge=1, le=50)):
#     try:
#         messages = get_chat_history(session_id=session_id, limit=limit)
#         return {"session_id": session_id, "count": len(messages), "messages": messages}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch history: {exc}") from exc


# @app.get("/logs")
# def logs_endpoint(limit: int = Query(default=25, ge=1, le=100)):
#     try:
#         logs = get_audit_logs(limit=limit)
#         return {"count": len(logs), "logs": logs}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch logs: {exc}") from exc








# import os
# import tempfile
# import time
# from pathlib import Path
# from typing import Any

# from fastapi import FastAPI, File, HTTPException, Query, UploadFile
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.responses import FileResponse
# from fastapi.staticfiles import StaticFiles
# from pydantic import BaseModel, Field

# from src.agent import run_agent
# from src.config import GROQ_MODEL, MAX_CHAT_HISTORY, validate_config
# from src.embeddings import get_embeddings
# from src.grounding import verify_grounding
# from src.ingestion import build_document_records
# from src.memory import get_audit_logs, get_chat_history
# from src.retriever import (
#     clear_all_documents,
#     get_supabase_client,
#     hybrid_retrieve,
#     invalidate_doc_cache,
# )
# from src.telemetry import StageTimer

# BASE_DIR = Path(__file__).resolve().parent
# STATIC_DIR = BASE_DIR / "static"
# STATIC_DIR.mkdir(parents=True, exist_ok=True)

# app = FastAPI(
#     title="AegisAI — Agentic Hybrid RAG API",
#     version="1.0.0",
#     description="Backend API for hybrid retrieval, evidence grading, conflict detection, and sliding-window memory.",
# )

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# class ChatRequest(BaseModel):
#     query: str = Field(..., min_length=1, description="User question or message")
#     session_id: str = Field(default="default_session", min_length=1)
#     top_k: int = Field(default=6, ge=1, le=15)


# @app.get("/")
# def serve_frontend():
#     index_file = STATIC_DIR / "index.html"
#     if not index_file.exists():
#         return {"message": "AegisAI API is running. Add static/index.html to view the UI."}
#     return FileResponse(index_file)


# @app.get("/health")
# def health_check():
#     missing_keys = validate_config()
#     return {
#         "status": "ready" if not missing_keys else "missing_env_keys",
#         "model": GROQ_MODEL,
#         "max_chat_history": MAX_CHAT_HISTORY,
#         "missing_env_keys": missing_keys,
#     }


# @app.post("/ingest")
# async def ingest_document(
#     file: UploadFile = File(...),
#     chunk_size: int = Query(default=700, ge=200, le=1500),
#     overlap: int = Query(default=120, ge=0, le=400),
# ):
#     if not file.filename:
#         raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

#     ext = Path(file.filename).suffix.lower()
#     if ext not in {".pdf", ".txt", ".md"}:
#         raise HTTPException(
#             status_code=400,
#             detail=f"Unsupported file type '{ext}'. Allowed formats: .pdf, .txt, .md",
#         )

#     t_start = time.perf_counter()
#     tmp_path: str | None = None
#     try:
#         with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
#             content = await file.read()
#             tmp.write(content)
#             tmp_path = tmp.name

#         records = build_document_records(
#             file_path=tmp_path,
#             file_name=file.filename,
#             chunk_size=chunk_size,
#             overlap=overlap,
#         )
#         if not records:
#             raise HTTPException(
#                 status_code=400,
#                 detail="No extractable text found in the uploaded document.",
#             )

#         t_embed_start = time.perf_counter()
#         texts = [rec["content"] for rec in records]
#         vectors = get_embeddings(texts)
#         embed_ms = int(round((time.perf_counter() - t_embed_start) * 1000))

#         if len(vectors) != len(records):
#             raise HTTPException(
#                 status_code=502,
#                 detail="Embedding count mismatch with generated chunks.",
#             )

#         rows_to_insert = []
#         for rec, emb in zip(records, vectors):
#             rows_to_insert.append(
#                 {
#                     "source_file": rec["file_name"],
#                     "page_number": rec["page_number"],
#                     "chunk_index": rec["chunk_index"],
#                     "content": rec["content"],
#                     "embedding": emb,
#                     "metadata": {"source": "fastapi_ingest", "file_name": rec["file_name"]},
#                 }
#             )

#         t_db_start = time.perf_counter()
#         clear_all_documents()
#         client = get_supabase_client()
#         batch_size = 50
#         inserted_count = 0
#         for i in range(0, len(rows_to_insert), batch_size):
#             batch = rows_to_insert[i : i + batch_size]
#             client.table("rag_documents").insert(batch).execute()
#             inserted_count += len(batch)
#         db_insert_ms = int(round((time.perf_counter() - t_db_start) * 1000))
#         invalidate_doc_cache()

#         total_ms = int(round((time.perf_counter() - t_start) * 1000))
#         return {
#             "status": "ingested",
#             "file_name": file.filename,
#             "chunks_inserted": inserted_count,
#             "timings_ms": {
#                 "embed_ms": embed_ms,
#                 "db_insert_ms": db_insert_ms,
#                 "total_ms": total_ms,
#             },
#         }
#     except HTTPException:
#         raise
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc
#     finally:
#         if tmp_path and os.path.exists(tmp_path):
#             os.remove(tmp_path)


# @app.post("/chat")
# def chat_endpoint(payload: ChatRequest):
#     timer = StageTimer()
#     try:
#         timer.start("llm")
#         result: dict[str, Any] = run_agent(
#             query=payload.query,
#             session_id=payload.session_id,
#             top_k=payload.top_k,
#         )
#         llm_ms = timer.stop("llm")

#         # Collect evidence chunks & run deterministic grounding check if not already present
#         evidence_chunks: list[dict[str, Any]] = []
#         timer.start("retrieval")
#         try:
#             raw_chunks = hybrid_retrieve(query=payload.query, top_k=payload.top_k)
#             for idx, ch in enumerate(raw_chunks):
#                 evidence_chunks.append(
#                     {
#                         "id": ch.get("id", idx + 1),
#                         "file_name": ch.get("file_name") or ch.get("source_file") or "Uploaded Document",
#                         "page_number": ch.get("page_number", 1),
#                         "chunk_index": ch.get("chunk_index", idx),
#                         "rrf_score": ch.get("rrf_score"),
#                         "similarity": ch.get("similarity"),
#                         "matched_by": ch.get("matched_by", []),
#                         "content": ch.get("content", ""),
#                     }
#                 )
#         except Exception:
#             evidence_chunks = []
#         retrieval_ms = timer.stop("retrieval")

#         answer_text = str(result.get("answer", ""))
#         grounding_report = result.get("grounding") or verify_grounding(answer_text, evidence_chunks)

#         stage_dict = timer.to_dict()
#         timings_ms = result.get("timings_ms") or {
#             "embed_ms": stage_dict["embed_ms"],
#             "retrieval_ms": retrieval_ms,
#             "llm_ms": llm_ms,
#             "latency_ms": result.get("latency_ms", stage_dict["latency_ms"]),
#         }

#         try:
#             if answer_text.strip():
#                 sb = get_supabase_client()
#                 recent = (
#                     sb.table("rag_audit_logs")
#                     .select("id, question, answer")
#                     .eq("session_id", payload.session_id)
#                     .order("id", desc=True)
#                     .limit(1)
#                     .execute()
#                 )
#                 rows = recent.data or []
#                 if rows and rows[0].get("id") is not None:
#                     sb.table("rag_audit_logs").update(
#                         {"answer": answer_text[:3500]}
#                     ).eq("id", rows[0]["id"]).execute()
#         except Exception:
#             pass

#         enriched = dict(result)
#         enriched.setdefault("source_chunks", evidence_chunks)
#         enriched["grounding"] = grounding_report
#         enriched["timings_ms"] = timings_ms
#         return enriched
#     except ValueError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc


# @app.get("/history/{session_id}")
# def history_endpoint(session_id: str, limit: int = Query(default=MAX_CHAT_HISTORY, ge=1, le=50)):
#     try:
#         messages = get_chat_history(session_id=session_id, limit=limit)
#         return {"session_id": session_id, "count": len(messages), "messages": messages}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch history: {exc}") from exc


# @app.get("/logs")
# def logs_endpoint(limit: int = Query(default=25, ge=1, le=100)):
#     try:
#         logs = get_audit_logs(limit=limit)
#         return {"count": len(logs), "logs": logs}
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Failed to fetch logs: {exc}") from exc





import os
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agent import run_agent
from src.config import GROQ_MODEL, MAX_CHAT_HISTORY, validate_config
from src.embeddings import get_embeddings
from src.grounding import verify_grounding
from src.ingestion import build_document_records
from src.memory import get_audit_logs, get_chat_history
from src.retriever import (
    clear_all_documents,
    fetch_all_documents,
    get_supabase_client,
    hybrid_retrieve,
    invalidate_doc_cache,
)
from src.telemetry import StageTimer

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="AegisAI — Agentic Hybrid RAG API",
    version="1.0.0",
    description="Backend API for hybrid retrieval, evidence grading, conflict detection, and sliding-window memory.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, description="User question or message")
    session_id: str = Field(default="default_session", min_length=1)
    top_k: int = Field(default=6, ge=1, le=15)


@app.get("/")
def serve_frontend():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return {"message": "AegisAI API is running. Add static/index.html to view the UI."}
    return FileResponse(index_file)


@app.get("/health")
def health_check():
    missing_keys = validate_config()
    return {
        "status": "ready" if not missing_keys else "missing_env_keys",
        "model": GROQ_MODEL,
        "max_chat_history": MAX_CHAT_HISTORY,
        "missing_env_keys": missing_keys,
    }


@app.post("/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    chunk_size: int = Query(default=400, ge=80, le=1500),
    overlap: int = Query(default=60, ge=0, le=400),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in {".pdf", ".txt", ".md"}:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed formats: .pdf, .txt, .md",
        )

    t_start = time.perf_counter()
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        records = build_document_records(
            file_path=tmp_path,
            file_name=file.filename,
            chunk_size=chunk_size,
            overlap=overlap,
        )
        if not records:
            raise HTTPException(
                status_code=400,
                detail="No extractable text found in the uploaded document.",
            )

        t_embed_start = time.perf_counter()
        texts = [rec["content"] for rec in records]
        vectors = get_embeddings(texts)
        embed_ms = int(round((time.perf_counter() - t_embed_start) * 1000))

        if len(vectors) != len(records):
            raise HTTPException(
                status_code=502,
                detail="Embedding count mismatch with generated chunks.",
            )

        rows_to_insert = []
        for rec, emb in zip(records, vectors):
            rows_to_insert.append(
                {
                    "source_file": rec["file_name"],
                    "page_number": rec["page_number"],
                    "chunk_index": rec["chunk_index"],
                    "content": rec["content"],
                    "embedding": emb,
                    "metadata": {"source": "fastapi_ingest", "file_name": rec["file_name"]},
                }
            )

        t_db_start = time.perf_counter()
        clear_all_documents()
        client = get_supabase_client()
        batch_size = 50
        inserted_count = 0
        for i in range(0, len(rows_to_insert), batch_size):
            batch = rows_to_insert[i : i + batch_size]
            client.table("rag_documents").insert(batch).execute()
            inserted_count += len(batch)
        db_insert_ms = int(round((time.perf_counter() - t_db_start) * 1000))
        invalidate_doc_cache()

        total_ms = int(round((time.perf_counter() - t_start) * 1000))
        return {
            "status": "ingested",
            "file_name": file.filename,
            "chunks_inserted": inserted_count,
            "timings_ms": {
                "embed_ms": embed_ms,
                "db_insert_ms": db_insert_ms,
                "total_ms": total_ms,
            },
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/chat")
def chat_endpoint(payload: ChatRequest):
    timer = StageTimer()
    try:
        timer.start("llm")
        result: dict[str, Any] = run_agent(
            query=payload.query,
            session_id=payload.session_id,
            top_k=payload.top_k,
        )
        llm_ms = timer.stop("llm")

        evidence_chunks: list[dict[str, Any]] = []
        timer.start("retrieval")
        try:
            docs = fetch_all_documents(limit=payload.top_k, force_refresh=False)
            for idx, ch in enumerate(docs):
                evidence_chunks.append(
                    {
                        "id": ch.get("id", idx + 1),
                        "file_name": ch.get("file_name") or ch.get("source_file") or "Uploaded Document",
                        "page_number": ch.get("page_number", 1),
                        "chunk_index": ch.get("chunk_index", idx),
                        "rrf_score": ch.get("rrf_score"),
                        "similarity": ch.get("similarity"),
                        "matched_by": ch.get("matched_by", []),
                        "content": ch.get("content", ""),
                    }
                )
        except Exception:
            evidence_chunks = []
        retrieval_ms = timer.stop("retrieval")

        answer_text = str(result.get("answer", ""))
        grounding_report = result.get("grounding") or verify_grounding(answer_text, evidence_chunks)

        stage_dict = timer.to_dict()
        timings_ms = result.get("timings_ms") or {
            "embed_ms": stage_dict["embed_ms"],
            "retrieval_ms": retrieval_ms,
            "llm_ms": llm_ms,
            "latency_ms": result.get("latency_ms", stage_dict["latency_ms"]),
        }

        enriched = dict(result)
        enriched.setdefault("source_chunks", evidence_chunks)
        enriched["grounding"] = grounding_report
        enriched["timings_ms"] = timings_ms
        return enriched
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc


@app.get("/history/{session_id}")
def history_endpoint(session_id: str, limit: int = Query(default=MAX_CHAT_HISTORY, ge=1, le=50)):
    try:
        messages = get_chat_history(session_id=session_id, limit=limit)
        return {"session_id": session_id, "count": len(messages), "messages": messages}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch history: {exc}") from exc


@app.get("/logs")
def logs_endpoint(limit: int = Query(default=25, ge=1, le=100)):
    try:
        logs = get_audit_logs(limit=limit)
        return {"count": len(logs), "logs": logs}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch logs: {exc}") from exc








