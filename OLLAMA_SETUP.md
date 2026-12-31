# Ollama Setup Guide for WebsiteForge (Local Development)

This guide explains how to install Ollama, pull the recommended coding model, and connect WebsiteForge to your local Ollama instance.

> **Important:** Public users visiting WebsiteForge in their browsers do **not** install Ollama or download any models. Only the machine hosting the WebsiteForge backend (or a dedicated GPU inference server) runs Ollama.

---

## 1. Install Ollama

- **Windows / macOS:** Download and install from https://ollama.com/download
- **Linux:**
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ```

Verify installation:
```bash
ollama --version
```

---

## 2. Start Ollama & Download the Model

Start the Ollama service (on Windows/macOS it runs in the tray automatically; on Linux run `ollama serve`), then pull the configured coding model:

```bash
ollama pull qwen2.5-coder:7b
```

Verify the model is installed:
```bash
ollama list
```

Verify the local API responds:
```bash
curl http://localhost:11434/api/tags
```

---

## 3. Configure WebsiteForge Backend Environment

In `backend/.env`:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_TIMEOUT=180
OLLAMA_API_KEY=

AI_DEFAULT_PROVIDER=ollama
AI_FALLBACK_PROVIDER=gemini
AI_MAX_CONCURRENT_GENERATIONS=2
```

- `GEMINI_API_KEY` is **optional**. When configured, Gemini handles complex planning/reasoning tasks and falls back to Ollama when unavailable or quota-exhausted.
- Never expose port `11434` directly to the public internet.

---

## 4. Verify in Admin Panel

1. Start the backend (`uvicorn app.main:app --reload --port 8000`) and frontend (`npm run start`).
2. Sign in as an administrator at `/admin/login`.
3. Open **AI Monitoring** (`/admin/ai-monitoring`) and check the **AI Provider & Model Management** panel.
4. Click **Test Connection** to verify `Ollama Inference: Connected` and `qwen2.5-coder:7b (Installed)`.
