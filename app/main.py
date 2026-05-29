import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.routes import chat, query, scraper
from app.utils.pinecone_client import ensure_index

settings = get_settings()
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("RagBridge starting up…")
    await ensure_index()
    yield
    logger.info("RagBridge shut down.")


app = FastAPI(
    title="RagBridge",
    description="Scrape any website and query it with maximum factual accuracy.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(scraper.router, prefix="/ragbridge", tags=["Ingestion"])
app.include_router(query.router, prefix="/ragbridge", tags=["Search"])
app.include_router(chat.router, prefix="/ragbridge", tags=["Conversations"])
