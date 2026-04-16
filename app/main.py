"""
FastAPI application for the NL2SQL service.
Provides a REST API and SSE streaming endpoint.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import AzureOpenAI

from app.config import get_settings
from app.models import ChatRequest, ChatResponse
from app.schema.loader import load_schema
from app.pipeline.orchestrator import NL2SQLPipeline


pipeline: NL2SQLPipeline | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load schema and initialize pipeline on startup."""
    global pipeline
    settings = get_settings()

    client = AzureOpenAI(
        azure_endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
    )

    print("Loading database schema...")
    tables = load_schema(settings)
    print(f"Loaded {len(tables)} tables.")

    pipeline = NL2SQLPipeline(settings=settings, tables=tables, client=client)
    yield
    pipeline = None


app = FastAPI(
    title="NL2SQL",
    description="Natural Language to SQL query engine",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "tables_loaded": len(pipeline.tables) if pipeline else 0}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    if not pipeline:
        raise HTTPException(status_code=503, detail="Service not ready")

    try:
        return pipeline.process(
            message=request.message,
            session_id=request.session_id,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal error processing your request")
