# Troubleshooting Ollama in WebsiteForge

## 1. "Cannot connect to Ollama at http://localhost:11434"
- **Cause:** Ollama service is not running, or `OLLAMA_BASE_URL` points to the wrong host/port.
- **Fix:**
  - Start Ollama (`ollama serve` on Linux, or launch the Ollama app on Windows/macOS).
  - Verify with `curl http://localhost:11434/api/tags`.
  - In **Admin > AI Monitoring**, click **Test Connection**.

## 2. "Configured model 'qwen2.5-coder:7b' is not installed"
- **Cause:** The model name in `OLLAMA_MODEL` or Admin Provider Config has not been pulled yet.
- **Fix:**
  ```bash
  ollama pull qwen2.5-coder:7b
  ```
  Wait for the download to finish, then refresh **Admin > AI Monitoring**.

## 3. Request Timeouts (`timeout` after 180s)
- **Cause:** Cold model loading into RAM/VRAM on the first request, or running a 7B+ model on CPU without enough RAM.
- **Fix:**
  - Warm up the model once with `ollama run qwen2.5-coder:7b "hello"`.
  - Increase `OLLAMA_TIMEOUT` (e.g., `240` or `300`) in `.env` or Admin AI Provider settings.
  - Lower `AI_MAX_CONCURRENT_GENERATIONS` to `1` or `2` so simultaneous requests do not thrash VRAM/RAM.

## 4. Resource Exhaustion / Out-of-Memory (`resource_exhausted`)
- **Cause:** Multiple heavy requests or insufficient VRAM/system RAM.
- **Fix:**
  - Keep `AI_MAX_CONCURRENT_GENERATIONS=1` or `2`.
  - Ensure at least 8 GB free RAM/VRAM for `qwen2.5-coder:7b`, or switch to a smaller model (e.g., `qwen2.5-coder:3b`) in Admin > AI Monitoring.

## 5. Gemini Quota Exhausted (`429 RESOURCE_EXHAUSTED`)
- **Behavior:** WebsiteForge detects daily Gemini quota exhaustion (`GeminiQuotaExhaustedError`), stops retrying immediately, and automatically routes to Ollama (or deterministic planning fallback) so generation/editing continues working without Gemini.
