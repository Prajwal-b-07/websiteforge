# Public Deployment Requirements for WebsiteForge + Ollama

## How Public Users Access WebsiteForge

WebsiteForge is a **public multi-user web platform**. End users only need a modern web browser:
- They do **not** install Ollama, Python, or AI models.
- They do **not** need an NVIDIA GPU or a Gemini API key.
- Their browser talks **only** to the WebsiteForge frontend/backend (`HTTPS`).
- The WebsiteForge backend communicates privately with the Ollama inference server (`OLLAMA_BASE_URL`).

---

## Why `localhost:11434` Only Works for Local Development

`http://localhost:11434` refers to the machine running the **backend**, not the visitor's computer.
In public production:
- A personal laptop is **not** a reliable inference server (sleep mode, residential ISP upload limits, dynamic IP, thermal throttling, power outages).
- If you temporarily use a personal machine via a private tunnel (e.g., WireGuard/Tailscale or Cloudflare Tunnel with service-token auth) for testing, keep expectations realistic: generation will fail whenever the laptop sleeps or disconnects.

---

## Production Inference Architecture

1. **Dedicated GPU Server / Cloud VM** (e.g., RTX 4090 / L4 / A10G with 16–24 GB VRAM for `qwen2.5-coder:7b` or `14b`).
2. **Never Expose Port `11434` Directly to the Public Internet:**
   - Bind Ollama to `127.0.0.1:11434` behind a reverse proxy (Nginx/Caddy) with **TLS** and **Bearer token** authentication (`OLLAMA_API_KEY`), **or** place it inside a private VPC/WireGuard network accessible only by the backend IP.
3. **Redis + Dedicated Worker:**
   - Run `REDIS_URL=redis://...` and `python -m app.worker` so concurrent requests queue cleanly and survive API worker restarts.
4. **Hardware & Concurrency Expectations (~10 Initial Users):**
   - With 1 GPU running `qwen2.5-coder:7b` (Q4_K_M, ~4.7 GB), set `AI_MAX_CONCURRENT_GENERATIONS=2` (or `1` on 8 GB VRAM GPUs).
   - 10 users rarely click Generate at the exact same second; queuing excess requests prevents GPU OOM crashes while keeping typical multi-page generation latency around 10–35 seconds per request on GPU (longer on CPU-only hosts).
