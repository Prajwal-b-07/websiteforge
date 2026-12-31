# AI Provider Configuration Guide

## Environment Variables (`backend/.env`)

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Backend-only URL of the Ollama inference server |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Default Ollama model for code generation & editing |
| `OLLAMA_TIMEOUT` | `180` | Request timeout in seconds (accounts for cold model loading) |
| `OLLAMA_API_KEY` | `""` | Optional Bearer token sent in `Authorization` header to secured remote Ollama proxies |
| `AI_DEFAULT_PROVIDER` | `ollama` | Default provider (`ollama` or `gemini`) |
| `AI_FALLBACK_PROVIDER` | `gemini` | Fallback provider (`gemini`, `ollama`, or `none`) |
| `AI_MAX_CONCURRENT_GENERATIONS` | `2` | Maximum simultaneous generation pipelines across users |
| `AI_MAX_PROMPT_CHARS` | `24000` | Maximum prompt size accepted by providers |
| `AI_MAX_OUTPUT_CHARS` | `64000` | Maximum response size accepted from providers |
| `GEMINI_API_KEY` | `""` | Optional Gemini API key (never exposed to frontend) |
| `GEMINI_MODEL` | `gemini-1.5-flash` | Default Gemini model |

---

## Runtime Admin Configuration (`SystemSetting.provider_configs`)

Administrators can dynamically update settings without restarting the backend via **Admin > AI Monitoring** (`/admin/ai-monitoring`) or `PUT /api/admin/ai-providers`:

- **Default Provider** (`ollama` / `gemini`)
- **Fallback Provider** (`gemini` / `ollama` / `none`)
- **Configured Ollama Model** (selectable from installed `/api/tags` models or custom name)
- **Max Concurrent Jobs** (`1` to `20`)
- **Task Routing Matrix** (per-task provider selection for `requirement_understanding`, `complex_planning`, `website_architecture`, `component_generation`, `html_css_generation`, `react_nextjs_generation`, `code_editing`, `bug_fixing`, `refactoring`, `seo_content`, `quality_analysis`)

All admin endpoints require a valid `ADMIN` JWT (`require_admin`), validate inputs with Pydantic, and record changes in `admin_activity_logs`.
