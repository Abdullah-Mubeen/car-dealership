import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app import state
from app.models.schemas import HealthResponse, JobStatus, ScrapeRequest, ScrapeResponse
from app.services.ingestion import ingest_site

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/ingestion/scrape", response_model=ScrapeResponse, summary="Start website ingestion")
async def start_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks) -> ScrapeResponse:
    job_id = str(uuid4())
    job: dict = {
        "job_id": job_id,
        "status": JobStatus.pending,
        "url": req.url,
        "pages_scraped": 0,
        "chunks_indexed": 0,
        "error": None,
    }
    state.jobs[job_id] = job
    background_tasks.add_task(_run, job)
    return ScrapeResponse(job_id=job_id, status=JobStatus.pending, url=req.url)


@router.get("/ingestion/scrape/{job_id}", response_model=ScrapeResponse, summary="Poll job status")
async def get_status(job_id: str) -> ScrapeResponse:
    job = state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return ScrapeResponse(
        job_id=job["job_id"],
        status=job["status"],
        url=job["url"],
        pages_scraped=job["pages_scraped"],
        chunks_indexed=job["chunks_indexed"],
        message=job.get("error") or "",
    )


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health() -> HealthResponse:
    from app.utils.embeddings import get_openai
    from app.utils.pinecone_client import get_pinecone

    pc_ok = oai_ok = False
    try:
        get_pinecone().list_indexes()
        pc_ok = True
    except Exception:
        pass
    try:
        get_openai()
        oai_ok = True
    except Exception:
        pass

    return HealthResponse(
        status="ok" if pc_ok and oai_ok else "degraded",
        pinecone=pc_ok,
        openai=oai_ok,
        timestamp=datetime.now(timezone.utc),
    )


async def _run(job: dict) -> None:
    job["status"] = JobStatus.running
    try:
        await ingest_site(job)
        job["status"] = JobStatus.completed
    except Exception as exc:
        job["status"] = JobStatus.failed
        job["error"] = str(exc)
        logger.exception("Ingestion failed for job %s", job["job_id"])
