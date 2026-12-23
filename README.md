# AegisAI — Agentic Hybrid RAG Console

**An enterprise-oriented Retrieval-Augmented Generation (RAG) system featuring Hybrid Search, Evidence Grading, Conflict Detection, Grounding Verification, and Audit Telemetry.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-pgvector-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-LLM_Inference-F55036?style=for-the-badge&logo=groq&logoColor=white)

**Live Demo:** [https://aegisai-hybrid-rag.onrender.com](https://aegisai-hybrid-rag.onrender.com)  
**Interactive API Docs (Swagger UI):** [https://aegisai-hybrid-rag.onrender.com/docs](https://aegisai-hybrid-rag.onrender.com/docs)

> **Note:** Hosted on Render's free tier. After periods of inactivity, the initial request may take ~50–60 seconds to wake up due to cold start.

---

## Overview

AegisAI is an intelligent document question-answering system designed to improve the reliability and transparency of traditional RAG applications.

It combines semantic vector search and lexical BM25 retrieval using Reciprocal Rank Fusion (RRF), followed by evidence grading, conflict detection, and deterministic claim-level grounding verification.

Built with **FastAPI, Supabase (PostgreSQL + pgvector), and Groq LLMs**, AegisAI provides a dark-mode web console where users can upload documents, ask contextual questions, inspect source citations, and monitor retrieval and generation performance.

## Key Features

- **Hybrid Search:** Combines semantic vector retrieval (pgvector) and lexical keyword retrieval (BM25).
- **Reciprocal Rank Fusion (RRF):** Merges and reranks results from multiple retrieval strategies.
- **Evidence Grading:** Evaluates retrieved evidence as high, medium, or low.
- **Conflict Detection:** Identifies potentially contradictory information across retrieved chunks.
- **Grounding Verification:** Checks generated claims against retrieved source content and calculates a grounding score.
- **Source Citations:** Provides clickable document and page references.
- **Source Inspector:** Displays source chunks, retrieval scores, grounding details, and execution timings.
- **Session Memory:** Maintains conversational context using sliding-window chat history.
- **Audit Logging:** Stores query history, answers, evidence grades, conflicts, and performance metrics.
- **Latency Monitoring:** Tracks embedding, retrieval, LLM generation, and total execution time.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript |
| Database | Supabase PostgreSQL |
| Vector Search | pgvector |
| Keyword Search | BM25Okapi |
| Ranking | Reciprocal Rank Fusion (RRF) |
| LLM Inference | Groq API |
| Document Processing | PyMuPDF |
| Embeddings | Sentence Transformers / configured embedding provider |

## System Architecture

```text
                AegisAI Web Console
                         |
                         v
                   FastAPI Backend
                         |
            +------------+------------+
            |                         |
       Document Ingestion        Chat Pipeline
            |                         |
       Text Extraction          Session Memory
            |                         |
       Text Chunking             Hybrid Search
            |                    /          \
       Embeddings             Vector        BM25
            |                 Search       Search
            |                    \          /
            |                     RRF
            |                      |
            |                Evidence Grading
            |                      |
            |                Conflict Detection
            |                      |
            |                 Groq LLM
            |                      |
            |              Grounding Verification
            |                      |
            +----------> Audit & History
                                   |
                                   v
                         Response + Citations
```

### Hybrid Retrieval with RRF

AegisAI combines the ranked results of vector search and BM25 using Reciprocal Rank Fusion.

The fusion score is calculated as:

$$RRF(d)=\sum_{r \in R}\frac{1}{k+rank_r(d)}$$

Where:

- $d$ represents a retrieved document chunk.
- $R$ represents the retrieval methods.
- $rank_r(d)$ represents the chunk's rank in a retrieval method.
- $k=60$ is the ranking constant.

This approach combines semantic relevance with exact keyword matching.

## Project Structure

```text
aegisai/
│
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
│
├── src/
│   ├── agent.py
│   ├── config.py
│   ├── embeddings.py
│   ├── grounding.py
│   ├── ingestion.py
│   ├── memory.py
│   ├── retriever.py
│   └── telemetry.py
│
└── static/
    └── index.html
```

## Installation & Setup

### Prerequisites

- Python 3.11+
- Supabase project with pgvector enabled
- Groq API key

### 1. Clone the Repository

```bash
git clone https://github.com/prashantpatil1605/aegisai-hybrid-rag.git

cd aegisai-hybrid-rag
```

### 2. Create a Virtual Environment

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file using `.env.example` as a template.

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=qwen/qwen3.8-27b

SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your_supabase_key

MAX_CHAT_HISTORY=10
```

Keep your API keys private. Never commit your `.env` file to GitHub.

### 5. Configure Supabase

Open the Supabase SQL Editor and execute the database initialization SQL provided below.

```sql
create extension if not exists vector;

create table if not exists rag_documents (
    id bigserial primary key,
    source_file text not null,
    page_number int default 1,
    chunk_index int default 0,
    content text not null,
    embedding vector(384),
    metadata jsonb default '{}'::jsonb,
    created_at timestamptz default now()
);

create table if not exists rag_chat_history (
    id bigserial primary key,
    session_id text not null,
    role text not null,
    message text not null,
    citations jsonb default '[]'::jsonb,
    created_at timestamptz default now()
);

create table if not exists rag_audit_logs (
    id bigserial primary key,
    session_id text,
    question text not null,
    answer text,
    route_used text,
    source_used text,
    latency_ms int,
    chunks_retrieved int,
    has_conflict boolean default false,
    evidence_grade text,
    trace jsonb default '{}'::jsonb,
    created_at timestamptz default now()
);

create or replace function match_rag_documents (
    query_embedding vector(384),
    match_count int default 8,
    match_threshold float default 0.25
)
returns table (
    id bigint,
    source_file text,
    page_number int,
    chunk_index int,
    content text,
    metadata jsonb,
    similarity float
)
language sql stable
as $$
    select
        id,
        source_file,
        page_number,
        chunk_index,
        content,
        metadata,
        1 - (rag_documents.embedding <=> query_embedding) as similarity
    from rag_documents
    where 1 - (rag_documents.embedding <=> query_embedding) > match_threshold
    order by rag_documents.embedding <=> query_embedding
    limit match_count;
$$;
```

**Important:** The vector dimension (`384`) must match the embedding model configured in `src/embeddings.py`.

### 6. Run the Application

```bash
uvicorn main:app --reload
```

Open your browser:

http://127.0.0.1:8000

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Opens the AegisAI web console |
| GET | `/health` | Checks application configuration |
| POST | `/ingest` | Uploads and indexes documents |
| POST | `/chat` | Executes the RAG pipeline |
| GET | `/history/{session_id}` | Retrieves conversation history |
| GET | `/logs` | Retrieves audit logs |

### Example Chat Request

```json
{
  "query": "What are the key SLA guarantees and escalation timelines?",
  "session_id": "session_01",
  "top_k": 6
}
```

### Example Response

```json
{
  "answer": "Critical P1 incidents have a 15-minute response SLA [sla_policy.pdf, Page 3].",
  "route": "hybrid_rag",
  "evidence_grade": "high",
  "has_conflict": false,
  "citations": [
    {
      "file_name": "sla_policy.pdf",
      "page_number": 3
    }
  ],
  "grounding": {
    "grounding_score": 1.0,
    "verified_claims": 1,
    "total_claims": 1,
    "flagged_claims": []
  },
  "timings_ms": {
    "embed_ms": 42,
    "retrieval_ms": 118,
    "llm_ms": 490,
    "latency_ms": 655
  }
}
```

## Engineering Highlights

- **Hybrid Retrieval:** Combines dense vector search and BM25 to improve retrieval coverage.
- **Deterministic Verification:** Uses claim-to-source matching instead of relying exclusively on another LLM evaluation call.
- **Conflict Awareness:** Surfaces contradictory evidence rather than silently selecting one statement.
- **Performance Telemetry:** Measures execution time across individual pipeline stages.
- **Modular Architecture:** Separates ingestion, retrieval, grounding, memory, and telemetry into dedicated modules.
- **Lightweight Frontend:** Uses vanilla HTML, CSS, and JavaScript without requiring a separate frontend build system.

## Future Enhancements

- [ ] Multi-document indexing and document-level filtering.
- [ ] Cross-encoder reranking for improved retrieval precision.
- [ ] Automated evaluation using Recall@K, Citation Precision, and Faithfulness.
- [ ] Streaming responses using Server-Sent Events (SSE).
- [ ] Advanced document-level access controls.

## License

This project is licensed under the [MIT License](LICENSE).