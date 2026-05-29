import logging
import uuid

from fastapi import APIRouter, HTTPException

from app import state
from app.models.schemas import ChatMessage, ChatRequest, ChatResponse
from app.services.retrieval import retrieve_and_answer

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post(
    "/conversations",
    response_model=ChatResponse,
    summary="Chat with the RAG bot about any indexed website",
)
async def chat(req: ChatRequest) -> ChatResponse:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")

    # Resolve or create session
    session_id = req.session_id or str(uuid.uuid4())
    if session_id not in state.sessions:
        state.sessions[session_id] = []

    history = state.sessions[session_id]

    result = await retrieve_and_answer(
        question=req.message,
        domain=req.domain,
        top_k=req.top_k,
        history=history,
    )

    # Persist this exchange into the session
    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": result.answer})

    logger.info(
        "Chat answered | session=%s | chunks=%d | domain=%s",
        session_id, result.retrieved_chunks, req.domain,
    )

    return ChatResponse(
        session_id=session_id,
        answer=result.answer,
        sources=result.sources,
        retrieved_chunks=result.retrieved_chunks,
        history=[ChatMessage(role=m["role"], content=m["content"]) for m in history],
    )


@router.get(
    "/chat/{session_id}",
    response_model=list[ChatMessage],
    summary="Retrieve conversation history for a session",
)
async def get_history(session_id: str) -> list[ChatMessage]:
    history = state.sessions.get(session_id)
    if history is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return [ChatMessage(role=m["role"], content=m["content"]) for m in history]


@router.delete(
    "/chat/{session_id}",
    summary="Clear a conversation session",
)
async def clear_session(session_id: str) -> dict:
    if session_id not in state.sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    del state.sessions[session_id]
    logger.info("Session cleared: %s", session_id)
    return {"session_id": session_id, "cleared": True}
