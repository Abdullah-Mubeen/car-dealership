import asyncio
import logging
import secrets
import string

from fastapi import APIRouter, Depends, HTTPException

from app.middleware.auth import CurrentUser, get_current_user
from app.models.schemas import ChatMessage, ChatRequest, ChatResponse, SessionSummary
from app.services.retrieval import retrieve_and_answer
from app.utils.supabase_client import get_svc

router = APIRouter()
logger = logging.getLogger(__name__)

_ALPHABET = string.ascii_letters + string.digits


def _new_session_id() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(12))


async def _load_session(session_id: str, org_id: str) -> list[dict] | None:
    svc = get_svc()
    result = await asyncio.to_thread(
        lambda: svc.table("rag_sessions")
        .select("history")
        .eq("id", session_id)
        .eq("org_id", org_id)
        .execute()
    )
    if not result.data:
        return None
    return result.data[0]["history"]


async def _save_session(
    session_id: str,
    org_id: str,
    user_id: str,
    history: list[dict],
    title: str | None,
) -> None:
    svc = get_svc()
    await asyncio.to_thread(
        lambda: svc.table("rag_sessions")
        .upsert(
            {
                "id": session_id,
                "org_id": org_id,
                "user_id": user_id,
                "title": title,
                "history": history,
            }
        )
        .execute()
    )


@router.post(
    "/conversations",
    response_model=ChatResponse,
    summary="Chat with the RAG assistant — every exchange is saved",
)
async def chat(
    req: ChatRequest,
    user: CurrentUser = Depends(get_current_user),
) -> ChatResponse:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")

    session_id = _new_session_id()
    history = []

    svc = get_svc()
    org_row = await asyncio.to_thread(
        lambda: svc.table("organizations").select("settings").eq("id", user.org_id).single().execute()
    )
    system_prompt = (org_row.data or {}).get("settings", {}).get("system_prompt") or None

    result = await retrieve_and_answer(
        question=req.message,
        org_id=user.org_id,
        system_prompt=system_prompt,
        history=history,
    )

    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": result.answer})

    # Title = first 80 chars of the opening user message
    title = history[0]["content"][:80] if len(history) == 2 else None

    await _save_session(session_id, user.org_id, user.user_id, history, title)

    logger.info("Chat | session=%s | org=%s | chunks=%d", session_id, user.org_id, result.retrieved_chunks)

    return ChatResponse(
        session_id=session_id,
        answer=result.answer,
        sources=result.sources,
        retrieved_chunks=result.retrieved_chunks,
        history=[ChatMessage(role=m["role"], content=m["content"]) for m in history],
    )


@router.get(
    "/conversations",
    response_model=list[SessionSummary],
    summary="List all chat sessions for this dealership",
)
async def list_sessions(
    user: CurrentUser = Depends(get_current_user),
) -> list[SessionSummary]:
    svc = get_svc()
    result = await asyncio.to_thread(
        lambda: svc.table("rag_sessions")
        .select("id, title, history, created_at, updated_at")
        .eq("org_id", user.org_id)
        .order("updated_at", desc=True)
        .execute()
    )
    return [
        SessionSummary(
            session_id=row["id"],
            title=row.get("title"),
            message_count=len(row["history"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        for row in (result.data or [])
    ]


@router.get(
    "/conversations/{session_id}",
    response_model=list[ChatMessage],
    summary="View the full conversation history for a session",
)
async def get_session(
    session_id: str,
    user: CurrentUser = Depends(get_current_user),
) -> list[ChatMessage]:
    history = await _load_session(session_id, user.org_id)
    if history is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return [ChatMessage(role=m["role"], content=m["content"]) for m in history]


@router.delete(
    "/conversations/{session_id}",
    summary="Delete a conversation session",
)
async def delete_session(
    session_id: str,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    history = await _load_session(session_id, user.org_id)
    if history is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    svc = get_svc()
    await asyncio.to_thread(
        lambda: svc.table("rag_sessions")
        .delete()
        .eq("id", session_id)
        .eq("org_id", user.org_id)
        .execute()
    )
    logger.info("Session deleted: %s | org=%s", session_id, user.org_id)
    return {"session_id": session_id, "deleted": True}
