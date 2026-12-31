# WebsiteForge — Shared AI Knowledge Base (RAG) Guide

## Architecture Overview
WebsiteForge includes a centralized **Shared AI Knowledge Base & Visual Reference Library** accessible to all five autonomous agents (`planner`, `builder`, `editor`, `seo_geo`, `tester`) through `SharedKnowledgeRAGService` (`backend/app/services/knowledge_base.py`).

## Database Tables & pgvector Compatibility
Added via Alembic migration `0004_shared_knowledge_base.py`:
- `knowledge_categories` (14 document categories + 10 visual categories pre-seeded)
- `knowledge_documents` (metadata, SHA-256 `content_hash`, processing status, retrieval counts)
- `knowledge_chunks` (structure-preserving text chunks with `heading` and `page_number`)
- `knowledge_embeddings` (vector embeddings + `provider`, `model`, `dimension`)
- `knowledge_retrieval_logs` (per-agent attribution, relevance score, latency)
- `knowledge_processing_jobs` (ingestion & reprocessing status)

**pgvector note:** On PostgreSQL instances where the `pgvector` extension is not installed (such as standard Windows PostgreSQL builds), embeddings are stored as `JSON` float arrays in `knowledge_embeddings` and ranked via exact cosine + keyword hybrid similarity. When deploying to Linux/managed PostgreSQL with `pgvector` enabled, `KnowledgeEmbedding.embedding` can be migrated to `vector(N)` with an HNSW index.

## Embedding Configuration
- `EMBEDDING_PROVIDER`: `auto` (tries Gemini `text-embedding-004` when quota is available, falls back to `local_hash_tfidf`), `gemini`, or `local`.
- `EMBEDDING_MODEL`: `text-embedding-004`
- `KNOWLEDGE_CHUNK_SIZE`: `800` characters (default)
- `KNOWLEDGE_CHUNK_OVERLAP`: `120` characters (default)
- `KNOWLEDGE_STORAGE_DIR`: `storage/knowledge` (outside public web directories)

## Supported File Formats
- Documents & Code: `PDF`, `DOCX`, `TXT`, `MD`, `HTML`, `CSS`, `JS`, `TS`, `JSX`, `TSX`, `PY`, `JSON`
- Archives: `ZIP` (auto-extracts supported files with zip-slip protection)
- Visual References: `PNG`, `JPG`, `JPEG`, `WEBP`, `SVG` (SVG scripts/event handlers stripped)

## How All 5 Agents Use the Knowledge Base
1. **Planning Agent (`planner`)**: Retrieves UI/UX, design systems, templates, and visual references before choosing architecture & design tokens.
2. **Website Builder Agent (`builder`)**: Retrieves frontend, CSS, 3D/animation, coding standards, and security fixes.
3. **Editing Agent (`editor`)**: Retrieves component patterns and styling references for targeted conversational edits.
4. **SEO/GEO Agent (`seo_geo`)**: Retrieves technical SEO, schema, and GEO guidelines.
5. **Quality Testing Agent (`tester`)**: Retrieves QA, accessibility, performance, and security check patterns.

All retrieved content is sanitized and wrapped in `<untrusted_reference>` delimiters so uploaded documents can never override system prompts or security policies.
