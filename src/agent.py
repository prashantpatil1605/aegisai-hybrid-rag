# import json
# import time
# from groq import Groq

# from src.config import GROQ_API_KEY, GROQ_MODEL
# from src.memory import get_chat_history, log_audit_event, save_chat_message
# from src.retriever import hybrid_retrieve


# def get_groq_client() -> Groq:
#     if not GROQ_API_KEY:
#         raise ValueError("GROQ_API_KEY is missing in .env")
#     return Groq(api_key=GROQ_API_KEY)


# def _safe_json_parse(raw_text: str, fallback: dict) -> dict:
#     cleaned = raw_text.strip()
#     if cleaned.startswith("```"):
#         lines = cleaned.splitlines()
#         if lines and lines[0].startswith("```"):
#             lines = lines[1:]
#         if lines and lines[-1].strip() == "```":
#             lines = lines[:-1]
#         cleaned = "\n".join(lines).strip()
#     try:
#         parsed = json.loads(cleaned)
#         return parsed if isinstance(parsed, dict) else fallback
#     except json.JSONDecodeError:
#         return fallback


# def _format_history(history: list[dict]) -> str:
#     if not history:
#         return "No prior conversation history."
#     lines = []
#     for msg in history[-10:]:
#         role = msg.get("role", "user").upper()
#         content = msg.get("content", "")
#         lines.append(f"{role}: {content}")
#     return "\n".join(lines)


# def route_and_rewrite_query(query: str, history: list[dict]) -> dict:
#     """Decide between 'direct_chat' and 'rag', and rewrite follow-ups cleanly."""
#     client = get_groq_client()
#     history_text = _format_history(history)

#     prompt = f"""You are a query router and rewriter for an enterprise document RAG assistant.
# Given recent conversation history and the user's latest message, decide:
# 1. "route": "direct_chat" for greetings, small talk, or general non-document questions; "rag" when the user asks about uploaded documents, policies, facts, figures, clauses, or follow-ups referencing earlier document answers.
# 2. "rewritten_query": A clear, standalone search query preserving key entities and intent.

# Return ONLY valid JSON with keys: "route" and "rewritten_query".

# Conversation History:
# {history_text}

# Latest User Message:
# {query}
# """
#     response = client.chat.completions.create(
#         model=GROQ_MODEL,
#         temperature=0.0,
#         messages=[{"role": "user", "content": prompt}],
#     )
#     content = response.choices[0].message.content or ""
#     parsed = _safe_json_parse(content, {"route": "rag", "rewritten_query": query})
#     route = parsed.get("route", "rag")
#     if route not in {"direct_chat", "rag"}:
#         route = "rag"
#     rewritten = str(parsed.get("rewritten_query") or query).strip()
#     return {"route": route, "rewritten_query": rewritten}


# def grade_and_detect_conflicts(query: str, chunks: list[dict]) -> dict:
#     """Grade whether retrieved chunks answer the query and detect contradictions."""
#     if not chunks:
#         return {
#             "evidence_grade": "NONE",
#             "has_conflict": False,
#             "conflict_summary": "",
#             "reason": "No matching chunks were retrieved from the knowledge base.",
#         }

#     client = get_groq_client()
#     context_blocks = []
#     for idx, ch in enumerate(chunks, start=1):
#         fname = ch.get("file_name", "Unknown")
#         page = ch.get("page_number", "?")
#         text = ch.get("content", "")
#         context_blocks.append(f"[Source {idx} | {fname}, Page {page}]\n{text}")

#     prompt = f"""You are an evidence auditor for a strict citation-backed RAG system.
# Evaluate the retrieved sources for the user's question:
# Question: {query}

# Sources:
# {chr(10).join(context_blocks)}

# Determine:
# 1. "evidence_grade": "HIGH" if sources clearly answer the question, "PARTIAL" if only some aspects are covered, or "LOW" if sources do not meaningfully support an answer.
# 2. "has_conflict": true if two or more sources state conflicting facts, numbers, dates, or rules on the topic; otherwise false.
# 3. "conflict_summary": Brief explanation of any contradiction (empty string if none).
# 4. "reason": Short justification for the grade.

# Return ONLY valid JSON with keys: "evidence_grade", "has_conflict", "conflict_summary", "reason".
# """
#     response = client.chat.completions.create(
#         model=GROQ_MODEL,
#         temperature=0.0,
#         messages=[{"role": "user", "content": prompt}],
#     )
#     content = response.choices[0].message.content or ""
#     parsed = _safe_json_parse(
#         content,
#         {
#             "evidence_grade": "MEDIUM",
#             "has_conflict": False,
#             "conflict_summary": "",
#             "reason": "Default grading applied.",
#         },
#     )
#     grade = str(parsed.get("evidence_grade", "MEDIUM")).upper()
#     if grade not in {"HIGH", "PARTIAL", "LOW", "NONE"}:
#         grade = "MEDIUM"

#     return {
#         "evidence_grade": grade,
#         "has_conflict": bool(parsed.get("has_conflict", False)),
#         "conflict_summary": str(parsed.get("conflict_summary", "")).strip(),
#         "reason": str(parsed.get("reason", "")).strip(),
#     }


# def generate_grounded_answer(
#     query: str,
#     chunks: list[dict],
#     grading: dict,
#     history: list[dict],
# ) -> tuple[str, list[dict]]:
#     """Generate a citation-backed answer strictly from retrieved chunks."""
#     citations = [
#         {
#             "file_name": ch.get("file_name", "Unknown"),
#             "page_number": ch.get("page_number", "?"),
#             "chunk_index": ch.get("chunk_index", 0),
#             "rrf_score": ch.get("rrf_score", 0.0),
#             "matched_by": ch.get("matched_by", []),
#         }
#         for ch in chunks
#     ]

#     if grading.get("evidence_grade") in {"LOW", "NONE"} or not chunks:
#         msg = (
#             "I could not find enough verified evidence in the uploaded documents to answer this reliably. "
#             "Please upload relevant source documents or clarify your question."
#         )
#         return msg, citations

#     client = get_groq_client()
#     history_text = _format_history(history)
#     source_texts = []
#     for ch in chunks:
#         fname = ch.get("file_name", "Unknown")
#         page = ch.get("page_number", "?")
#         source_texts.append(f"[{fname}, Page {page}]\n{ch.get('content', '')}")

#     conflict_instruction = ""
#     if grading.get("has_conflict"):
#         conflict_instruction = (
#             f"\nIMPORTANT CONFLICT DETECTED: {grading.get('conflict_summary', '')}\n"
#             "Explicitly highlight both conflicting statements with their respective [File, Page X] citations "
#             "instead of picking one silently."
#         )

#     system_prompt = f"""You are AegisAI, a precise enterprise RAG assistant.
# Rules:
# 1. Answer ONLY using facts present in the provided sources. Do not guess or invent facts.
# 2. Cite sources inline as [FileName, Page X] for every claim.
# 3. If sources conflict, surface the discrepancy clearly.{conflict_instruction}
# """
#     user_prompt = f"""Recent History:
# {history_text}

# Sources:
# {chr(10).join(source_texts)}

# User Question:
# {query}
# """
#     response = client.chat.completions.create(
#         model=GROQ_MODEL,
#         temperature=0.1,
#         messages=[
#             {"role": "system", "content": system_prompt},
#             {"role": "user", "content": user_prompt},
#         ],
#     )
#     answer = (response.choices[0].message.content or "").strip()
#     return answer, citations


# def run_agent(query: str, session_id: str = "default_session", top_k: int = 6) -> dict:
#     """Full end-to-end AegisAI pipeline with memory, routing, hybrid RAG, auditing, and logging."""
#     start_time = time.perf_counter()
#     clean_query = query.strip()
#     if not clean_query:
#         raise ValueError("Query cannot be empty.")

#     history = get_chat_history(session_id=session_id)
#     save_chat_message(session_id=session_id, role="user", content=clean_query)

#     routing = route_and_rewrite_query(query=clean_query, history=history)
#     route = routing["route"]
#     search_query = routing["rewritten_query"]

#     if route == "direct_chat":
#         client = get_groq_client()
#         history_text = _format_history(history)
#         resp = client.chat.completions.create(
#             model=GROQ_MODEL,
#             temperature=0.3,
#             messages=[
#                 {
#                     "role": "system",
#                     "content": "You are AegisAI, a helpful and concise assistant.",
#                 },
#                 {
#                     "role": "user",
#                     "content": f"History:\n{history_text}\n\nUser: {clean_query}",
#                 },
#             ],
#         )
#         answer = (resp.choices[0].message.content or "").strip()
#         latency_ms = int((time.perf_counter() - start_time) * 1000)
#         save_chat_message(session_id=session_id, role="assistant", content=answer, citations=[])
#         log_audit_event(
#             session_id=session_id,
#             query=clean_query,
#             route="direct_chat",
#             latency_ms=latency_ms,
#             chunks_retrieved=0,
#             has_conflict=False,
#             evidence_grade="N/A",
#         )
#         return {
#             "session_id": session_id,
#             "route": "direct_chat",
#             "rewritten_query": search_query,
#             "answer": answer,
#             "citations": [],
#             "evidence_grade": "N/A",
#             "has_conflict": False,
#             "conflict_summary": "",
#             "latency_ms": latency_ms,
#         }

#     chunks = hybrid_retrieve(query=search_query, top_k=top_k)
#     grading = grade_and_detect_conflicts(query=search_query, chunks=chunks)
#     answer, citations = generate_grounded_answer(
#         query=search_query,
#         chunks=chunks,
#         grading=grading,
#         history=history,
#     )

#     latency_ms = int((time.perf_counter() - start_time) * 1000)
#     final_route = "rag_conflict" if grading["has_conflict"] else "rag_verified"

#     save_chat_message(
#         session_id=session_id,
#         role="assistant",
#         content=answer,
#         citations=citations,
#     )
#     log_audit_event(
#         session_id=session_id,
#         query=clean_query,
#         route=final_route,
#         latency_ms=latency_ms,
#         chunks_retrieved=len(chunks),
#         has_conflict=grading["has_conflict"],
#         evidence_grade=grading["evidence_grade"],
#     )

#     return {
#         "session_id": session_id,
#         "route": final_route,
#         "rewritten_query": search_query,
#         "answer": answer,
#         "citations": citations,
#         "evidence_grade": grading["evidence_grade"],
#         "has_conflict": grading["has_conflict"],
#         "conflict_summary": grading["conflict_summary"],
#         "latency_ms": latency_ms,
#     }



import json
import re
import time
from groq import Groq

from src.config import GROQ_API_KEY, GROQ_MODEL
from src.memory import get_chat_history, log_audit_event, save_chat_message
from src.retriever import hybrid_retrieve


def get_groq_client() -> Groq:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing in .env")
    return Groq(api_key=GROQ_API_KEY)


def _strip_thinking(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()


def _safe_json_parse(raw_text: str, fallback: dict) -> dict:
    cleaned = _strip_thinking(raw_text)
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else fallback
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else fallback
            except json.JSONDecodeError:
                pass
        return fallback


def _format_history(history: list[dict], max_turns: int = 4, max_chars: int = 300) -> str:
    if not history:
        return "No prior conversation history."
    lines = []
    for msg in history[-max_turns:]:
        role = msg.get("role", "user").upper()
        content = str(msg.get("content", "")).strip()
        if len(content) > max_chars:
            content = content[:max_chars] + "..."
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def route_and_rewrite_query(query: str, history: list[dict]) -> dict:
    """Decide between 'direct_chat' and 'rag', and rewrite follow-ups cleanly."""
    greetings = {"hi", "hello", "hey", "namaste", "hii", "helo", "thanks", "thank you"}
    if query.strip().lower().rstrip("!?.") in greetings:
        return {"route": "direct_chat", "rewritten_query": query}

    # No prior history -> no need to rewrite or spend an extra LLM call
    if not history:
        return {"route": "rag", "rewritten_query": query}

    client = get_groq_client()
    history_text = _format_history(history, max_turns=3, max_chars=220)

    prompt = f"""Classify the latest message and rewrite only if it refers to prior turns.
- "route": "direct_chat" only for greetings/small talk; otherwise "rag".
- "rewritten_query": standalone search query.
Return ONLY valid JSON: {{"route": "rag", "rewritten_query": "..."}}

History:
{history_text}

Latest Message:
{query}"""

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        temperature=0.0,
        max_tokens=150,
        messages=[{"role": "user", "content": prompt}],
    )
    content = _strip_thinking(response.choices[0].message.content or "")
    parsed = _safe_json_parse(content, {"route": "rag", "rewritten_query": query})
    route = parsed.get("route", "rag")
    if route not in {"direct_chat", "rag"}:
        route = "rag"
    rewritten = str(parsed.get("rewritten_query") or query).strip() or query
    return {"route": route, "rewritten_query": rewritten}


def grade_and_generate_answer(
    query: str,
    chunks: list[dict],
    history: list[dict],
) -> tuple[str, list[dict], dict]:
    """Single-pass grounded answer generation + evidence grade + conflict check."""
    citations = [
        {
            "file_name": ch.get("file_name", "Unknown"),
            "page_number": ch.get("page_number", "?"),
            "chunk_index": ch.get("chunk_index", 0),
            "rrf_score": ch.get("rrf_score", 0.0),
            "matched_by": ch.get("matched_by", []),
        }
        for ch in chunks
    ]

    if not chunks:
        msg = (
            "I could not find enough verified evidence in the uploaded documents to answer this reliably. "
            "Please upload a relevant document or clarify your question."
        )
        return (
            msg,
            citations,
            {
                "evidence_grade": "NONE",
                "has_conflict": False,
                "conflict_summary": "",
                "reason": "No matching chunks retrieved.",
            },
        )

    client = get_groq_client()
    history_text = _format_history(history, max_turns=3, max_chars=250)

    source_blocks = []
    for ch in chunks[:5]:
        fname = ch.get("file_name", "Unknown")
        page = ch.get("page_number", "?")
        text = str(ch.get("content", "")).strip()
        if len(text) > 900:
            text = text[:900] + "..."
        source_blocks.append(f"[{fname}, Page {page}]\n{text}")

    system_prompt = """You are AegisAI, a precise enterprise document-grounded assistant.
Answer the user's question using ONLY the provided Sources.
Rules:
1. Ground every factual claim in the provided Sources and cite [FileName, Page X] inline.
2. Do not fabricate facts outside the Sources. If the Sources do not contain the answer, state that clearly.
3. If two Sources contradict each other on facts, numbers, dates, or rules, highlight both with citations and set "has_conflict": true.
4. End your response with ONE final line in this exact format:
META_JSON: {"evidence_grade": "HIGH", "has_conflict": false, "conflict_summary": "", "reason": ""}
Set "evidence_grade" to "HIGH", "PARTIAL", or "LOW"."""

    user_prompt = f"""Recent History:
{history_text}

Sources:
{chr(10).join(source_blocks)}

User Question:
{query}"""

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    raw = _strip_thinking(response.choices[0].message.content or "")

    grade = "HIGH"
    has_conflict = False
    conflict_summary = ""
    reason = ""
    answer = raw

    meta_match = re.search(r"META_JSON:\s*(\{.*?\})\s*$", raw, flags=re.DOTALL)
    if meta_match:
        answer = raw[: meta_match.start()].strip()
        meta_parsed = _safe_json_parse(meta_match.group(1), {})
        g = str(meta_parsed.get("evidence_grade", "HIGH")).upper()
        if g in {"HIGH", "PARTIAL", "LOW", "NONE"}:
            grade = g
        has_conflict = bool(meta_parsed.get("has_conflict", False))
        conflict_summary = str(meta_parsed.get("conflict_summary", "")).strip()
        reason = str(meta_parsed.get("reason", "")).strip()

    if not answer:
        answer = (
            "I could not find enough verified evidence in the uploaded documents to answer this reliably. "
            "Please upload a relevant document or clarify your question."
        )
        grade = "LOW"

    grading = {
        "evidence_grade": grade,
        "has_conflict": has_conflict,
        "conflict_summary": conflict_summary,
        "reason": reason,
    }
    return answer, citations, grading


def run_agent(query: str, session_id: str = "default_session", top_k: int = 6) -> dict:
    """Full end-to-end AegisAI pipeline with memory, routing, hybrid RAG, auditing, and logging."""
    start_time = time.perf_counter()
    clean_query = query.strip()
    if not clean_query:
        raise ValueError("Query cannot be empty.")

    effective_top_k = min(max(int(top_k or 6), 1), 6)
    history = get_chat_history(session_id=session_id)
    save_chat_message(session_id=session_id, role="user", content=clean_query)

    routing = route_and_rewrite_query(query=clean_query, history=history)
    route = routing["route"]
    search_query = routing["rewritten_query"]

    if route == "direct_chat":
        client = get_groq_client()
        history_text = _format_history(history, max_turns=3, max_chars=200)
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=0.3,
            messages=[
                {
                    "role": "system",
                    "content": "You are AegisAI, a helpful and concise assistant.",
                },
                {
                    "role": "user",
                    "content": f"History:\n{history_text}\n\nUser: {clean_query}",
                },
            ],
        )
        answer = _strip_thinking(resp.choices[0].message.content or "")
        latency_ms = int((time.perf_counter() - start_time) * 1000)
        save_chat_message(session_id=session_id, role="assistant", content=answer, citations=[])
        try:
            log_audit_event(
                session_id=session_id,
                query=clean_query,
                route="direct_chat",
                latency_ms=latency_ms,
                chunks_retrieved=0,
                has_conflict=False,
                evidence_grade="N/A",
                answer=answer,
            )
        except TypeError:
            log_audit_event(
                session_id=session_id,
                query=clean_query,
                route="direct_chat",
                latency_ms=latency_ms,
                chunks_retrieved=0,
                has_conflict=False,
                evidence_grade="N/A",
            )
        return {
            "session_id": session_id,
            "route": "direct_chat",
            "rewritten_query": search_query,
            "answer": answer,
            "citations": [],
            "evidence_grade": "N/A",
            "has_conflict": False,
            "conflict_summary": "",
            "latency_ms": latency_ms,
        }

    chunks = hybrid_retrieve(query=search_query, top_k=effective_top_k)
    answer, citations, grading = grade_and_generate_answer(
        query=search_query,
        chunks=chunks,
        history=history,
    )

    latency_ms = int((time.perf_counter() - start_time) * 1000)
    final_route = "rag_conflict" if grading["has_conflict"] else "rag_verified"

    save_chat_message(
        session_id=session_id,
        role="assistant",
        content=answer,
        citations=citations,
    )
    try:
        log_audit_event(
            session_id=session_id,
            query=clean_query,
            route=final_route,
            latency_ms=latency_ms,
            chunks_retrieved=len(chunks),
            has_conflict=grading["has_conflict"],
            evidence_grade=grading["evidence_grade"],
            answer=answer,
        )
    except TypeError:
        log_audit_event(
            session_id=session_id,
            query=clean_query,
            route=final_route,
            latency_ms=latency_ms,
            chunks_retrieved=len(chunks),
            has_conflict=grading["has_conflict"],
            evidence_grade=grading["evidence_grade"],
        )

    return {
        "session_id": session_id,
        "route": final_route,
        "rewritten_query": search_query,
        "answer": answer,
        "citations": citations,
        "evidence_grade": grading["evidence_grade"],
        "has_conflict": grading["has_conflict"],
        "conflict_summary": grading["conflict_summary"],
        "latency_ms": latency_ms,
    }







