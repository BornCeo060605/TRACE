# DECISIONS.md

## Architectural Decisions Log

1. **Direct HTTPX OpenAI-Compatible Client for Groq/OpenAI Tool Calling**
   - **Decision:** Implement a lightweight OpenAI-compatible client using `httpx` (already installed) supporting Groq (`https://api.groq.com/openai/v1`, e.g. `openai/gpt-oss-20b`) and OpenAI (`https://api.openai.com/v1`), rather than requiring heavy provider-specific SDK dependencies.
   - **Rationale:** Zero dependency bloat, fast startup, identical interface for Groq and OpenAI, and full native `tools` / `tool_calls` JSON support.

2. **LangGraph Security `StateGraph` Wrapping Deterministic Engines**
   - **Decision:** Orchestrate `ControlledExecutionGateway` verification steps via a typed LangGraph `StateGraph` (`packages/trace-core/trace/graph.py`) with conditional edges for `ALLOW`, `BLOCK`, and `HUMAN_APPROVAL`, backed by durable database/in-memory `ApprovalManager` records.
   - **Rationale:** Aligns directly with LangGraph orchestration requirements while preserving deterministic policy/capability guarantees and avoiding brittle serialized graph checkpointing across HTTP approval delays.

3. **Explicit TF-IDF / BM25 Retrieval Alongside Optional Sentence Transformers**
   - **Decision:** Provide an offline deterministic TF-IDF/BM25 cosine retriever in the Insurance RAG integration and automatically label the active retrieval method (`sentence-transformers` vs `bm25_tfidf`) in RAG metadata.
   - **Rationale:** Avoids blocking local demo startup on multi-hundred-MB model downloads while maintaining real document chunking, metadata lineage, and similarity retrieval.

4. **Real On-Demand Agent Connection (No Pre-Seeded Connected Agents)**
   - **Decision:** Keep database startup clean of pre-connected agents; agents register/onboard via `/api/v1/onboarding/*` or `/api/v1/agents` + `trace-sdk` remote mode (or explicit live session runner) and receive hashed one-time credentials (`trace_sk_...`).
   - **Rationale:** Demonstrates genuine product onboarding and enforcement rather than pre-wired static demo fixtures.
