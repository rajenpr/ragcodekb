"""
Qdrant Vector Database Manager
Handles all vector storage and retrieval operations
"""

from typing import List, Dict, Optional, Any
from dataclasses import dataclass
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    Range,
    SearchRequest,
    Prefetch,
    PayloadSchemaType
)
import uuid


@dataclass
class SearchResult:
    """Wrapper for search results"""
    chunk_id: str
    score: float
    content: str
    metadata: Dict[str, Any]
    chunk_type: str


class QdrantManager:
    """
    Manage Qdrant vector database operations for code RAG
    """

    def __init__(
        self,
        collection_name: str = "legacy_code_chunks",
        qdrant_url: Optional[str] = None,
        qdrant_path: Optional[str] = "./qdrant_data",
        embedding_dim: int = 3072  # text-embed-3-lg default
    ):
        """
        Initialize Qdrant client

        Args:
            collection_name: Name of the Qdrant collection
            qdrant_url: URL for remote Qdrant (e.g., "http://localhost:6333")
            qdrant_path: Path for local Qdrant storage (used if qdrant_url is None)
            embedding_dim: Dimension of embedding vectors
        """
        self.collection_name = collection_name
        self.embedding_dim = embedding_dim

        # Initialize client (local or remote)
        if qdrant_url:
            self.client = QdrantClient(url=qdrant_url)
            print(f"Connected to Qdrant at {qdrant_url}")
        else:
            self.client = QdrantClient(path=qdrant_path)
            print(f"Using local Qdrant storage at {qdrant_path}")

    def create_collection(self, recreate: bool = False):
        """
        Create Qdrant collection with appropriate schema

        Args:
            recreate: If True, delete existing collection and create new one
        """
        # Check if collection exists
        collections = self.client.get_collections().collections
        exists = any(c.name == self.collection_name for c in collections)

        if exists:
            if recreate:
                print(f"Deleting existing collection: {self.collection_name}")
                self.client.delete_collection(self.collection_name)
            else:
                print(f"Collection {self.collection_name} already exists")
                return

        # Create collection
        print(f"Creating collection: {self.collection_name}")
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=VectorParams(
                size=self.embedding_dim,
                distance=Distance.COSINE
            )
        )

        # Create payload indexes for efficient filtering
        self._create_indexes()

        print(f"Collection {self.collection_name} created successfully")

    def _create_indexes(self):
        """Create payload indexes for metadata fields"""
        index_fields = [
            ("metadata.script_language", PayloadSchemaType.KEYWORD),
            ("metadata.script_name", PayloadSchemaType.KEYWORD),
            ("chunk_type", PayloadSchemaType.KEYWORD),
            ("metadata.function_name", PayloadSchemaType.KEYWORD),
            ("metadata.last_modified_date", PayloadSchemaType.DATETIME),
        ]

        for field_name, field_type in index_fields:
            try:
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=field_type
                )
                print(f"  Created index on: {field_name}")
            except Exception as e:
                print(f"  Warning: Could not create index on {field_name}: {e}")

    def upsert_chunks(self, chunks: List[Dict[str, Any]], embeddings: List[List[float]]):
        """
        Insert or update chunks in Qdrant

        Args:
            chunks: List of chunk dictionaries with 'chunk_id', 'chunk_type', 'content', 'metadata'
            embeddings: List of embedding vectors corresponding to chunks
        """
        if len(chunks) != len(embeddings):
            raise ValueError(f"Chunks ({len(chunks)}) and embeddings ({len(embeddings)}) count mismatch")

        points = []
        for chunk, embedding in zip(chunks, embeddings):
            if not embedding:  # Skip if embedding failed
                continue

            point = PointStruct(
                id=chunk.get("chunk_id", str(uuid.uuid4())),
                vector=embedding,
                payload={
                    "chunk_id": chunk["chunk_id"],
                    "chunk_type": chunk["chunk_type"],
                    "content": chunk["content"],
                    "metadata": chunk["metadata"]
                }
            )
            points.append(point)

        # Batch upsert
        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i:i + batch_size]
            self.client.upsert(
                collection_name=self.collection_name,
                points=batch
            )
            print(f"Upserted batch {i // batch_size + 1}/{(len(points) + batch_size - 1) // batch_size}")

        print(f"Successfully upserted {len(points)} chunks")

    def search(
        self,
        query_vector: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        score_threshold: Optional[float] = None
    ) -> List[SearchResult]:
        """
        Perform vector similarity search

        Args:
            query_vector: Query embedding vector
            limit: Maximum number of results to return
            filters: Optional metadata filters (e.g., {"language": "python", "script_name": "backup.py"})
            score_threshold: Minimum similarity score (0-1)

        Returns:
            List of SearchResult objects
        """
        # Build filter
        query_filter = self._build_filter(filters) if filters else None

        # Execute search
        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=limit,
            query_filter=query_filter,
            score_threshold=score_threshold
        )

        # Convert to SearchResult objects
        search_results = []
        for hit in results:
            search_results.append(SearchResult(
                chunk_id=hit.payload["chunk_id"],
                score=hit.score,
                content=hit.payload["content"],
                metadata=hit.payload["metadata"],
                chunk_type=hit.payload["chunk_type"]
            ))

        return search_results

    def _build_filter(self, filters: Dict[str, Any]) -> Filter:
        """
        Build Qdrant filter from dictionary

        Examples:
            {"language": "python"} -> Filter by script_language
            {"script_name": "backup.py"} -> Filter by exact script name
            {"chunk_type": "function"} -> Filter by chunk type
        """
        conditions = []

        # Map user-friendly keys to actual payload paths
        key_mapping = {
            "language": "metadata.script_language",
            "script_name": "metadata.script_name",
            "function_name": "metadata.function_name",
            "chunk_type": "chunk_type",
            "script_path": "metadata.script_path",
        }

        for key, value in filters.items():
            field_name = key_mapping.get(key, f"metadata.{key}")

            if isinstance(value, list):
                # OR condition for multiple values
                for v in value:
                    conditions.append(
                        FieldCondition(
                            key=field_name,
                            match=MatchValue(value=v)
                        )
                    )
            else:
                conditions.append(
                    FieldCondition(
                        key=field_name,
                        match=MatchValue(value=value)
                    )
                )

        return Filter(must=conditions) if conditions else None

    def hybrid_search(
        self,
        dense_vector: List[float],
        sparse_keywords: List[str],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """
        Perform hybrid search combining dense vectors and keyword matching

        Args:
            dense_vector: Dense embedding vector
            sparse_keywords: Keywords for sparse retrieval
            limit: Number of results
            filters: Metadata filters

        Returns:
            List of SearchResult objects
        """
        # For now, implement as dense search + keyword filter
        # TODO: Implement true sparse vector search when needed

        # Add keywords to content filter
        if filters is None:
            filters = {}

        # Perform dense search
        results = self.search(
            query_vector=dense_vector,
            limit=limit,
            filters=filters
        )

        # Post-filter by keywords (simple keyword matching)
        if sparse_keywords:
            filtered_results = []
            for result in results:
                content_lower = result.content.lower()
                if any(kw.lower() in content_lower for kw in sparse_keywords):
                    filtered_results.append(result)
            return filtered_results[:limit]

        return results

    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the collection"""
        info = self.client.get_collection(self.collection_name)
        return {
            "total_points": info.points_count,
            "vector_dimension": self.embedding_dim,
            "indexed_fields": [
                "metadata.script_language",
                "metadata.script_name",
                "chunk_type",
                "metadata.function_name"
            ]
        }

    def delete_by_script(self, script_path: str):
        """Delete all chunks belonging to a specific script"""
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="metadata.script_path",
                        match=MatchValue(value=script_path)
                    )
                ]
            )
        )
        print(f"Deleted all chunks for script: {script_path}")

    def update_chunk(self, chunk_id: str, updated_content: str, updated_embedding: List[float]):
        """Update a specific chunk's content and embedding"""
        # Retrieve existing point
        results = self.client.retrieve(
            collection_name=self.collection_name,
            ids=[chunk_id]
        )

        if not results:
            print(f"Chunk {chunk_id} not found")
            return

        existing = results[0]
        updated_payload = existing.payload.copy()
        updated_payload["content"] = updated_content

        # Upsert updated point
        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                PointStruct(
                    id=chunk_id,
                    vector=updated_embedding,
                    payload=updated_payload
                )
            ]
        )
        print(f"Updated chunk: {chunk_id}")


# Example usage
if __name__ == "__main__":
    # Initialize manager
    manager = QdrantManager(
        collection_name="test_legacy_code",
        qdrant_path="./test_qdrant_data"
    )

    # Create collection
    manager.create_collection(recreate=True)

    # Mock data
    chunks = [
        {
            "chunk_id": "chunk_1",
            "chunk_type": "function",
            "content": "def rotate_logs(log_dir: str): ...",
            "metadata": {
                "script_path": "/opt/scripts/log_rotator.py",
                "script_name": "log_rotator.py",
                "script_language": "python",
                "function_name": "rotate_logs"
            }
        }
    ]

    # Mock embeddings (normally from Portkey)
    embeddings = [[0.1] * 3072]  # Dummy embedding

    # Upsert
    manager.upsert_chunks(chunks, embeddings)

    # Search
    results = manager.search(
        query_vector=[0.1] * 3072,
        limit=5,
        filters={"language": "python"}
    )

    print(f"Found {len(results)} results")
    for r in results:
        print(f"  - {r.metadata['function_name']} (score: {r.score:.4f})")

    # Stats
    stats = manager.get_collection_stats()
    print(f"Collection stats: {stats}")
