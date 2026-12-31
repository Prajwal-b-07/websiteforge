# Smart Task-Based AI Provider Routing

## Default Task Assignments

| Task | Default Provider | Rationale |
|---|---|---|
| `requirement_understanding` | Gemini | Complex NLP brief extraction |
| `complex_planning` | Gemini | Architectural & design-token reasoning |
| `website_architecture` | Gemini | Multi-page sitemap planning |
| `component_generation` | Ollama (`qwen2.5-coder:7b`) | Fast local/private code generation |
| `html_css_generation` | Ollama (`qwen2.5-coder:7b`) | Routine HTML5/CSS3 generation |
| `react_nextjs_generation` | Ollama (`qwen2.5-coder:7b`) | Component & page generation |
| `code_editing` | Ollama (`qwen2.5-coder:7b`) | Conversational targeted edits |
| `bug_fixing` | Ollama (`qwen2.5-coder:7b`) | Targeted QA issue repair |
| `refactoring` | Ollama (`qwen2.5-coder:7b`) | Code cleanup |
| `seo_content` | Ollama (`qwen2.5-coder:7b`) | Concise SEO/GEO summaries |
| `quality_analysis` | Ollama (`qwen2.5-coder:7b`) | Optional QA summary (Playwright itself is deterministic) |

Administrators can customize any task route in **Admin → AI Monitoring** (`PUT /admin/ai-providers`).
Deterministic SEO (8 rules), GEO (6 rules), and Playwright QA always run locally with zero LLM tokens.
