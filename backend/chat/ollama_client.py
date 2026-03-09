"""
HTTP client for the Ollama local inference server.

Supports both streaming (SSE) and non-streaming chat completions.
Handles connection errors gracefully — never crashes the app if Ollama
is unavailable.
"""

import json
import logging
from typing import Generator, Optional

import httpx

from backend.config import settings

logger = logging.getLogger(__name__)

_CHAT_ENDPOINT = "/api/chat"
_TAGS_ENDPOINT = "/api/tags"


def check_model_available(model: Optional[str] = None) -> bool:
    """
    Check whether the configured Ollama model is available locally.

    Args:
        model: Model name to check. Defaults to settings.ollama_model.

    Returns:
        bool: True if model is available, False if not found or Ollama is down.
    """
    model = model or settings.ollama_model
    try:
        response = httpx.get(
            f"{settings.ollama_base_url}{_TAGS_ENDPOINT}",
            timeout=5.0,
        )
        response.raise_for_status()
        tags = response.json()
        available_models = [m.get("name", "") for m in tags.get("models", [])]
        # Match on prefix to handle "llama3.2:3b" vs "llama3.2:3b-instruct-q8_0"
        model_base = model.split(":")[0]
        return any(m.startswith(model_base) for m in available_models)
    except Exception as exc:
        logger.warning("Cannot reach Ollama at %s: %s", settings.ollama_base_url, exc)
        return False


def chat(
    message: str,
    system_prompt: str,
    model: Optional[str] = None,
) -> str:
    """
    Send a non-streaming chat request to Ollama.

    Args:
        message: User message.
        system_prompt: System prompt (with RAG context injected).
        model: Model override. Defaults to settings.ollama_model.

    Returns:
        str: Model response text.

    Raises:
        RuntimeError: If Ollama is unreachable or returns an error.
    """
    model = model or settings.ollama_model
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": message},
        ],
        "stream": False,
    }
    try:
        response = httpx.post(
            f"{settings.ollama_base_url}{_CHAT_ENDPOINT}",
            json=payload,
            timeout=settings.ollama_timeout_sec,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("message", {}).get("content", "")
    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {settings.ollama_base_url}. "
            "Ensure Ollama is running (`ollama serve`)."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            f"Ollama request timed out after {settings.ollama_timeout_sec}s."
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Ollama request failed: {exc}") from exc


def chat_stream(
    message: str,
    system_prompt: str,
    model: Optional[str] = None,
) -> Generator[str, None, None]:
    """
    Send a streaming chat request to Ollama and yield token chunks.

    Args:
        message: User message.
        system_prompt: System prompt with RAG context.
        model: Model override. Defaults to settings.ollama_model.

    Yields:
        str: Each token chunk from the model's response.

    Raises:
        RuntimeError: If Ollama is unreachable.
    """
    model = model or settings.ollama_model
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": message},
        ],
        "stream": True,
    }

    try:
        with httpx.stream(
            "POST",
            f"{settings.ollama_base_url}{_CHAT_ENDPOINT}",
            json=payload,
            timeout=settings.ollama_timeout_sec,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.strip():
                    continue
                try:
                    chunk = json.loads(line)
                    content = chunk.get("message", {}).get("content", "")
                    if content:
                        yield content
                    if chunk.get("done"):
                        break
                except json.JSONDecodeError:
                    continue
    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {settings.ollama_base_url}."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(f"Ollama stream timed out.") from exc
