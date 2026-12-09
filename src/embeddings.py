# import requests
# from src.config import EMBED_FUNCTION_URL, SUPABASE_KEY


# def _embed_single(text: str) -> list[float]:
#     headers = {
#         "Authorization": f"Bearer {SUPABASE_KEY}",
#         "apikey": SUPABASE_KEY,
#         "Content-Type": "application/json",
#     }
#     response = requests.post(
#         EMBED_FUNCTION_URL,
#         json={"input": text},
#         headers=headers,
#         timeout=45,
#     )
#     response.raise_for_status()
#     data = response.json()

#     raw_vec = None
#     if isinstance(data, dict):
#         if isinstance(data.get("embedding"), list):
#             raw_vec = data["embedding"]
#         elif isinstance(data.get("embeddings"), list) and data["embeddings"]:
#             first = data["embeddings"][0]
#             if isinstance(first, list):
#                 raw_vec = first
#             elif isinstance(first, (int, float)):
#                 raw_vec = data["embeddings"]
#         elif isinstance(data.get("data"), list) and data["data"]:
#             first_item = data["data"][0]
#             if isinstance(first_item, dict) and isinstance(first_item.get("embedding"), list):
#                 raw_vec = first_item["embedding"]

#     if not isinstance(raw_vec, list) or not raw_vec or not isinstance(raw_vec[0], (int, float)):
#         raise RuntimeError(f"Unexpected embedding format from embed function: {data}")

#     return [float(x) for x in raw_vec]


# def get_embeddings(texts: str | list[str]) -> list[list[float]]:
#     if not EMBED_FUNCTION_URL or not SUPABASE_KEY:
#         raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")

#     items = [texts] if isinstance(texts, str) else [t for t in texts if t and t.strip()]
#     if not items:
#         return []

#     return [_embed_single(item) for item in items]





import time
from typing import Any
import requests

from src.config import EMBED_FUNCTION_URL, SUPABASE_KEY

_SESSION = requests.Session()


def _extract_vector_from_item(item: Any) -> list[float] | None:
    if isinstance(item, list) and item and isinstance(item[0], (int, float)):
        return [float(x) for x in item]
    if isinstance(item, dict) and isinstance(item.get("embedding"), list):
        vec = item["embedding"]
        if vec and isinstance(vec[0], (int, float)):
            return [float(x) for x in vec]
    return None


def _post_with_retry(payload: dict[str, Any], max_retries: int = 2) -> Any:
    headers = {
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
    }
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            response = _SESSION.post(
                EMBED_FUNCTION_URL,
                json=payload,
                headers=headers,
                timeout=45,
            )
            if response.status_code >= 500 and attempt < max_retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            raise
    if last_exc:
        raise last_exc
    return None


def _parse_single_embedding(data: Any) -> list[float]:
    raw_vec: list[float] | None = None
    if isinstance(data, dict):
        raw_vec = _extract_vector_from_item(data.get("embedding"))
        if raw_vec is None and isinstance(data.get("embeddings"), list) and data["embeddings"]:
            first = data["embeddings"][0]
            if isinstance(first, (int, float)):
                raw_vec = [float(x) for x in data["embeddings"]]
            else:
                raw_vec = _extract_vector_from_item(first)
        if raw_vec is None and isinstance(data.get("data"), list) and data["data"]:
            raw_vec = _extract_vector_from_item(data["data"][0])

    if not raw_vec:
        raise RuntimeError(f"Unexpected embedding format from embed function: {data}")
    return raw_vec


def _parse_batch_embeddings(data: Any, expected_count: int) -> list[list[float]] | None:
    if not isinstance(data, dict):
        return None

    candidates = None
    if isinstance(data.get("embeddings"), list):
        candidates = data["embeddings"]
    elif isinstance(data.get("data"), list):
        candidates = data["data"]

    if not isinstance(candidates, list) or len(candidates) != expected_count:
        return None

    parsed: list[list[float]] = []
    for item in candidates:
        vec = _extract_vector_from_item(item)
        if vec is None:
            return None
        parsed.append(vec)
    return parsed


def _embed_single(text: str) -> list[float]:
    data = _post_with_retry({"input": text})
    return _parse_single_embedding(data)


def get_embeddings(texts: str | list[str]) -> list[list[float]]:
    if not EMBED_FUNCTION_URL or not SUPABASE_KEY:
        raise ValueError("SUPABASE_URL or SUPABASE_KEY is missing in .env")

    if isinstance(texts, str):
        return [_embed_single(texts)] if texts.strip() else []

    items = [t for t in texts if t and t.strip()]
    if not items:
        return []

    if len(items) > 1:
        try:
            batch_data = _post_with_retry({"input": items})
            batch_vecs = _parse_batch_embeddings(batch_data, len(items))
            if batch_vecs is not None:
                return batch_vecs
        except Exception:
            pass

    return [_embed_single(item) for item in items]



