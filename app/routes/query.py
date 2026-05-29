import logging

from fastapi import APIRouter, HTTPException

from app.models.schemas import QueryRequest, QueryResponse
from app.services.retrieval import retrieve_and_answer

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/search", response_model=QueryResponse, summary="Ask a question about an indexed website")
async def query(req: QueryRequest) -> QueryResponse:
    if not req.question.strip():
        raise HTTPException(status_code=422, detail="question must not be empty")

    result = await retrieve_and_answer(
        question=req.question,
        domain=req.domain,
        top_k=req.top_k,
    )
    logger.info("Query answered with %d chunks | raw_domain=%s", result.retrieved_chunks, req.domain)
    return result
