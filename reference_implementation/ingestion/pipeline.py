"""
End-to-End Ingestion Pipeline
Orchestrates code chunking, embedding, and indexing
"""

import sys
from pathlib import Path
from typing import List, Optional
import time
sys.path.append('..')

from ingestion.code_chunker import CodeChunker, CodeChunk, Language
from retrieval.portkey_client import PortkeyClient
from retrieval.qdrant_manager import QdrantManager
from config.models import EmbeddingModel


class IngestionPipeline:
    """
    Complete pipeline for ingesting legacy codebases into RAG system
    """

    def __init__(
        self,
        qdrant_manager: QdrantManager,
        portkey_client: PortkeyClient,
        embedding_model: EmbeddingModel = EmbeddingModel.TEXT_EMBED_3_LG
    ):
        """
        Initialize pipeline

        Args:
            qdrant_manager: Configured QdrantManager instance
            portkey_client: Configured PortkeyClient instance
            embedding_model: Embedding model to use
        """
        self.qdrant = qdrant_manager
        self.portkey = portkey_client
        self.chunker = CodeChunker(overlap_lines=5)
        self.embedding_model = embedding_model

    def ingest_directory(
        self,
        directory_path: Path,
        recursive: bool = True,
        file_extensions: Optional[List[str]] = None
    ):
        """
        Ingest all code files from a directory

        Args:
            directory_path: Path to directory containing scripts
            recursive: Whether to search subdirectories
            file_extensions: List of file extensions to process (e.g., ['.py', '.pl', '.sh'])
                           If None, processes all supported languages
        """
        if file_extensions is None:
            file_extensions = ['.py', '.pl', '.pm', '.sh', '.bash']

        # Find all matching files
        if recursive:
            files = []
            for ext in file_extensions:
                files.extend(directory_path.rglob(f"*{ext}"))
        else:
            files = []
            for ext in file_extensions:
                files.extend(directory_path.glob(f"*{ext}"))

        print(f"Found {len(files)} files to process")

        if not files:
            print("No files found. Check directory path and extensions.")
            return

        # Process files
        self.ingest_files(files)

    def ingest_files(self, file_paths: List[Path]):
        """
        Ingest specific files

        Args:
            file_paths: List of file paths to process
        """
        total_chunks = 0
        start_time = time.time()

        # Step 1: Chunk all files
        print("\n=== Step 1: Chunking Files ===")
        all_chunks = []
        for i, file_path in enumerate(file_paths, 1):
            print(f"[{i}/{len(file_paths)}] Chunking: {file_path.name}")
            try:
                chunks = self.chunker.chunk_file(file_path)
                all_chunks.extend(chunks)
                print(f"  -> Generated {len(chunks)} chunks")
            except Exception as e:
                print(f"  -> Error: {e}")

        total_chunks = len(all_chunks)
        print(f"\nTotal chunks generated: {total_chunks}")

        if total_chunks == 0:
            print("No chunks to process. Exiting.")
            return

        # Step 2: Generate embeddings
        print("\n=== Step 2: Generating Embeddings ===")
        chunk_texts = [chunk.content for chunk in all_chunks]

        embeddings = self.portkey.embed_batch(
            texts=chunk_texts,
            model=self.embedding_model,
            batch_size=100
        )

        # Step 3: Upsert to Qdrant
        print("\n=== Step 3: Upserting to Qdrant ===")
        chunk_dicts = [chunk.to_dict() for chunk in all_chunks]

        self.qdrant.upsert_chunks(
            chunks=chunk_dicts,
            embeddings=embeddings
        )

        # Summary
        elapsed = time.time() - start_time
        print(f"\n=== Ingestion Complete ===")
        print(f"Files processed: {len(file_paths)}")
        print(f"Total chunks: {total_chunks}")
        print(f"Time elapsed: {elapsed:.2f} seconds")
        print(f"Average: {elapsed / len(file_paths):.2f} sec/file")

    def ingest_single_file(self, file_path: Path):
        """
        Ingest a single file (useful for incremental updates)

        Args:
            file_path: Path to file to ingest
        """
        print(f"Ingesting: {file_path}")

        # Check if file already exists in DB and delete
        try:
            self.qdrant.delete_by_script(str(file_path))
            print(f"  Deleted existing chunks for {file_path}")
        except Exception as e:
            print(f"  No existing chunks to delete: {e}")

        # Process file
        self.ingest_files([file_path])

    def incremental_update(
        self,
        directory_path: Path,
        modified_since: Optional[float] = None
    ):
        """
        Incrementally update index with only modified files

        Args:
            directory_path: Directory to scan
            modified_since: Unix timestamp - only process files modified after this time
                          If None, processes all files
        """
        # Find all script files
        all_files = []
        for ext in ['.py', '.pl', '.pm', '.sh', '.bash']:
            all_files.extend(directory_path.rglob(f"*{ext}"))

        # Filter by modification time
        if modified_since:
            modified_files = [
                f for f in all_files
                if f.stat().st_mtime > modified_since
            ]
            print(f"Found {len(modified_files)} modified files (out of {len(all_files)} total)")
        else:
            modified_files = all_files
            print(f"Processing all {len(all_files)} files")

        if not modified_files:
            print("No files to update")
            return

        # Ingest modified files
        for file_path in modified_files:
            self.ingest_single_file(file_path)

    def get_stats(self) -> dict:
        """Get statistics about indexed codebase"""
        qdrant_stats = self.qdrant.get_collection_stats()

        # Count by language
        # (This would require scanning all points - simplified for now)

        return {
            "total_chunks": qdrant_stats["total_points"],
            "vector_dimension": qdrant_stats["vector_dimension"],
            "embedding_model": self.embedding_model.value,
        }


# Example usage / CLI
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Ingest legacy codebase into RAG system")
    parser.add_argument("directory", type=str, help="Directory containing scripts")
    parser.add_argument("--qdrant-url", type=str, help="Qdrant server URL (optional, uses local if not provided)")
    parser.add_argument("--qdrant-path", type=str, default="./qdrant_data", help="Local Qdrant storage path")
    parser.add_argument("--collection", type=str, default="legacy_code_chunks", help="Qdrant collection name")
    parser.add_argument("--recreate", action="store_true", help="Recreate collection (deletes existing data)")
    parser.add_argument("--recursive", action="store_true", default=True, help="Recursively search subdirectories")

    args = parser.parse_args()

    # Initialize components
    print("=== Initializing RAG Ingestion Pipeline ===")

    portkey_client = PortkeyClient()
    print("✓ Portkey client initialized")

    qdrant_manager = QdrantManager(
        collection_name=args.collection,
        qdrant_url=args.qdrant_url,
        qdrant_path=args.qdrant_path,
        embedding_dim=3072  # text-embed-3-lg
    )
    print("✓ Qdrant manager initialized")

    # Create collection if needed
    qdrant_manager.create_collection(recreate=args.recreate)
    print("✓ Collection ready")

    # Initialize pipeline
    pipeline = IngestionPipeline(
        qdrant_manager=qdrant_manager,
        portkey_client=portkey_client,
        embedding_model=EmbeddingModel.TEXT_EMBED_3_LG
    )

    # Ingest directory
    directory = Path(args.directory)
    if not directory.exists():
        print(f"Error: Directory {directory} does not exist")
        exit(1)

    pipeline.ingest_directory(
        directory_path=directory,
        recursive=args.recursive
    )

    # Show stats
    stats = pipeline.get_stats()
    print(f"\n=== Final Statistics ===")
    print(f"Total chunks indexed: {stats['total_chunks']}")
    print(f"Embedding model: {stats['embedding_model']}")
    print(f"Vector dimension: {stats['vector_dimension']}")
