from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel


class JobStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ScrapeRequest(BaseModel):
    url: str


class ScrapeResponse(BaseModel):
    job_id: str
    status: JobStatus
    url: str
    pages_scraped: int = 0
    chunks_indexed: int = 0
    message: str = ""


class QueryRequest(BaseModel):
    question: str
    domain: Optional[str] = None  # e.g. "example.com" — narrows retrieval to one site
    top_k: Optional[int] = None


class Source(BaseModel):
    url: str
    title: str
    section: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    retrieved_chunks: int


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None  # None = new session
    domain: Optional[str] = None
    top_k: Optional[int] = None


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    sources: List[Source]
    retrieved_chunks: int
    history: List[ChatMessage]


class HealthResponse(BaseModel):
    status: str
    pinecone: bool
    openai: bool
    timestamp: datetime
