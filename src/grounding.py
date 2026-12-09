# import re
# from typing import Any


# def _tokenize_terms(text: str) -> set[str]:
#     stopwords = {
#         "the", "and", "for", "with", "that", "this", "from", "are", "was",
#         "were", "been", "have", "has", "had", "into", "onto", "over", "under",
#         "using", "used", "use", "can", "will", "would", "should", "could",
#         "not", "but", "all", "any", "each", "both", "more", "most", "such",
#         "when", "where", "which", "who", "what", "how", "why", "its", "their",
#         "they", "them", "than", "then", "also", "only", "very", "just", "via",
#     }
#     words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{1,}", text.lower())
#     return {w for w in words if len(w) > 2 and w not in stopwords}


# def _extract_key_tokens(text: str) -> set[str]:
#     """Extracts numbers, percentages, and technical/standard codes."""
#     codes = set(re.findall(r"\b(?:IS|ISO|IEC|ASTM|IEEE|RFC|CVE)[-\s]?\d+(?:[:.-]\d+)?\b", text, re.IGNORECASE))
#     nums = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", text))
#     return {t.lower() for t in (codes | nums)}


# def verify_grounding(answer: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
#     """
#     Deterministically checks how well answer statements are supported by retrieved chunks.
#     Returns grounding_score (0.0 to 1.0), verified_ratio, and flagged_claims.
#     """
#     if not answer.strip() or not chunks:
#         return {
#             "grounding_score": 0.0,
#             "verified_claims": 0,
#             "total_claims": 0,
#             "flagged_claims": [],
#         }

#     corpus_text = "\n".join(str(c.get("content", "")) for c in chunks)
#     corpus_terms = _tokenize_terms(corpus_text)
#     corpus_keys = _extract_key_tokens(corpus_text)

#     # Split answer into non-empty lines/sentences while skipping markdown table dividers
#     raw_lines = [line.strip() for line in answer.splitlines() if line.strip()]
#     claims: list[str] = []
#     for line in raw_lines:
#         cleaned = re.sub(r"^[-*•\d.)]+\s*", "", line).strip()
#         if len(cleaned) < 20:
#             continue
#         if set(cleaned) <= {"|", "-", ":", " "}:
#             continue
#         claims.append(cleaned)

#     if not claims:
#         return {
#             "grounding_score": 1.0,
#             "verified_claims": 0,
#             "total_claims": 0,
#             "flagged_claims": [],
#         }

#     verified_count = 0
#     flagged_claims: list[dict[str, Any]] = []

#     for claim in claims:
#         claim_terms = _tokenize_terms(claim)
#         claim_keys = _extract_key_tokens(claim)

#         if not claim_terms:
#             verified_count += 1
#             continue

#         term_overlap = len(claim_terms & corpus_terms) / len(claim_terms)
#         missing_keys = [k for k in claim_keys if k not in corpus_keys]

#         # Flag if key numeric/code tokens are absent from sources or lexical overlap is very low
#         if missing_keys or term_overlap < 0.25:
#             reason = (
#                 f"Unmatched tokens: {', '.join(missing_keys)}"
#                 if missing_keys
#                 else f"Low source term overlap ({term_overlap:.0%})"
#             )
#             flagged_claims.append({
#                 "claim": claim[:180],
#                 "reason": reason,
#             })
#         else:
#             verified_count += 1

#     total = len(claims)
#     score = round(verified_count / total, 2)

#     return {
#         "grounding_score": score,
#         "verified_claims": verified_count,
#         "total_claims": total,
#         "flagged_claims": flagged_claims[:5],
#     }




import re
from typing import Any


def _strip_citations_and_meta(text: str) -> str:
    """Remove inline [Source, Page X] tags and META_JSON lines before claim analysis."""
    cleaned = re.sub(r"META_JSON:\s*\{.*?\}\s*$", "", text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"\[[^\]]*?\b(?:Page|Pg\.?|Chunk)\s*\d+[^\]]*?\]", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def _tokenize_terms(text: str) -> set[str]:
    stopwords = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was",
        "were", "been", "have", "has", "had", "into", "onto", "over", "under",
        "using", "used", "use", "can", "will", "would", "should", "could",
        "not", "but", "all", "any", "each", "both", "more", "most", "such",
        "when", "where", "which", "who", "what", "how", "why", "its", "their",
        "they", "them", "than", "then", "also", "only", "very", "just", "via",
    }
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{1,}", text.lower())
    return {w for w in words if len(w) > 2 and w not in stopwords}


def _extract_key_tokens(text: str) -> set[str]:
    """Extracts percentages, decimals, and technical/standard codes (skips bare page numbers)."""
    codes = set(
        re.findall(
            r"\b(?:IS|ISO|IEC|ASTM|IEEE|RFC|CVE)[-\s]?\d+(?:[:.-]\d+)?\b",
            text,
            re.IGNORECASE,
        )
    )
    pct_or_dec = set(re.findall(r"\b\d+\.\d+%?\b|\b\d+%\b", text))
    return {t.lower() for t in (codes | pct_or_dec)}


def verify_grounding(answer: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Deterministically checks how well answer statements are supported by retrieved chunks.
    Returns grounding_score (0.0 to 1.0), verified_claims, total_claims, and flagged_claims.
    """
    clean_answer = _strip_citations_and_meta(answer).strip()
    if not clean_answer or not chunks:
        return {
            "grounding_score": 0.0,
            "verified_claims": 0,
            "total_claims": 0,
            "flagged_claims": [],
        }

    corpus_text = "\n".join(str(c.get("content", "")) for c in chunks)
    corpus_terms = _tokenize_terms(corpus_text)
    corpus_keys = _extract_key_tokens(corpus_text)

    raw_lines = [line.strip() for line in clean_answer.splitlines() if line.strip()]
    claims: list[str] = []
    for line in raw_lines:
        cleaned = re.sub(r"^[-*•\d.)]+\s*", "", line).strip()
        if len(cleaned) < 12:
            continue
        if set(cleaned) <= {"|", "-", ":", " "}:
            continue
        claims.append(cleaned)

    if not claims:
        return {
            "grounding_score": 1.0,
            "verified_claims": 0,
            "total_claims": 0,
            "flagged_claims": [],
        }

    verified_count = 0
    flagged_claims: list[dict[str, Any]] = []

    for claim in claims:
        claim_terms = _tokenize_terms(claim)
        claim_keys = _extract_key_tokens(claim)

        if not claim_terms:
            verified_count += 1
            continue

        term_overlap = len(claim_terms & corpus_terms) / len(claim_terms)
        missing_keys = [k for k in claim_keys if k not in corpus_keys]

        if missing_keys or term_overlap < 0.18:
            reason = (
                f"Unmatched tokens: {', '.join(missing_keys)}"
                if missing_keys
                else f"Low source term overlap ({term_overlap:.0%})"
            )
            flagged_claims.append({
                "claim": claim[:180],
                "reason": reason,
            })
        else:
            verified_count += 1

    total = len(claims)
    score = round(verified_count / total, 2)

    return {
        "grounding_score": score,
        "verified_claims": verified_count,
        "total_claims": total,
        "flagged_claims": flagged_claims[:5],
    }




