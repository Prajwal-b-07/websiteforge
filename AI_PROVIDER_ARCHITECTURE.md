# WebsiteForge Multi-Provider AI Architecture

## Overview

WebsiteForge uses a centralized, provider-agnostic AI gateway (`app/services/ai_service.py`) so that none of the five LangGraph agents depend directly on Ollama or Gemini SDK details.

```text
Browser (Public Users)
   │  HTTPS (REST / JSON)
   ▼
WebsiteForge Backend (FastAPI + LangGraph Orchestrator)
   │  Concurrency Semaphore + Job Queue (Redis / JobStore)
   ▼
Centralized AIService (Task Router + Fallback + Telemetry)
   ├──► OllamaProvider (backend/app/services/ollama_provider.py) ──► Local / Remote Ollama (/api/chat)
   └──► GeminiProvider (google-genai) ──────────────────────────────► Gemini API (Optional)
```

---

## Provider Abstraction

- `BaseAIProvider` (`app/services/ai_service.py`): Abstract base class defining `generate_content(...)`.
- `OllamaProvider` (`app/services/ollama_provider.py`): Async `httpx` client communicating with `OLLAMA_BASE_URL/api/chat` and `/api/tags`, supporting JSON mode, streaming (`stream_content`), optional Bearer authentication (`OLLAMA_API_KEY`), prompt/output size caps, and structured error categorization (`connection_error`, `timeout`, `model_not_found`, `malformed_response`, `resource_exhausted`).
- `GeminiProvider` (`app/services/ai_service.py`): Optional Google GenAI SDK client with daily-quota detection (`GeminiQuotaExhaustedError`) and bounded exponential backoff for transient 429/503 responses.

---

## Five-Agent Integration

| Agent | Module | Default Task Route | Fallback |
|---|---|---|---|
| 1. Planning Agent | `app/agents/planning_agent.py` | `complex_planning` → Gemini | Ollama → Deterministic category/design planner |
| 2. Website Builder Agent | `app/agents/builder_agent.py` | `html_css_generation` / `bug_fixing` → Ollama | Gemini → Deterministic HTML5/CSS3 templates |
| 3. Natural Language Editing Agent | `app/agents/editing_agent.py` | `code_editing` → Ollama | Gemini → Deterministic targeted HTML/CSS patcher |
| 4. SEO & GEO Optimization Agent | `app/agents/seo_geo_agent.py` | `seo_content` → Ollama | Gemini → Deterministic 8-SEO / 6-GEO summary |
| 5. Quality Testing Agent | `app/agents/testing_agent.py` | `quality_analysis` → Ollama (Playwright QA is always deterministic) | Deterministic Playwright report |

Every AI call logs `provider`, `model`, `operation`, `status`, `response_time_ms`, `prompt_tokens`, `completion_tokens`, and `error_category` to PostgreSQL (`api_telemetry_logs`), and each LangGraph step records `provider` and `model` in `agent_execution_steps.logs`.
