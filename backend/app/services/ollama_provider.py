"""
Ollama AI Provider for WebsiteForge.
Communicates exclusively from the backend to the configured Ollama inference endpoint
(local http://localhost:11434 in dev, or secured remote endpoint in production).
"""

import asyncio
import json
import logging
from typing import Any, AsyncIterator, Callable, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class OllamaError(RuntimeError):
    """Structured error raised by OllamaProvider with an error category for telemetry."""

    def __init__(self, message: str, category: str = "ollama_error"):
        super().__init__(message)
        self.category = category


class OllamaProvider:
    """Backend-only async client for Ollama (/api/chat, /api/tags)."""

    name = "ollama"

    def __init__(
        self,
        base_url: Optional[str] = None,
        default_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        api_key: Optional[str] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL or "http://localhost:11434").rstrip("/")
        self.default_model = default_model or settings.OLLAMA_MODEL or "qwen2.5-coder:7b"
        self.default_timeout = float(timeout_seconds or settings.OLLAMA_TIMEOUT or 180)
        self._api_key = (api_key if api_key is not None else settings.OLLAMA_API_KEY) or ""
        self._http_client: Optional[httpx.AsyncClient] = None
        self._http_loop: Optional[asyncio.AbstractEventLoop] = None

    def _get_client(self, timeout: httpx.Timeout | float) -> tuple[httpx.AsyncClient, bool]:
        """Reuse a persistent keep-alive AsyncClient per event loop when not mocked."""
        if not isinstance(httpx.AsyncClient, type):
            return httpx.AsyncClient(timeout=timeout), True
        loop = asyncio.get_running_loop()
        if (
            self._http_client is None
            or self._http_client.is_closed
            or self._http_loop is not loop
        ):
            self._http_client = httpx.AsyncClient(
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)
            )
            self._http_loop = loop
        return self._http_client, False

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key.strip():
            headers["Authorization"] = f"Bearer {self._api_key.strip()}"
        return headers

    async def list_models(self, timeout_seconds: float = 5.0) -> list[dict[str, Any]]:
        """Query /api/tags and return installed model descriptors."""
        client, should_close = self._get_client(timeout_seconds)
        try:
            try:
                resp = await client.get(
                    f"{self.base_url}/api/tags",
                    headers=self._headers(),
                    timeout=timeout_seconds,
                )
            except httpx.ConnectError as exc:
                raise OllamaError(
                    f"Cannot connect to Ollama at {self.base_url}. Ensure the Ollama service is running.",
                    category="connection_error",
                ) from exc
            except httpx.TimeoutException as exc:
                raise OllamaError(
                    f"Timed out connecting to Ollama at {self.base_url}.",
                    category="timeout",
                ) from exc
        finally:
            if should_close:
                await client.aclose()

        if resp.status_code >= 400:
            raise OllamaError(
                f"Ollama /api/tags returned HTTP {resp.status_code}.",
                category="connection_error",
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise OllamaError("Ollama /api/tags returned malformed JSON.", category="malformed_response") from exc

        models = data.get("models")
        if not isinstance(models, list):
            return []
        return [m for m in models if isinstance(m, dict)]

    async def check_health(self, model_name: Optional[str] = None) -> dict[str, Any]:
        """Safe health check that never crashes the app when Ollama is offline."""
        target_model = model_name or self.default_model
        try:
            models = await self.list_models(timeout_seconds=5.0)
            installed_names = [str(m.get("name") or m.get("model") or "") for m in models if m.get("name") or m.get("model")]
            model_available = self._matches_installed(target_model, installed_names)
            return {
                "connected": True,
                "base_url": self.base_url,
                "configured_model": target_model,
                "model_available": model_available,
                "installed_models": [
                    {
                        "name": str(m.get("name") or m.get("model") or ""),
                        "size": m.get("size"),
                        "modified_at": m.get("modified_at"),
                        "details": m.get("details") if isinstance(m.get("details"), dict) else {},
                    }
                    for m in models
                ],
                "error": None
                if model_available
                else f"Configured model '{target_model}' is not installed in Ollama.",
            }
        except OllamaError as exc:
            return {
                "connected": False,
                "base_url": self.base_url,
                "configured_model": target_model,
                "model_available": False,
                "installed_models": [],
                "error": str(exc),
            }
        except Exception as exc:
            return {
                "connected": False,
                "base_url": self.base_url,
                "configured_model": target_model,
                "model_available": False,
                "installed_models": [],
                "error": f"Ollama health check failed: {exc}",
            }

    @staticmethod
    def _matches_installed(target_model: str, installed_names: list[str]) -> bool:
        if not target_model:
            return False
        if target_model in installed_names:
            return True
        if ":" not in target_model and f"{target_model}:latest" in installed_names:
            return True
        return False

    async def generate_content(
        self,
        prompt: str,
        model_name: Optional[str] = None,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
        tools: Optional[list[Callable[..., Any]]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> tuple[str, Optional[int], Optional[int]]:
        """Send a chat completion request to Ollama /api/chat and return (text, prompt_tokens, completion_tokens)."""
        if len(prompt) > settings.AI_MAX_PROMPT_CHARS:
            raise OllamaError(
                f"Prompt exceeds maximum allowed size ({settings.AI_MAX_PROMPT_CHARS} chars).",
                category="validation_error",
            )

        target_model = model_name or self.default_model
        effective_timeout = float(timeout_seconds or self.default_timeout)

        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": 0.2 if json_mode else 0.4,
                "num_ctx": 8192,
                "num_predict": 4096,
            },
        }
        if json_mode:
            payload["format"] = "json"

        req_timeout = httpx.Timeout(effective_timeout, connect=10.0)
        client, should_close = self._get_client(req_timeout)
        try:
            resp = await client.post(
                f"{self.base_url}/api/chat",
                headers=self._headers(),
                json=payload,
                timeout=req_timeout,
            )
        except asyncio.CancelledError:
            raise
        except httpx.ConnectError as exc:
            raise OllamaError(
                f"Ollama is unreachable at {self.base_url}.",
                category="connection_error",
            ) from exc
        except httpx.TimeoutException as exc:
            raise OllamaError(
                f"Ollama request timed out after {effective_timeout:.0f}s (model loading or generation delay).",
                category="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama HTTP error: {exc}", category="connection_error") from exc
        finally:
            if should_close:
                await client.aclose()

        if resp.status_code == 404:
            raise OllamaError(
                f"Ollama model '{target_model}' was not found. Pull it with: ollama pull {target_model}",
                category="model_not_found",
            )
        if resp.status_code in (429, 503):
            raise OllamaError(
                f"Ollama server is busy or out of resources (HTTP {resp.status_code}).",
                category="resource_exhausted",
            )
        if resp.status_code >= 400:
            err_body = ""
            try:
                err_body = str(resp.json().get("error") or resp.text[:300])
            except Exception:
                err_body = resp.text[:300]
            cat = "resource_exhausted" if "memory" in err_body.lower() else "ollama_error"
            if "not found" in err_body.lower():
                cat = "model_not_found"
            raise OllamaError(f"Ollama returned HTTP {resp.status_code}: {err_body}", category=cat)

        try:
            data = resp.json()
        except ValueError as exc:
            raise OllamaError("Ollama returned malformed JSON payload.", category="malformed_response") from exc

        if not isinstance(data, dict):
            raise OllamaError("Ollama returned unexpected non-object response.", category="malformed_response")

        if data.get("error"):
            err_msg = str(data["error"])
            cat = "resource_exhausted" if "memory" in err_msg.lower() else "ollama_error"
            raise OllamaError(f"Ollama error: {err_msg}", category=cat)

        msg = data.get("message")
        text = ""
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            text = msg["content"].strip()
        elif isinstance(data.get("response"), str):
            text = data["response"].strip()

        if not text:
            raise OllamaError("Ollama returned an empty response.", category="malformed_response")

        if len(text) > settings.AI_MAX_OUTPUT_CHARS:
            text = text[: settings.AI_MAX_OUTPUT_CHARS]

        prompt_tokens = data.get("prompt_eval_count")
        completion_tokens = data.get("eval_count")
        return (
            text,
            int(prompt_tokens) if isinstance(prompt_tokens, int) else None,
            int(completion_tokens) if isinstance(completion_tokens, int) else None,
        )

    async def stream_content(
        self,
        prompt: str,
        model_name: Optional[str] = None,
        system_instruction: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> AsyncIterator[str]:
        """Stream incremental text chunks from Ollama /api/chat."""
        target_model = model_name or self.default_model
        effective_timeout = float(timeout_seconds or self.default_timeout)

        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": target_model,
            "messages": messages,
            "stream": True,
        }

        async with httpx.AsyncClient(timeout=httpx.Timeout(effective_timeout, connect=10.0)) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                headers=self._headers(),
                json=payload,
            ) as resp:
                if resp.status_code >= 400:
                    raise OllamaError(f"Ollama stream failed with HTTP {resp.status_code}.", category="ollama_error")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except ValueError:
                        continue
                    msg = chunk.get("message")
                    if isinstance(msg, dict) and msg.get("content"):
                        yield str(msg["content"])
                    if chunk.get("done"):
                        break
