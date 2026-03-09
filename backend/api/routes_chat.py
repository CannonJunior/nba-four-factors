"""
API routes for AI chat backed by Ollama.

Supports both non-streaming (POST /api/chat/message) and
streaming SSE (GET /api/chat/stream) endpoints.
"""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.api.schemas import ChatMessageRequest, ChatMessageResponse
from backend.chat import ollama_client
from backend.chat.context_builder import build_game_context, build_general_context
from backend.chat.prompts import build_system_prompt
from backend.config import settings
from backend.db.base import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


def _build_prompt_with_context(db: Session, game_id: str | None) -> tuple[str, bool]:
    """
    Build system prompt with optional game-specific RAG context.

    Args:
        db: Active database session.
        game_id: Optional game ID for context injection.

    Returns:
        tuple[str, bool]: (system_prompt, context_was_used)
    """
    if game_id:
        game_context = build_game_context(db, game_id)
        if game_context:
            return build_system_prompt(game_context), True

    # Fall back to general dataset context
    general_context = build_general_context(db)
    return build_system_prompt(general_context), False


@router.post("/message", response_model=ChatMessageResponse)
def chat_message(
    request: ChatMessageRequest,
    db: Session = Depends(get_db),
) -> ChatMessageResponse:
    """
    Send a message to the AI assistant and receive a non-streaming response.

    Optionally inject a specific game's data as context via game_id.
    """
    system_prompt, context_used = _build_prompt_with_context(db, request.game_id)

    try:
        response_text = ollama_client.chat(
            message=request.message,
            system_prompt=system_prompt,
            model=settings.ollama_model,
        )
    except RuntimeError as exc:
        logger.error("Ollama error: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))

    return ChatMessageResponse(
        response=response_text,
        model=settings.ollama_model,
        context_used=context_used,
    )


@router.get("/stream")
def chat_stream(
    message: str = Query(..., description="User message"),
    game_id: str | None = Query(None, description="Optional game ID for context"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Stream a chat response via Server-Sent Events (SSE).

    The frontend connects to this endpoint and receives token chunks
    as they arrive from the Ollama model.
    """
    system_prompt, _context_used = _build_prompt_with_context(db, game_id)

    def generate():
        """Yield SSE-formatted token chunks from Ollama.

        Chunks are JSON-encoded so embedded newlines don't break SSE framing.
        The frontend decodes with JSON.parse() before appending to the message.
        """
        try:
            for chunk in ollama_client.chat_stream(
                message=message,
                system_prompt=system_prompt,
                model=settings.ollama_model,
            ):
                # JSON-encode so newlines inside chunks can't split SSE lines
                yield f"data: {json.dumps(chunk)}\n\n"
        except RuntimeError as exc:
            logger.error("Ollama stream error: %s", exc)
            yield f"data: [ERROR] {json.dumps(str(exc))}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering if behind proxy
        },
    )
