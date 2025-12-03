"""
RAG Query Engine
Handles end-to-end query processing: retrieval + generation
"""

import sys
from typing import List, Dict, Any, Optional
import re
sys.path.append('..')

from retrieval.portkey_client import PortkeyClient
from retrieval.qdrant_manager import QdrantManager, SearchResult
from config.models import LLMModel, EmbeddingModel, select_llm_for_query


class RAGEngine:
    """
    Complete RAG engine for querying legacy codebases
    """

    def __init__(
        self,
        qdrant_manager: QdrantManager,
        portkey_client: PortkeyClient,
        embedding_model: EmbeddingModel = EmbeddingModel.TEXT_EMBED_3_LG
    ):
        """
        Initialize RAG engine

        Args:
            qdrant_manager: Configured QdrantManager instance
            portkey_client: Configured PortkeyClient instance
            embedding_model: Embedding model to use for queries
        """
        self.qdrant = qdrant_manager
        self.portkey = portkey_client
        self.embedding_model = embedding_model

    def query(
        self,
        query_text: str,
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        query_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute end-to-end RAG query

        Args:
            query_text: User's natural language query
            top_k: Number of chunks to retrieve
            filters: Optional metadata filters (e.g., {"language": "python"})
            query_type: Type of query ('rca', 'discovery', 'general')
                       If None, auto-detected from query text

        Returns:
            Dictionary with 'answer', 'sources', 'metadata'
        """
        # Step 1: Detect query type if not provided
        if query_type is None:
            query_type = self._detect_query_type(query_text)

        print(f"Query type: {query_type}")

        # Step 2: Retrieve relevant chunks
        retrieved_chunks = self._retrieve(
            query_text=query_text,
            top_k=top_k,
            filters=filters,
            query_type=query_type
        )

        print(f"Retrieved {len(retrieved_chunks)} chunks")

        if not retrieved_chunks:
            return {
                "answer": "No relevant code found for your query. Please try rephrasing or check your filters.",
                "sources": [],
                "metadata": {
                    "query_type": query_type,
                    "chunks_retrieved": 0
                }
            }

        # Step 3: Generate answer using LLM
        answer = self._generate_answer(
            query_text=query_text,
            retrieved_chunks=retrieved_chunks,
            query_type=query_type
        )

        # Step 4: Format sources
        sources = self._format_sources(retrieved_chunks)

        return {
            "answer": answer,
            "sources": sources,
            "metadata": {
                "query_type": query_type,
                "chunks_retrieved": len(retrieved_chunks),
                "llm_model": select_llm_for_query(query_type, len(answer)).value
            }
        }

    def _detect_query_type(self, query_text: str) -> str:
        """
        Automatically detect query type from query text

        Returns:
            'rca', 'discovery', or 'general'
        """
        query_lower = query_text.lower()

        # RCA keywords
        rca_keywords = [
            "why", "failed", "error", "issue", "problem", "cause", "root cause",
            "debug", "trace", "crash", "exception", "broken", "not working"
        ]

        if any(kw in query_lower for kw in rca_keywords):
            return "rca"

        # Discovery keywords
        discovery_keywords = [
            "script for", "find script", "which script", "locate",
            "handles", "manages", "processes", "responsible for"
        ]

        if any(kw in query_lower for kw in discovery_keywords):
            return "discovery"

        return "general"

    def _retrieve(
        self,
        query_text: str,
        top_k: int,
        filters: Optional[Dict[str, Any]],
        query_type: str
    ) -> List[SearchResult]:
        """
        Retrieve relevant chunks from vector database

        Args:
            query_text: User query
            top_k: Number of chunks to retrieve
            filters: Metadata filters
            query_type: Type of query

        Returns:
            List of SearchResult objects
        """
        # Generate query embedding
        query_vector = self.portkey.embed_text(
            text=query_text,
            model=self.embedding_model
        )

        # For RCA queries, cast a wider net
        if query_type == "rca":
            top_k = min(top_k * 2, 20)  # Retrieve more chunks for RCA

        # Execute vector search
        results = self.qdrant.search(
            query_vector=query_vector,
            limit=top_k,
            filters=filters,
            score_threshold=0.5  # Minimum similarity threshold
        )

        # For RCA, optionally expand with dependencies
        if query_type == "rca" and results:
            results = self._expand_with_dependencies(results)

        return results

    def _expand_with_dependencies(
        self,
        initial_results: List[SearchResult]
    ) -> List[SearchResult]:
        """
        Expand search results with related dependencies
        (Simplified version - full implementation would use Neo4j graph)

        Args:
            initial_results: Initial search results

        Returns:
            Expanded results including dependencies
        """
        expanded = list(initial_results)
        seen_scripts = {r.metadata.get('script_path') for r in initial_results}

        # Extract dependency information from top results
        for result in initial_results[:3]:  # Only expand top 3
            deps = result.metadata.get('dependency_list', [])
            calls_to = result.metadata.get('calls_to', [])

            # Search for chunks from dependent scripts
            for dep in deps[:2]:  # Limit to 2 dependencies per result
                if dep not in seen_scripts:
                    dep_results = self.qdrant.search(
                        query_vector=[0] * self.qdrant.embedding_dim,  # Dummy vector
                        limit=2,
                        filters={"script_path": dep}
                    )
                    expanded.extend(dep_results)
                    seen_scripts.add(dep)

        return expanded[:15]  # Cap total results

    def _generate_answer(
        self,
        query_text: str,
        retrieved_chunks: List[SearchResult],
        query_type: str
    ) -> str:
        """
        Generate answer using LLM with retrieved context

        Args:
            query_text: Original user query
            retrieved_chunks: Retrieved code chunks
            query_type: Type of query

        Returns:
            Generated answer
        """
        # Convert SearchResult to dict format expected by portkey_client
        chunk_dicts = [
            {
                "chunk_type": chunk.chunk_type,
                "content": chunk.content,
                "metadata": chunk.metadata,
                "score": chunk.score
            }
            for chunk in retrieved_chunks
        ]

        # Query LLM with context
        answer = self.portkey.query_with_context(
            query=query_text,
            context_chunks=chunk_dicts,
            query_type=query_type,
            max_tokens=4000
        )

        return answer

    def _format_sources(self, chunks: List[SearchResult]) -> List[Dict[str, Any]]:
        """
        Format source references from retrieved chunks

        Args:
            chunks: Retrieved chunks

        Returns:
            List of source dictionaries
        """
        sources = []
        seen_scripts = set()

        for chunk in chunks:
            script_path = chunk.metadata.get('script_path', 'Unknown')

            # Avoid duplicate script references
            if script_path in seen_scripts:
                continue

            seen_scripts.add(script_path)

            source = {
                "file": script_path,
                "language": chunk.metadata.get('script_language', 'Unknown'),
                "relevance_score": round(chunk.score, 3),
            }

            # Add function/class name if available
            if chunk.metadata.get('function_name'):
                source["function"] = chunk.metadata['function_name']
            if chunk.metadata.get('line_range'):
                source["lines"] = f"{chunk.metadata['line_range'][0]}-{chunk.metadata['line_range'][1]}"

            sources.append(source)

        return sources[:5]  # Return top 5 unique sources

    def search_scripts(
        self,
        query: str,
        language: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Simple script discovery search (optimized for "find script for X" queries)

        Args:
            query: Search query
            language: Optional language filter
            top_k: Number of results

        Returns:
            List of script summaries
        """
        filters = {}
        if language:
            filters["language"] = language

        # Only search file_summary chunks for discovery
        filters["chunk_type"] = "file_summary"

        # Retrieve
        query_vector = self.portkey.embed_text(query, model=self.embedding_model)
        results = self.qdrant.search(
            query_vector=query_vector,
            limit=top_k,
            filters=filters
        )

        # Format results
        scripts = []
        for r in results:
            scripts.append({
                "path": r.metadata.get('script_path'),
                "name": r.metadata.get('script_name'),
                "language": r.metadata.get('script_language'),
                "total_functions": r.metadata.get('total_functions', 0),
                "relevance_score": round(r.score, 3),
                "summary": r.content[:200] + "..."  # First 200 chars
            })

        return scripts


# Example usage
if __name__ == "__main__":
    from retrieval.portkey_client import PortkeyClient
    from retrieval.qdrant_manager import QdrantManager

    # Initialize components
    portkey = PortkeyClient()
    qdrant = QdrantManager(
        collection_name="legacy_code_chunks",
        qdrant_path="./qdrant_data"
    )

    # Initialize engine
    engine = RAGEngine(
        qdrant_manager=qdrant,
        portkey_client=portkey
    )

    # Example query 1: Script discovery
    result = engine.query(
        query_text="Script for nightly log rotation and archiving",
        top_k=5
    )

    print("=== Script Discovery Query ===")
    print(f"Answer: {result['answer']}\n")
    print("Sources:")
    for src in result['sources']:
        print(f"  - {src['file']} ({src['language']}) - Score: {src['relevance_score']}")

    print("\n" + "="*50 + "\n")

    # Example query 2: Root Cause Analysis
    result = engine.query(
        query_text="Why did the backup job fail on 2024-11-20?",
        top_k=10,
        query_type="rca"
    )

    print("=== Root Cause Analysis Query ===")
    print(f"Answer: {result['answer']}\n")
    print("Sources:")
    for src in result['sources']:
        print(f"  - {src['file']} ({src.get('function', 'N/A')}) - Score: {src['relevance_score']}")
