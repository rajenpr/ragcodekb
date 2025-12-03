# Legacy Codebase RAG System - Architecture Design
**AI-Driven Script Discovery & Root Cause Analysis Platform**

## Executive Summary

This document outlines a production-ready RAG architecture for understanding, querying, and troubleshooting heterogeneous legacy codebases (Perl, Python, Bash). The design prioritizes **code-aware chunking**, **dependency graph integration**, and **multi-modal retrieval** using open-source infrastructure.

---

## 1. System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         User Query Layer                             │
│  "Script for nightly log rotation" | "Why did cron job X fail?"     │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Query Orchestrator (LangChain/LlamaIndex)         │
│  - Query Rewriting  - Hybrid Search Strategy  - Multi-hop Reasoning │
└────────────┬────────────────────────────────────────────────────────┘
             │
             ├──────────────┬──────────────────┬───────────────────────┐
             ▼              ▼                  ▼                       ▼
    ┌─────────────┐  ┌──────────────┐  ┌─────────────────┐  ┌─────────────────┐
    │   Vector    │  │  Metadata    │  │  Dependency     │  │   Full-Text    │
    │  Retrieval  │  │  Filtering   │  │  Graph Neo4j    │  │  Search (Typesense)│
    │  (Qdrant)   │  │  (Qdrant)    │  │  (Community Ed.)│  │  (Optional)    │
    └─────────────┘  └──────────────┘  └─────────────────┘  └─────────────────┘
             │              │                  │                       │
             └──────────────┴──────────────────┴───────────────────────┘
                                    ▼
                        ┌───────────────────────────┐
                        │   Context Aggregator      │
                        │  - Deduplication          │
                        │  - Relevance Ranking      │
                        │  - Dependency Expansion   │
                        └────────────┬──────────────┘
                                     ▼
                        ┌───────────────────────────┐
                        │   LLM Generation Layer    │
                        │  Portkey API Gateway      │
                        │  - claude-opus-4-1 (RCA)  │
                        │  - claude-sonnet-4-5 (Discovery)│
                        └───────────────────────────┘
```

---

## 2. Data Ingestion & Chunking Strategy

### 2.1 Multi-Language Code Parsing

**Tooling:**
- **Python**: `tree-sitter` (universal AST parser) or `ast` module
- **Perl**: `PPI` (Perl Parsing Interface) or `tree-sitter-perl`
- **Bash**: `tree-sitter-bash` or `bashlex`

**Why tree-sitter?**
- Unified AST representation across languages
- Resilient to syntax errors (critical for legacy code)
- Incremental parsing for updates

### 2.2 Chunking Strategy (Hierarchical + Semantic)

```python
# Pseudo-code for chunking logic

class CodeChunker:
    def chunk_file(self, file_path, language):
        """
        Returns a list of chunks with overlapping context
        """
        ast_tree = parse_with_tree_sitter(file_path, language)
        chunks = []

        # Level 1: File-level summary chunk
        chunks.append({
            "type": "file_summary",
            "content": extract_file_header_comments(ast_tree),
            "metadata": {
                "path": file_path,
                "language": language,
                "total_functions": count_functions(ast_tree),
                "imports": extract_imports(ast_tree),
                "global_variables": extract_globals(ast_tree)
            }
        })

        # Level 2: Function/Subroutine-level chunks
        for function in extract_functions(ast_tree):
            chunks.append({
                "type": "function",
                "content": self._enrich_function_chunk(function, ast_tree),
                "metadata": {
                    "path": file_path,
                    "language": language,
                    "function_name": function.name,
                    "signature": function.signature,
                    "line_range": (function.start_line, function.end_line),
                    "calls_to": extract_function_calls(function),
                    "called_by": [],  # Populated during graph construction
                    "local_imports": extract_local_imports(function)
                }
            })

        # Level 3: Cross-script dependency chunks
        chunks.extend(self._create_dependency_chunks(file_path, ast_tree))

        return chunks

    def _enrich_function_chunk(self, function, ast_tree):
        """
        Add context to function chunk
        """
        return f"""
File: {function.file_path}
Function: {function.signature}
Dependencies: {', '.join(function.imports)}

{function.docstring or '# No documentation'}

{function.body}

Called by: [To be resolved via graph]
Calls: {', '.join(function.calls_to)}
"""
```

### 2.3 Dependency Extraction

**Critical for RCA: Build a bi-directional dependency graph**

```python
class DependencyExtractor:
    def extract_dependencies(self, file_path, ast_tree, language):
        dependencies = {
            "imports": [],
            "subprocess_calls": [],
            "file_operations": [],
            "env_variables": []
        }

        if language == "python":
            dependencies["imports"] = extract_python_imports(ast_tree)
        elif language == "perl":
            dependencies["imports"] = extract_perl_use_require(ast_tree)
        elif language == "bash":
            # Extract sourced scripts, calls to other scripts
            dependencies["subprocess_calls"] = extract_bash_calls(ast_tree)
            dependencies["env_variables"] = extract_env_vars(ast_tree)

        # Resolve relative paths to absolute paths
        dependencies = self._resolve_paths(dependencies, file_path)

        return dependencies
```

**Example Dependency Graph Entry (Neo4j Cypher):**
```cypher
CREATE (s:Script {
  path: "/opt/scripts/log_rotator.py",
  language: "python",
  last_modified: "2024-11-15"
})

CREATE (f:Function {
  name: "compress_logs",
  signature: "compress_logs(log_dir: str, retention_days: int)",
  file: "/opt/scripts/log_rotator.py",
  line_range: "45-78"
})

CREATE (dep:Script {path: "/usr/local/bin/cleanup.sh"})

CREATE (s)-[:CALLS]->(dep)
CREATE (s)-[:CONTAINS]->(f)
```

### 2.4 Chunking Best Practices

| Strategy | Use Case | Chunk Size | Overlap |
|----------|----------|------------|---------|
| **File Summary** | Script discovery queries | 500-1000 chars | N/A |
| **Function-level** | RCA, code understanding | Full function + 50 lines context | 10% |
| **Dependency snippets** | Tracing execution flow | 200-400 chars | 20% |
| **Cross-file call chains** | Multi-hop reasoning | Variable (3-5 hop chains) | N/A |

---

## 3. Vector Database: Qdrant (Recommended)

### 3.1 Why Qdrant?

| Criteria | Qdrant | Weaviate | ChromaDB | Milvus |
|----------|--------|----------|----------|--------|
| **Metadata Filtering** | ✅ Excellent (HNSW + payload index) | ✅ Good | ⚠️ Basic | ✅ Good |
| **Self-Hosting Ease** | ✅ Single binary, Docker | ⚠️ Heavier (requires K8s for HA) | ✅ Simplest | ❌ Complex (distributed) |
| **Payload Indexing** | ✅ Native JSON indexing | ⚠️ Limited | ❌ Basic | ⚠️ Limited |
| **Hybrid Search** | ✅ Sparse + Dense vectors | ✅ Native | ❌ No | ⚠️ Via plugin |
| **Query Performance** | ✅ <50ms @ 1M vectors | ✅ Good | ⚠️ Slower at scale | ✅ Excellent (sharded) |
| **Production Readiness** | ✅ Battle-tested | ✅ Yes | ⚠️ Early stage | ✅ Yes |

**Decision: Qdrant** for production due to:
- Superior metadata filtering (critical for `language`, `dependency_list` queries)
- Hybrid search support (combine semantic + keyword)
- Excellent Python SDK and REST API
- Lightweight footprint (runs on <4GB RAM for 100K chunks)

### 3.2 Qdrant Collection Schema

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PayloadSchemaType

client = QdrantClient(path="./qdrant_data")  # Local mode

client.create_collection(
    collection_name="legacy_code_chunks",
    vectors_config=VectorParams(
        size=3072,  # text-embed-3-lg dimensions
        distance=Distance.COSINE
    ),
    # Enable sparse vectors for hybrid search
    sparse_vectors_config={
        "text": SparseVectorParams()
    }
)

# Create payload indexes for fast filtering
client.create_payload_index(
    collection_name="legacy_code_chunks",
    field_name="metadata.language",
    field_schema=PayloadSchemaType.KEYWORD
)

client.create_payload_index(
    collection_name="legacy_code_chunks",
    field_name="metadata.script_type",
    field_schema=PayloadSchemaType.KEYWORD
)

client.create_payload_index(
    collection_name="legacy_code_chunks",
    field_name="metadata.last_modified",
    field_schema=PayloadSchemaType.DATETIME
)
```

---

## 4. Indexing & Metadata Schema

### 4.1 Metadata Schema (Qdrant Payload)

```json
{
  "chunk_id": "uuid-v4",
  "chunk_type": "function | file_summary | dependency | cross_file_call",
  "content": "Actual code snippet with enrichment",
  "metadata": {
    "script_path": "/opt/scripts/log_rotator.py",
    "script_name": "log_rotator.py",
    "script_language": "python | perl | bash",
    "function_name": "compress_logs",
    "function_signature": "compress_logs(log_dir: str, retention_days: int) -> bool",
    "line_range": [45, 78],
    "dependency_list": [
      "/usr/local/bin/cleanup.sh",
      "/opt/scripts/utils/archiver.py"
    ],
    "calls_to": ["cleanup.sh::purge_old_files", "archiver.compress_tar"],
    "called_by": ["cron_job_nightly", "manual_trigger.sh"],
    "imports": ["os", "subprocess", "logging"],
    "env_variables_used": ["LOG_DIR", "RETENTION_DAYS"],
    "last_modified_date": "2024-11-15T08:30:00Z",
    "author": "ops-team",
    "execution_context": "cron | manual | api_trigger",
    "error_keywords": ["exception", "failed", "retry"],
    "tags": ["logging", "archival", "cleanup"]
  },
  "vector": [0.123, -0.456, ...],  # Dense embedding
  "sparse_vector": {"indices": [12, 45, 67], "values": [0.8, 0.6, 0.4]}  # BM25-like
}
```

### 4.2 Graph Database Schema (Neo4j Community Edition)

**Purpose:** Store execution flow and dependency relationships that vectors can't capture.

```cypher
// Node Types
(Script {path, language, last_modified, cron_schedule})
(Function {name, signature, file, line_range})
(Variable {name, scope, type})
(EnvVar {name, default_value})

// Relationship Types
(Script)-[:CALLS {method: "subprocess | import | source"}]->(Script)
(Function)-[:INVOKES]->(Function)
(Script)-[:TRIGGERED_BY {schedule, trigger_type}]->(CronJob)
(Function)-[:USES]->(EnvVar)
(Script)-[:READS|WRITES]->(File {path})
```

**Why Neo4j + Qdrant?**
- **Qdrant**: Semantic similarity search ("find log rotation scripts")
- **Neo4j**: Traversal queries ("What's the full execution path when cron job X fails?")

---

## 5. Optimal LLM & Embedding Model Selection

### 5.1 Embedding Model: **text-embed-3-lg**

**Comparison:**

| Model | Dimensions | Code Performance | Cost (per 1M tokens) | Portkey String |
|-------|------------|------------------|----------------------|----------------|
| **text-embed-3-lg** | 3072 | ✅ Excellent for code | ~$0.13 | `@azure-openai-eus-global/text-embedding-3-large-std` |
| text-embed-3-sm | 1536 | ⚠️ Good | ~$0.02 | `@azure-openai-eus-global/text-embedding-3-small-std` |
| titan-embed-v2 | 1024 | ⚠️ Weaker for code | ~$0.02 | `@bedrock-global/amazon.titan-embed-text-v2` |

**Decision:** **text-embed-3-lg**
- Superior code comprehension (trained on GitHub Copilot data)
- Higher dimensionality = better separation for similar code patterns
- Handles multi-language technical tokens better

### 5.2 LLM Model Selection Strategy

**Tiered Approach:**

| Use Case | Model | Justification | Portkey String |
|----------|-------|---------------|----------------|
| **Complex RCA (multi-hop)** | **claude-opus-4-1** | 200K context, best reasoning, worth the cost for critical debugging | `@bedrock-global/us.anthropic.claude-opus-4-1-20250805-v1:0` |
| **Script Discovery** | **claude-sonnet-4-5** | Fast, cost-effective, excellent code understanding | `@bedrock-global/us.anthropic.claude-sonnet-4-5-20250929-v1:0` |
| **Batch Analysis** | **claude-haiku-4-5** | Bulk script summarization, metadata extraction | `@bedrock-global/us.anthropic.claude-haiku-4-5-20251001-v1:0` |
| **Fallback/A-B Testing** | **gpt-4o** | Alternative for cost comparison | `@azure-openai-eus-global/gpt-4o-dzs` |

**Routing Logic:**
```python
def select_llm(query_type, context_size):
    if query_type == "rca" and context_size > 50_000:
        return "claude-opus-4-1"
    elif query_type == "discovery":
        return "claude-sonnet-4-5"
    elif query_type == "batch_summarization":
        return "claude-haiku-4-5"
    else:
        return "claude-sonnet-4-5"  # Default
```

---

## 6. Retrieval & Query Pipeline

### 6.1 Hybrid Retrieval Strategy

```python
class HybridRetriever:
    def retrieve(self, query: str, filters: dict = None):
        # Step 1: Dense vector search (semantic)
        dense_results = self.qdrant_client.search(
            collection_name="legacy_code_chunks",
            query_vector=self.embed(query),
            query_filter=self._build_filter(filters),
            limit=20
        )

        # Step 2: Sparse vector search (keyword/BM25)
        sparse_results = self.qdrant_client.search(
            collection_name="legacy_code_chunks",
            query_vector=self.bm25_encode(query),
            using="text",  # Sparse vector field
            limit=20
        )

        # Step 3: Graph-based expansion (if RCA query)
        if self._is_rca_query(query):
            graph_results = self.neo4j_expand_dependencies(
                initial_scripts=[r.payload["metadata"]["script_path"]
                                for r in dense_results[:5]]
            )
        else:
            graph_results = []

        # Step 4: Reciprocal Rank Fusion
        combined = self._rrf_merge([dense_results, sparse_results, graph_results])

        return combined[:10]  # Top 10 for LLM context

    def _is_rca_query(self, query: str) -> bool:
        rca_keywords = ["failed", "error", "why", "cause", "trace", "debug"]
        return any(kw in query.lower() for kw in rca_keywords)
```

### 6.2 Query Examples

**1. Script Discovery:**
```
Query: "Script for nightly log rotation and archiving"

Retrieval Flow:
1. Dense vector search → Returns log_rotator.py, archive_logs.sh
2. Metadata filter → script_type="cron", tags="logging"
3. LLM (claude-sonnet-4-5) → Summarizes top 3 scripts with usage examples
```

**2. Root Cause Analysis:**
```
Query: "Why did the nightly backup job fail on 2024-11-20?"

Retrieval Flow:
1. Dense search → backup_runner.py, backup.sh
2. Graph traversal → Find all scripts in execution chain:
   cron → backup_runner.py → backup.sh → compress.pl → s3_upload.py
3. Metadata filter → last_modified near "2024-11-20", error_keywords
4. LLM (claude-opus-4-1) → Analyzes 5-hop dependency chain, identifies
   s3_upload.py changed on 2024-11-19 with missing ENV var AWS_REGION
```

---

## 7. Implementation Roadmap

### Phase 1: Foundation (Week 1-2)
1. **Setup Infrastructure**
   - [ ] Deploy Qdrant (Docker: `docker run -p 6333:6333 qdrant/qdrant`)
   - [ ] Deploy Neo4j Community (Docker: `docker run -p 7474:7474 -p 7687:7687 neo4j`)
   - [ ] Setup Portkey API credentials

2. **Data Ingestion Pipeline**
   - [ ] Implement `tree-sitter` parsers for Python/Perl/Bash
   - [ ] Build `CodeChunker` and `DependencyExtractor` classes
   - [ ] Create Qdrant collection with metadata schema

### Phase 2: Core RAG (Week 3-4)
3. **Embedding & Indexing**
   - [ ] Batch embed all chunks using `text-embed-3-lg` via Portkey
   - [ ] Upsert to Qdrant with payload indexes
   - [ ] Build Neo4j dependency graph via Cypher queries

4. **Retrieval Pipeline**
   - [ ] Implement `HybridRetriever` with RRF
   - [ ] Add metadata filtering logic
   - [ ] Integrate Neo4j graph expansion for RCA queries

### Phase 3: LLM Integration (Week 5)
5. **Query Orchestration**
   - [ ] Use LangChain/LlamaIndex for multi-step reasoning
   - [ ] Implement LLM routing logic (claude-opus vs sonnet)
   - [ ] Add prompt templates for discovery vs RCA

6. **Evaluation & Tuning**
   - [ ] Create test set of 50 queries (25 discovery, 25 RCA)
   - [ ] Measure retrieval precision@10, LLM accuracy
   - [ ] A/B test claude-opus-4-1 vs gpt-4o for RCA

### Phase 4: Production (Week 6)
7. **API & UI**
   - [ ] FastAPI backend with `/search` and `/rca` endpoints
   - [ ] Simple Streamlit UI for demo
   - [ ] Add caching layer (Redis) for repeated queries

8. **Monitoring**
   - [ ] Track Portkey usage/costs per model
   - [ ] Log retrieval latencies (target <200ms)
   - [ ] Alert on indexing failures

---

## 8. Cost & Performance Estimates

### 8.1 One-Time Indexing Cost (10,000 scripts)

**Assumptions:**
- Avg script size: 300 lines → ~5 chunks/script → 50,000 chunks
- Avg chunk size: 500 tokens

| Component | Volume | Cost |
|-----------|--------|------|
| Embedding (text-embed-3-lg) | 50K chunks × 500 tokens = 25M tokens | $3.25 |
| Metadata extraction (claude-haiku-4-5) | 10K scripts × 2K tokens = 20M tokens | ~$1.00 |
| **Total Indexing Cost** | | **~$4.25** |

### 8.2 Query Cost (Monthly at 1000 queries/day)

| Component | Per Query | Monthly (30K queries) |
|-----------|-----------|------------------------|
| Embedding (query) | 50 tokens × $0.13/1M = $0.0000065 | $0.20 |
| LLM (claude-sonnet-4-5) | 10K tokens × $3/1M = $0.03 | $900 |
| **Total Monthly** | | **~$900** |

**Cost Optimization:**
- Use `claude-haiku-4-5` for 70% of queries → **$300/month**
- Cache common queries (Redis) → **-30% = $210/month**

### 8.3 Performance Targets

| Metric | Target | Infrastructure |
|--------|--------|----------------|
| Retrieval latency | <100ms | Qdrant (HNSW index) |
| Graph traversal | <50ms | Neo4j (indexed relationships) |
| LLM response | <3s | Portkey (low latency routing) |
| **End-to-end latency** | **<4s** | |

---

## 9. Open-Source Stack Summary

| Component | Tool | License | Why |
|-----------|------|---------|-----|
| **Vector DB** | Qdrant | Apache 2.0 | Best metadata filtering, hybrid search |
| **Graph DB** | Neo4j Community | GPLv3 | Industry standard for dependency graphs |
| **AST Parser** | tree-sitter | MIT | Universal, error-tolerant parsing |
| **Orchestration** | LangChain | MIT | Mature RAG framework |
| **Full-text (Optional)** | Typesense | GPLv3 | Fast keyword search fallback |
| **Caching** | Redis | BSD | Query result caching |
| **API Framework** | FastAPI | MIT | Production-ready Python API |

**Total Infrastructure Cost:** $0 (all open-source, self-hosted)

---

## 10. Advanced Features (Future Enhancements)

1. **Incremental Updates**
   - Git hooks to re-index only changed files
   - Delta embeddings to update Qdrant

2. **Execution Tracing**
   - Integrate with observability tools (Grafana, Prometheus)
   - Map runtime errors to code chunks

3. **Auto-Documentation**
   - Use LLM to generate missing docstrings
   - Update metadata with inferred purposes

4. **Security Analysis**
   - Detect hardcoded secrets in chunks
   - Flag insecure patterns (SQL injection, etc.)

---

## 11. Portkey Integration Example

```python
import os
from portkey_ai import Portkey

# Initialize Portkey client
portkey = Portkey(
    api_key=os.environ["PORTKEY_API_KEY"],
)

# Embedding function
def embed_text(text: str) -> list[float]:
    response = portkey.embeddings.create(
        model="@azure-openai-eus-global/text-embedding-3-large-std",
        input=text
    )
    return response.data[0].embedding

# LLM query function
def query_llm(prompt: str, model: str = "claude-sonnet-4-5"):
    model_map = {
        "claude-opus-4-1": "@bedrock-global/us.anthropic.claude-opus-4-1-20250805-v1:0",
        "claude-sonnet-4-5": "@bedrock-global/us.anthropic.claude-sonnet-4-5-20250929-v1:0",
        "claude-haiku-4-5": "@bedrock-global/us.anthropic.claude-haiku-4-5-20251001-v1:0",
        "gpt-4o": "@azure-openai-eus-global/gpt-4o-dzs"
    }

    response = portkey.chat.completions.create(
        model=model_map[model],
        messages=[{"role": "user", "content": prompt}],
        max_tokens=4000
    )

    return response.choices[0].message.content
```

---

## 12. Success Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Script Discovery Accuracy** | >90% | Manual eval of top-3 results |
| **RCA Correctness** | >85% | Compare to known root causes |
| **Query Latency (p95)** | <5s | APM monitoring |
| **False Positive Rate** | <10% | User feedback loop |
| **Cost per Query** | <$0.05 | Portkey analytics |

---

## Conclusion

This RAG architecture is purpose-built for the unique challenges of legacy, multi-language codebases:

✅ **Code-aware chunking** with AST parsing handles Perl/Python/Bash semantics
✅ **Dependency graph (Neo4j)** + **vector search (Qdrant)** = Complete RCA capability
✅ **Hybrid retrieval** balances semantic understanding with keyword precision
✅ **Tiered LLM strategy** optimizes cost (haiku for discovery, opus for complex RCA)
✅ **100% open-source infrastructure** with <$1000/month operational cost

**Next Steps:**
1. Validate with 10-script prototype (Week 1)
2. Benchmark retrieval quality vs baseline keyword search
3. Iterate on chunk overlap and metadata schema based on real queries
