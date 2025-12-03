"""
FastAPI Server for Legacy Code RAG System
Provides REST API for querying the codebase
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import sys
import os
sys.path.append('..')

from retrieval.rag_engine import RAGEngine
from retrieval.portkey_client import PortkeyClient
from retrieval.qdrant_manager import QdrantManager
from config.models import EmbeddingModel

# Initialize FastAPI app
app = FastAPI(
    title="Legacy Code RAG API",
    description="AI-powered code discovery and root cause analysis for legacy codebases",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global RAG engine instance (initialized on startup)
rag_engine: Optional[RAGEngine] = None


# Pydantic models for request/response
class QueryRequest(BaseModel):
    query: str = Field(..., description="Natural language query about the codebase")
    top_k: int = Field(10, ge=1, le=50, description="Number of chunks to retrieve")
    filters: Optional[Dict[str, Any]] = Field(None, description="Metadata filters (e.g., {'language': 'python'})")
    query_type: Optional[str] = Field(None, description="Query type: 'rca', 'discovery', or 'general'")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "Script for nightly log rotation and archiving",
                "top_k": 10,
                "filters": {"language": "python"},
                "query_type": "discovery"
            }
        }


class QueryResponse(BaseModel):
    answer: str = Field(..., description="Generated answer from LLM")
    sources: List[Dict[str, Any]] = Field(..., description="Source code references")
    metadata: Dict[str, Any] = Field(..., description="Query metadata (type, chunks retrieved, etc.)")


class ScriptSearchRequest(BaseModel):
    query: str = Field(..., description="Search query for script discovery")
    language: Optional[str] = Field(None, description="Filter by language (python, perl, bash)")
    top_k: int = Field(5, ge=1, le=20, description="Number of scripts to return")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "backup and restore database",
                "language": "bash",
                "top_k": 5
            }
        }


class ScriptSearchResponse(BaseModel):
    scripts: List[Dict[str, Any]] = Field(..., description="List of matching scripts")


class HealthResponse(BaseModel):
    status: str
    qdrant_connected: bool
    portkey_configured: bool
    total_chunks: int


# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize RAG engine on server startup"""
    global rag_engine

    print("=== Initializing RAG System ===")

    # Get configuration from environment
    qdrant_url = os.getenv("QDRANT_URL")  # e.g., "http://localhost:6333"
    qdrant_path = os.getenv("QDRANT_PATH", "./qdrant_data")
    collection_name = os.getenv("COLLECTION_NAME", "legacy_code_chunks")

    try:
        # Initialize Portkey client
        portkey_client = PortkeyClient(
            embedding_model=EmbeddingModel.TEXT_EMBED_3_LG
        )
        print("✓ Portkey client initialized")

        # Initialize Qdrant manager
        qdrant_manager = QdrantManager(
            collection_name=collection_name,
            qdrant_url=qdrant_url,
            qdrant_path=qdrant_path,
            embedding_dim=3072
        )
        print("✓ Qdrant manager initialized")

        # Initialize RAG engine
        rag_engine = RAGEngine(
            qdrant_manager=qdrant_manager,
            portkey_client=portkey_client,
            embedding_model=EmbeddingModel.TEXT_EMBED_3_LG
        )
        print("✓ RAG engine ready")

    except Exception as e:
        print(f"✗ Failed to initialize RAG system: {e}")
        raise


# API Endpoints

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint with API information"""
    return {
        "message": "Legacy Code RAG API",
        "version": "1.0.0",
        "endpoints": {
            "POST /query": "Execute RAG query",
            "POST /search": "Search for scripts",
            "GET /health": "Health check",
            "GET /stats": "System statistics"
        }
    }


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """Health check endpoint"""
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine not initialized")

    try:
        stats = rag_engine.qdrant.get_collection_stats()
        total_chunks = stats.get("total_points", 0)
        qdrant_ok = True
    except Exception:
        total_chunks = 0
        qdrant_ok = False

    portkey_ok = bool(os.getenv("PORTKEY_API_KEY"))

    return {
        "status": "healthy" if (qdrant_ok and portkey_ok) else "degraded",
        "qdrant_connected": qdrant_ok,
        "portkey_configured": portkey_ok,
        "total_chunks": total_chunks
    }


@app.get("/stats", tags=["System"])
async def get_stats():
    """Get system statistics"""
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine not initialized")

    try:
        stats = rag_engine.qdrant.get_collection_stats()
        return {
            "total_chunks": stats.get("total_points", 0),
            "vector_dimension": stats.get("vector_dimension", 0),
            "embedding_model": rag_engine.embedding_model.value,
            "collection_name": rag_engine.qdrant.collection_name
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get stats: {str(e)}")


@app.post("/query", response_model=QueryResponse, tags=["Query"])
async def query_codebase(request: QueryRequest):
    """
    Execute a RAG query against the codebase

    This endpoint handles both script discovery and root cause analysis queries.
    The query type is auto-detected or can be explicitly specified.

    **Query Types:**
    - `discovery`: Find scripts for specific use cases
    - `rca`: Root cause analysis for operational issues
    - `general`: General code questions
    """
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine not initialized")

    try:
        result = rag_engine.query(
            query_text=request.query,
            top_k=request.top_k,
            filters=request.filters,
            query_type=request.query_type
        )

        return QueryResponse(
            answer=result["answer"],
            sources=result["sources"],
            metadata=result["metadata"]
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@app.post("/search", response_model=ScriptSearchResponse, tags=["Search"])
async def search_scripts(request: ScriptSearchRequest):
    """
    Search for scripts by description or functionality

    Optimized for script discovery - returns file-level summaries
    rather than individual functions.
    """
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine not initialized")

    try:
        scripts = rag_engine.search_scripts(
            query=request.query,
            language=request.language,
            top_k=request.top_k
        )

        return ScriptSearchResponse(scripts=scripts)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@app.get("/filters", tags=["System"])
async def get_available_filters():
    """
    Get available filter options for queries

    Returns lists of unique values for filterable fields.
    """
    return {
        "languages": ["python", "perl", "bash"],
        "chunk_types": ["file_summary", "function", "class", "dependency"],
        "filter_fields": [
            "language",
            "script_name",
            "function_name",
            "chunk_type",
            "script_path"
        ]
    }


# Run server (for development)
if __name__ == "__main__":
    import uvicorn

    # Check for required environment variables
    if not os.getenv("PORTKEY_API_KEY"):
        print("WARNING: PORTKEY_API_KEY not set in environment")
        print("Set it with: export PORTKEY_API_KEY=your_key_here")

    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
