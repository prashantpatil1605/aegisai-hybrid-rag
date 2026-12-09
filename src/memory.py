

# from datetime import datetime, timezone

# from src.config import MAX_CHAT_HISTORY
# from src.retriever import get_supabase_client


# def get_chat_history(session_id: str, limit: int = MAX_CHAT_HISTORY) -> list[dict]:
#     """Fetch recent messages for a session in chronological order."""
#     client = get_supabase_client()
#     response = (
#         client.table("rag_chat_history")
#         .select("id, session_id, role, message, citations, created_at")
#         .eq("session_id", session_id)
#         .order("id", desc=True)
#         .limit(limit)
#         .execute()
#     )
#     rows = response.data or []
#     rows.reverse()

#     normalized: list[dict] = []
#     for row in rows:
#         item = dict(row)
#         item["content"] = item.get("message", "")
#         normalized.append(item)
#     return normalized


# def trim_chat_history(session_id: str, max_entries: int = MAX_CHAT_HISTORY) -> None:
#     """Keep only the newest `max_entries` messages for a session and prune older ones."""
#     client = get_supabase_client()
#     response = (
#         client.table("rag_chat_history")
#         .select("id")
#         .eq("session_id", session_id)
#         .order("id", desc=True)
#         .execute()
#     )
#     rows = response.data or []
#     if len(rows) <= max_entries:
#         return

#     stale_ids = [row["id"] for row in rows[max_entries:] if row.get("id") is not None]
#     if stale_ids:
#         client.table("rag_chat_history").delete().in_("id", stale_ids).execute()


# def save_chat_message(
#     session_id: str,
#     role: str,
#     content: str,
#     citations: list[dict] | None = None,
#     max_entries: int = MAX_CHAT_HISTORY,
# ) -> dict:
#     """Save a chat turn and enforce the sliding window limit."""
#     client = get_supabase_client()
#     payload = {
#         "session_id": session_id,
#         "role": role,
#         "message": content,
#         "citations": citations or [],
#         "created_at": datetime.now(timezone.utc).isoformat(),
#     }
#     response = client.table("rag_chat_history").insert(payload).execute()
#     trim_chat_history(session_id=session_id, max_entries=max_entries)
#     saved = dict((response.data or [payload])[0])
#     saved["content"] = saved.get("message", content)
#     return saved


# def log_audit_event(
#     session_id: str,
#     query: str,
#     route: str,
#     latency_ms: int,
#     chunks_retrieved: int = 0,
#     has_conflict: bool = False,
#     evidence_grade: str = "N/A",
#     source_used: str = "",
#     trace: dict | None = None,
#     answer: str = "",
# ) -> None:
#     """Record execution telemetry, answer, and verification outcome in rag_audit_logs."""
#     client = get_supabase_client()
#     trimmed_answer = (answer or "")[:3500]
#     merged_trace = dict(trace or {})
#     if trimmed_answer and "answer" not in merged_trace:
#         merged_trace["answer"] = trimmed_answer

#     payload = {
#         "session_id": session_id,
#         "question": query,
#         "answer": trimmed_answer or None,
#         "route_used": route,
#         "source_used": source_used,
#         "latency_ms": float(latency_ms),
#         "trace": merged_trace,
#         "chunks_retrieved": chunks_retrieved,
#         "has_conflict": has_conflict,
#         "evidence_grade": evidence_grade,
#         "created_at": datetime.now(timezone.utc).isoformat(),
#     }
#     client.table("rag_audit_logs").insert(payload).execute()


# def get_audit_logs(limit: int = 30) -> list[dict]:
#     """Fetch latest audit log entries normalized for UI and API consumers."""
#     client = get_supabase_client()
#     response = (
#         client.table("rag_audit_logs")
#         .select(
#             "id, session_id, question, answer, route_used, source_used, latency_ms, "
#             "chunks_retrieved, has_conflict, evidence_grade, trace, created_at"
#         )
#         .order("id", desc=True)
#         .limit(limit)
#         .execute()
#     )
#     rows = response.data or []
#     normalized: list[dict] = []
#     for row in rows:
#         item = dict(row)
#         trace_obj = item.get("trace") if isinstance(item.get("trace"), dict) else {}
#         item["query"] = item.get("question", "")
#         item["route"] = item.get("route_used", "unknown")
#         item["answer"] = item.get("answer") or trace_obj.get("answer") or ""
#         normalized.append(item)
#     return normalized









from datetime import datetime, timezone
from typing import Any

from src.config import MAX_CHAT_HISTORY
from src.retriever import get_supabase_client


def get_chat_history(session_id: str, limit: int = MAX_CHAT_HISTORY) -> list[dict]:
    """Fetch recent messages for a session in chronological order."""
    client = get_supabase_client()
    response = (
        client.table("rag_chat_history")
        .select("id, session_id, role, message, citations, created_at")
        .eq("session_id", session_id)
        .order("id", desc=True)
        .limit(limit)
        .execute()
    )
    rows = response.data or []
    rows.reverse()

    normalized: list[dict] = []
    for row in rows:
        item = dict(row)
        item["content"] = item.get("message", "")
        normalized.append(item)
    return normalized


def trim_chat_history(session_id: str, max_entries: int = MAX_CHAT_HISTORY) -> None:
    """Keep only the newest `max_entries` messages for a session and prune older ones."""
    if max_entries <= 0:
        return
    client = get_supabase_client()
    response = (
        client.table("rag_chat_history")
        .select("id")
        .eq("session_id", session_id)
        .order("id", desc=True)
        .limit(max_entries + 25)
        .execute()
    )
    rows = response.data or []
    if len(rows) <= max_entries:
        return

    stale_ids = [row["id"] for row in rows[max_entries:] if row.get("id") is not None]
    if stale_ids:
        client.table("rag_chat_history").delete().in_("id", stale_ids).execute()


def save_chat_message(
    session_id: str,
    role: str,
    content: str,
    citations: list[dict] | None = None,
    max_entries: int = MAX_CHAT_HISTORY,
) -> dict:
    """Save a chat turn and enforce the sliding window limit."""
    client = get_supabase_client()
    payload: dict[str, Any] = {
        "session_id": session_id,
        "role": role,
        "message": content,
        "citations": citations or [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    response = client.table("rag_chat_history").insert(payload).execute()
    try:
        trim_chat_history(session_id=session_id, max_entries=max_entries)
    except Exception:
        pass
    saved = dict((response.data or [payload])[0])
    saved["content"] = saved.get("message", content)
    return saved


def log_audit_event(
    session_id: str,
    query: str,
    route: str,
    latency_ms: int,
    chunks_retrieved: int = 0,
    has_conflict: bool = False,
    evidence_grade: str = "N/A",
    source_used: str = "",
    trace: dict | None = None,
    answer: str = "",
) -> None:
    """Record execution telemetry, answer, and verification outcome in rag_audit_logs."""
    client = get_supabase_client()
    trimmed_answer = (answer or "")[:3500]
    merged_trace = dict(trace or {})
    if trimmed_answer and "answer" not in merged_trace:
        merged_trace["answer"] = trimmed_answer

    payload: dict[str, Any] = {
        "session_id": session_id,
        "question": query,
        "answer": trimmed_answer or None,
        "route_used": route,
        "source_used": source_used,
        "latency_ms": float(latency_ms),
        "trace": merged_trace,
        "chunks_retrieved": chunks_retrieved,
        "has_conflict": has_conflict,
        "evidence_grade": evidence_grade,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        client.table("rag_audit_logs").insert(payload).execute()
    except Exception:
        fallback_payload = dict(payload)
        fallback_payload.pop("answer", None)
        client.table("rag_audit_logs").insert(fallback_payload).execute()


def get_audit_logs(limit: int = 30) -> list[dict]:
    """Fetch latest audit log entries normalized for UI and API consumers."""
    client = get_supabase_client()
    try:
        response = (
            client.table("rag_audit_logs")
            .select(
                "id, session_id, question, answer, route_used, source_used, latency_ms, "
                "chunks_retrieved, has_conflict, evidence_grade, trace, created_at"
            )
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
    except Exception:
        response = (
            client.table("rag_audit_logs")
            .select(
                "id, session_id, question, route_used, source_used, latency_ms, "
                "chunks_retrieved, has_conflict, evidence_grade, trace, created_at"
            )
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )

    rows = response.data or []
    normalized: list[dict] = []
    for row in rows:
        item = dict(row)
        trace_obj = item.get("trace") if isinstance(item.get("trace"), dict) else {}
        item["query"] = item.get("question", "")
        item["route"] = item.get("route_used", "unknown")
        item["answer"] = item.get("answer") or trace_obj.get("answer") or ""
        normalized.append(item)
    return normalized



