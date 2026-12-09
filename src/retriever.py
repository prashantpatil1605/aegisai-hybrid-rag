

# import time
# from typing import Any

# from rank_bm25 import BM25Okapi
# from supabase import Client, create_client

# from src.config import SUPABASE_KEY, SUPABASE_URL
# from src.embeddings import get_embeddings

# _DOC_CACHE: dict[str, Any] = {"rows": None, "expires_at": 0.0}
# _CACHE_TTL_SEC = 60.0


# def get_supabase_client() -> Client:
#     if not SUPABASE_URL or not SUPABASE_KEY:
#         raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")
#     return create_client(SUPABASE_URL, SUPABASE_KEY)


# def invalidate_doc_cache() -> None:
#     """Call after /ingest so newly added chunks appear immediately."""
#     _DOC_CACHE["rows"] = None
#     _DOC_CACHE["expires_at"] = 0.0


# def _normalize_doc(row: dict[str, Any]) -> dict[str, Any]:
#     item = dict(row)
#     meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
#     resolved_name = (
#         item.get("source_file")
#         or item.get("file_name")
#         or meta.get("source_file")
#         or meta.get("file_name")
#         or "Uploaded Document"
#     )
#     item["source_file"] = resolved_name
#     item["file_name"] = resolved_name
#     if item.get("page_number") is None:
#         item["page_number"] = meta.get("page_number", 1)
#     return item


# def fetch_all_documents(limit: int = 500, force_refresh: bool = False) -> list[dict]:
#     """Fetch stored chunks from rag_documents for BM25 indexing (with short TTL cache)."""
#     now = time.monotonic()
#     if (
#         not force_refresh
#         and _DOC_CACHE["rows"] is not None
#         and now < _DOC_CACHE["expires_at"]
#     ):
#         return list(_DOC_CACHE["rows"])

#     client = get_supabase_client()
#     response = (
#         client.table("rag_documents")
#         .select("id, source_file, page_number, chunk_index, content, metadata")
#         .limit(limit)
#         .execute()
#     )
#     rows = response.data or []
#     normalized = [_normalize_doc(row) for row in rows]
#     _DOC_CACHE["rows"] = normalized
#     _DOC_CACHE["expires_at"] = now + _CACHE_TTL_SEC
#     return list(normalized)


# def vector_search(query: str, match_count: int = 8, match_threshold: float = 0.25) -> list[dict]:
#     """Run semantic similarity search using Supabase pgvector RPC."""
#     client = get_supabase_client()
#     query_embedding = get_embeddings(query)[0]

#     response = client.rpc(
#         "match_rag_documents",
#         {
#             "query_embedding": query_embedding,
#             "match_count": match_count,
#             "match_threshold": match_threshold,
#         },
#     ).execute()

#     results = [_normalize_doc(item) for item in (response.data or [])]
#     for item in results:
#         item["retrieval_source"] = "vector"
#     return results


# def bm25_search(query: str, documents: list[dict], top_k: int = 8) -> list[dict]:
#     """Run lexical keyword search using BM25 over stored chunks."""
#     if not documents or not query.strip():
#         return []

#     tokenized_corpus = [doc.get("content", "").lower().split() for doc in documents]
#     bm25 = BM25Okapi(tokenized_corpus)
#     scores = bm25.get_scores(query.lower().split())

#     ranked = sorted(
#         zip(documents, scores),
#         key=lambda pair: pair[1],
#         reverse=True,
#     )[:top_k]

#     results: list[dict] = []
#     for doc, score in ranked:
#         if score > 0:
#             item = _normalize_doc(doc)
#             item["bm25_score"] = float(score)
#             item["retrieval_source"] = "bm25"
#             results.append(item)
#     return results


# def _chunk_key(doc: dict) -> str:
#     if doc.get("id") is not None:
#         return str(doc["id"])
#     return f"{doc.get('file_name', '')}:{doc.get('page_number', '')}:{doc.get('chunk_index', '')}:{doc.get('content', '')[:40]}"


# def hybrid_retrieve(query: str, top_k: int = 6, rrf_k: int = 60) -> list[dict]:
#     """Combine pgvector and BM25 rankings using Reciprocal Rank Fusion (RRF)."""
#     vec_docs = vector_search(query=query, match_count=max(top_k + 2, 8))
#     all_docs = fetch_all_documents()
#     kw_docs = bm25_search(query=query, documents=all_docs, top_k=max(top_k + 2, 8))

#     fused_scores: dict[str, float] = {}
#     doc_map: dict[str, dict] = {}
#     sources_map: dict[str, set[str]] = {}

#     for rank, doc in enumerate(vec_docs, start=1):
#         key = _chunk_key(doc)
#         doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("vector")

#     for rank, doc in enumerate(kw_docs, start=1):
#         key = _chunk_key(doc)
#         if key not in doc_map:
#             doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("bm25")

#     ranked_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)[:top_k]

#     merged_results: list[dict] = []
#     for key in ranked_keys:
#         item = _normalize_doc(doc_map[key])
#         item["rrf_score"] = round(fused_scores[key], 6)
#         item["matched_by"] = sorted(sources_map[key])
#         merged_results.append(item)

#     return merged_results









# import time
# from typing import Any

# from rank_bm25 import BM25Okapi
# from supabase import Client, create_client

# from src.config import SUPABASE_KEY, SUPABASE_URL
# from src.embeddings import get_embeddings

# _DOC_CACHE: dict[str, Any] = {"rows": None, "expires_at": 0.0}
# _CACHE_TTL_SEC = 60.0


# def get_supabase_client() -> Client:
#     if not SUPABASE_URL or not SUPABASE_KEY:
#         raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")
#     return create_client(SUPABASE_URL, SUPABASE_KEY)


# def invalidate_doc_cache() -> None:
#     """Call after /ingest so newly added chunks appear immediately."""
#     _DOC_CACHE["rows"] = None
#     _DOC_CACHE["expires_at"] = 0.0


# def _normalize_doc(row: dict[str, Any]) -> dict[str, Any]:
#     item = dict(row)
#     meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
#     resolved_name = (
#         item.get("source_file")
#         or item.get("file_name")
#         or meta.get("source_file")
#         or meta.get("file_name")
#         or "Uploaded Document"
#     )
#     item["source_file"] = resolved_name
#     item["file_name"] = resolved_name
#     if item.get("page_number") is None:
#         item["page_number"] = meta.get("page_number", 1)
#     return item


# def fetch_all_documents(limit: int = 500, force_refresh: bool = False) -> list[dict]:
#     """Fetch stored chunks from rag_documents for BM25 indexing (with short TTL cache)."""
#     now = time.monotonic()
#     if (
#         not force_refresh
#         and _DOC_CACHE["rows"] is not None
#         and now < _DOC_CACHE["expires_at"]
#     ):
#         return list(_DOC_CACHE["rows"])

#     client = get_supabase_client()
#     response = (
#         client.table("rag_documents")
#         .select("id, source_file, page_number, chunk_index, content, metadata")
#         .order("id", desc=True)
#         .limit(limit)
#         .execute()
#     )
#     rows = response.data or []
#     normalized = [_normalize_doc(row) for row in rows]
#     _DOC_CACHE["rows"] = normalized
#     _DOC_CACHE["expires_at"] = now + _CACHE_TTL_SEC
#     return list(normalized)


# def vector_search(query: str, match_count: int = 8, match_threshold: float = 0.25) -> list[dict]:
#     """Run semantic similarity search using Supabase pgvector RPC."""
#     client = get_supabase_client()
#     query_embedding = get_embeddings(query)[0]

#     response = client.rpc(
#         "match_rag_documents",
#         {
#             "query_embedding": query_embedding,
#             "match_count": match_count,
#             "match_threshold": match_threshold,
#         },
#     ).execute()

#     results = [_normalize_doc(item) for item in (response.data or [])]
#     for item in results:
#         item["retrieval_source"] = "vector"
#     return results


# def bm25_search(query: str, documents: list[dict], top_k: int = 8) -> list[dict]:
#     """Run lexical keyword search using BM25 over stored chunks."""
#     if not documents or not query.strip():
#         return []

#     tokenized_corpus = [doc.get("content", "").lower().split() for doc in documents]
#     bm25 = BM25Okapi(tokenized_corpus)
#     scores = bm25.get_scores(query.lower().split())

#     ranked = sorted(
#         zip(documents, scores),
#         key=lambda pair: pair[1],
#         reverse=True,
#     )[:top_k]

#     results: list[dict] = []
#     for doc, score in ranked:
#         if score > 0:
#             item = _normalize_doc(doc)
#             item["bm25_score"] = float(score)
#             item["retrieval_source"] = "bm25"
#             results.append(item)
#     return results


# def _chunk_key(doc: dict) -> str:
#     if doc.get("id") is not None:
#         return str(doc["id"])
#     return f"{doc.get('file_name', '')}:{doc.get('page_number', '')}:{doc.get('chunk_index', '')}:{doc.get('content', '')[:40]}"


# def hybrid_retrieve(query: str, top_k: int = 6, rrf_k: int = 60) -> list[dict]:
#     """Combine pgvector and BM25 rankings using Reciprocal Rank Fusion (RRF)."""
#     vec_docs = vector_search(query=query, match_count=max(top_k + 2, 8))
#     all_docs = fetch_all_documents(force_refresh=True)
#     kw_docs = bm25_search(query=query, documents=all_docs, top_k=max(top_k + 2, 8))

#     fused_scores: dict[str, float] = {}
#     doc_map: dict[str, dict] = {}
#     sources_map: dict[str, set[str]] = {}

#     for rank, doc in enumerate(vec_docs, start=1):
#         key = _chunk_key(doc)
#         doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("vector")

#     for rank, doc in enumerate(kw_docs, start=1):
#         key = _chunk_key(doc)
#         if key not in doc_map:
#             doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("bm25")

#     ranked_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)[:top_k]

#     merged_results: list[dict] = []
#     for key in ranked_keys:
#         item = _normalize_doc(doc_map[key])
#         item["rrf_score"] = round(fused_scores[key], 6)
#         item["matched_by"] = sorted(sources_map[key])
#         merged_results.append(item)

#     return merged_results







# import time
# from typing import Any

# from rank_bm25 import BM25Okapi
# from supabase import Client, create_client

# from src.config import SUPABASE_KEY, SUPABASE_URL
# from src.embeddings import get_embeddings

# _DOC_CACHE: dict[str, Any] = {"rows": None, "expires_at": 0.0}
# _CACHE_TTL_SEC = 60.0


# def get_supabase_client() -> Client:
#     if not SUPABASE_URL or not SUPABASE_KEY:
#         raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")
#     return create_client(SUPABASE_URL, SUPABASE_KEY)


# def invalidate_doc_cache() -> None:
#     """Call after /ingest so newly added chunks appear immediately."""
#     _DOC_CACHE["rows"] = None
#     _DOC_CACHE["expires_at"] = 0.0


# def clear_all_documents() -> None:
#     """Delete all existing chunks from rag_documents before indexing a new document."""
#     client = get_supabase_client()
#     try:
#         client.table("rag_documents").delete().neq("id", 0).execute()
#     except Exception:
#         client.table("rag_documents").delete().not_.is_("id", "null").execute()
#     invalidate_doc_cache()


# def _normalize_doc(row: dict[str, Any]) -> dict[str, Any]:
#     item = dict(row)
#     meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
#     resolved_name = (
#         item.get("source_file")
#         or item.get("file_name")
#         or meta.get("source_file")
#         or meta.get("file_name")
#         or "Uploaded Document"
#     )
#     item["source_file"] = resolved_name
#     item["file_name"] = resolved_name
#     if item.get("page_number") is None:
#         item["page_number"] = meta.get("page_number", 1)
#     return item


# def fetch_all_documents(limit: int = 500, force_refresh: bool = False) -> list[dict]:
#     """Fetch stored chunks from rag_documents for BM25 indexing (with short TTL cache)."""
#     now = time.monotonic()
#     if (
#         not force_refresh
#         and _DOC_CACHE["rows"] is not None
#         and now < _DOC_CACHE["expires_at"]
#     ):
#         return list(_DOC_CACHE["rows"])

#     client = get_supabase_client()
#     response = (
#         client.table("rag_documents")
#         .select("id, source_file, page_number, chunk_index, content, metadata")
#         .order("id", desc=True)
#         .limit(limit)
#         .execute()
#     )
#     rows = response.data or []
#     normalized = [_normalize_doc(row) for row in rows]
#     _DOC_CACHE["rows"] = normalized
#     _DOC_CACHE["expires_at"] = now + _CACHE_TTL_SEC
#     return list(normalized)


# def vector_search(query: str, match_count: int = 8, match_threshold: float = 0.25) -> list[dict]:
#     """Run semantic similarity search using Supabase pgvector RPC."""
#     client = get_supabase_client()
#     query_embedding = get_embeddings(query)[0]

#     response = client.rpc(
#         "match_rag_documents",
#         {
#             "query_embedding": query_embedding,
#             "match_count": match_count,
#             "match_threshold": match_threshold,
#         },
#     ).execute()

#     results = [_normalize_doc(item) for item in (response.data or [])]
#     for item in results:
#         item["retrieval_source"] = "vector"
#     return results


# def bm25_search(query: str, documents: list[dict], top_k: int = 8) -> list[dict]:
#     """Run lexical keyword search using BM25 over stored chunks."""
#     if not documents or not query.strip():
#         return []

#     tokenized_corpus = [doc.get("content", "").lower().split() for doc in documents]
#     bm25 = BM25Okapi(tokenized_corpus)
#     scores = bm25.get_scores(query.lower().split())

#     ranked = sorted(
#         zip(documents, scores),
#         key=lambda pair: pair[1],
#         reverse=True,
#     )[:top_k]

#     results: list[dict] = []
#     for doc, score in ranked:
#         if score > 0:
#             item = _normalize_doc(doc)
#             item["bm25_score"] = float(score)
#             item["retrieval_source"] = "bm25"
#             results.append(item)
#     return results


# def _chunk_key(doc: dict) -> str:
#     if doc.get("id") is not None:
#         return str(doc["id"])
#     return f"{doc.get('file_name', '')}:{doc.get('page_number', '')}:{doc.get('chunk_index', '')}:{doc.get('content', '')[:40]}"


# def hybrid_retrieve(query: str, top_k: int = 6, rrf_k: int = 60) -> list[dict]:
#     """Combine pgvector and BM25 rankings using Reciprocal Rank Fusion (RRF)."""
#     vec_docs = vector_search(query=query, match_count=max(top_k + 2, 8))
#     all_docs = fetch_all_documents(force_refresh=True)
#     kw_docs = bm25_search(query=query, documents=all_docs, top_k=max(top_k + 2, 8))

#     fused_scores: dict[str, float] = {}
#     doc_map: dict[str, dict] = {}
#     sources_map: dict[str, set[str]] = {}

#     for rank, doc in enumerate(vec_docs, start=1):
#         key = _chunk_key(doc)
#         doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("vector")

#     for rank, doc in enumerate(kw_docs, start=1):
#         key = _chunk_key(doc)
#         if key not in doc_map:
#             doc_map[key] = doc
#         fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
#         sources_map.setdefault(key, set()).add("bm25")

#     ranked_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)[:top_k]

#     merged_results: list[dict] = []
#     for key in ranked_keys:
#         item = _normalize_doc(doc_map[key])
#         item["rrf_score"] = round(fused_scores[key], 6)
#         item["matched_by"] = sorted(sources_map[key])
#         merged_results.append(item)

#     return merged_results






import time
from typing import Any

from rank_bm25 import BM25Okapi
from supabase import Client, create_client

from src.config import SUPABASE_KEY, SUPABASE_URL
from src.embeddings import get_embeddings

_DOC_CACHE: dict[str, Any] = {"rows": None, "expires_at": 0.0}
_CACHE_TTL_SEC = 60.0


def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def invalidate_doc_cache() -> None:
    """Call after /ingest so newly added chunks appear immediately."""
    _DOC_CACHE["rows"] = None
    _DOC_CACHE["expires_at"] = 0.0


def clear_all_documents() -> None:
    """Delete all existing chunks from rag_documents before indexing a new document."""
    client = get_supabase_client()
    try:
        client.table("rag_documents").delete().neq("id", 0).execute()
    except Exception:
        client.table("rag_documents").delete().not_.is_("id", "null").execute()
    invalidate_doc_cache()


def _normalize_doc(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    resolved_name = (
        item.get("source_file")
        or item.get("file_name")
        or meta.get("source_file")
        or meta.get("file_name")
        or "Uploaded Document"
    )
    item["source_file"] = resolved_name
    item["file_name"] = resolved_name
    if item.get("page_number") is None:
        item["page_number"] = meta.get("page_number", 1)
    return item


def fetch_all_documents(limit: int = 500, force_refresh: bool = False) -> list[dict]:
    """Fetch stored chunks from rag_documents for BM25 indexing (with short TTL cache)."""
    now = time.monotonic()
    if (
        not force_refresh
        and _DOC_CACHE["rows"] is not None
        and now < _DOC_CACHE["expires_at"]
    ):
        return list(_DOC_CACHE["rows"])

    client = get_supabase_client()
    response = (
        client.table("rag_documents")
        .select("id, source_file, page_number, chunk_index, content, metadata")
        .order("id", desc=True)
        .limit(limit)
        .execute()
    )
    rows = response.data or []
    normalized = [_normalize_doc(row) for row in rows]
    _DOC_CACHE["rows"] = normalized
    _DOC_CACHE["expires_at"] = now + _CACHE_TTL_SEC
    return list(normalized)


def vector_search(query: str, match_count: int = 8, match_threshold: float = 0.25) -> list[dict]:
    """Run semantic similarity search using Supabase pgvector RPC."""
    client = get_supabase_client()
    query_embedding = get_embeddings(query)[0]

    response = client.rpc(
        "match_rag_documents",
        {
            "query_embedding": query_embedding,
            "match_count": match_count,
            "match_threshold": match_threshold,
        },
    ).execute()

    results = [_normalize_doc(item) for item in (response.data or [])]
    for item in results:
        item["retrieval_source"] = "vector"
    return results


def bm25_search(query: str, documents: list[dict], top_k: int = 8) -> list[dict]:
    """Run lexical keyword search using BM25 over stored chunks."""
    if not documents or not query.strip():
        return []

    tokenized_corpus = [doc.get("content", "").lower().split() for doc in documents]
    bm25 = BM25Okapi(tokenized_corpus)
    scores = bm25.get_scores(query.lower().split())

    ranked = sorted(
        zip(documents, scores),
        key=lambda pair: pair[1],
        reverse=True,
    )[:top_k]

    results: list[dict] = []
    for doc, score in ranked:
        if score > 0:
            item = _normalize_doc(doc)
            item["bm25_score"] = float(score)
            item["retrieval_source"] = "bm25"
            results.append(item)
    return results


def _chunk_key(doc: dict) -> str:
    if doc.get("id") is not None:
        return str(doc["id"])
    return f"{doc.get('file_name', '')}:{doc.get('page_number', '')}:{doc.get('chunk_index', '')}:{doc.get('content', '')[:40]}"


def hybrid_retrieve(query: str, top_k: int = 6, rrf_k: int = 60) -> list[dict]:
    """Combine pgvector and BM25 rankings using Reciprocal Rank Fusion (RRF)."""
    vec_docs = vector_search(query=query, match_count=max(top_k + 2, 8))
    all_docs = fetch_all_documents(force_refresh=True)
    kw_docs = bm25_search(query=query, documents=all_docs, top_k=max(top_k + 2, 8))

    fused_scores: dict[str, float] = {}
    doc_map: dict[str, dict] = {}
    sources_map: dict[str, set[str]] = {}

    for rank, doc in enumerate(vec_docs, start=1):
        key = _chunk_key(doc)
        doc_map[key] = doc
        fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
        sources_map.setdefault(key, set()).add("vector")

    for rank, doc in enumerate(kw_docs, start=1):
        key = _chunk_key(doc)
        if key not in doc_map:
            doc_map[key] = doc
        fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
        sources_map.setdefault(key, set()).add("bm25")

    ranked_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)[:top_k]

    merged_results: list[dict] = []
    for key in ranked_keys:
        item = _normalize_doc(doc_map[key])
        item["rrf_score"] = round(fused_scores[key], 6)
        item["matched_by"] = sorted(sources_map[key])
        merged_results.append(item)

    return merged_results






