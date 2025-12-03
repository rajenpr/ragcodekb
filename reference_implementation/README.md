# Legacy Code RAG System - Reference Implementation

This is a production-ready implementation of the RAG architecture designed for querying and troubleshooting heterogeneous legacy codebases (Python, Perl, Bash).

## 🎯 Features

- **Script Discovery**: Find the right script for any use case using natural language queries
- **Root Cause Analysis (RCA)**: Trace execution flows and dependencies to debug issues
- **Multi-Language Support**: Python, Perl, and Bash script analysis
- **Dependency Tracking**: Understand inter-script relationships
- **Production-Ready**: FastAPI server, VM deployment, systemd services, health checks

## 🏗️ Architecture

```
User Query → FastAPI API → RAG Engine → Qdrant (Vector Search)
                                      ↓
                                  Portkey API (LLM + Embeddings)
                                      ↓
                                  Generated Answer + Sources
```

**Key Components:**
- **Qdrant**: Vector database for semantic search (installed natively on VM)
- **Portkey**: Unified API gateway for Claude/GPT models and embeddings
- **Neo4j** (Optional): Graph database for dependency tracking
- **FastAPI**: REST API server (managed via systemd)

## 📋 Prerequisites

- Linux VM (Ubuntu 20.04+, Debian 11+, RHEL 8+, or Rocky Linux 8+)
- Python 3.10+
- Sudo/root access for installation
- Portkey API key (sign up at [Portkey](https://portkey.ai))

## 🚀 Quick Start

### Automated Installation (Recommended)

For production deployment, use the automated VM installation script:

```bash
# Download installation script
curl -O https://raw.githubusercontent.com/your-org/ragcodekb/main/vm_deployment/scripts/install_vm.sh
chmod +x install_vm.sh

# Run installation
sudo ./install_vm.sh
```

**This will automatically:**
- ✅ Install all system dependencies
- ✅ Install and configure Qdrant
- ✅ Set up the RAG application
- ✅ Create systemd services
- ✅ Configure Nginx (optional)

**See:** [VM Deployment Guide](../VM_DEPLOYMENT_GUIDE.md) for full details

---

### Manual Development Setup

For local development and testing:

#### 1. Install Qdrant

```bash
# Download and run Qdrant binary
wget https://github.com/qdrant/qdrant/releases/download/v1.7.4/qdrant-x86_64-unknown-linux-gnu.tar.gz
tar -xzf qdrant-x86_64-unknown-linux-gnu.tar.gz
./qdrant &
```

#### 2. Clone and Setup

```bash
# Navigate to reference implementation
cd reference_implementation

# Create virtual environment
python3.10 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

#### 3. Configure Environment

```bash
# Copy example environment file
cp .env.example .env

# Edit .env and add your Portkey API key
nano .env
```

**Required Configuration:**
```env
PORTKEY_API_KEY=your_actual_api_key_here
QDRANT_URL=http://localhost:6333
SCRIPTS_DIRECTORY=/path/to/your/legacy/scripts
```

#### 4. Ingest Your Codebase

```bash
# Run ingestion pipeline
python ingestion/pipeline.py /path/to/your/scripts \
  --qdrant-url http://localhost:6333 \
  --collection legacy_code_chunks \
  --recursive
```

**Example Output:**
```
=== Initializing RAG Ingestion Pipeline ===
✓ Portkey client initialized
✓ Qdrant manager initialized
✓ Collection ready

=== Step 1: Chunking Files ===
[1/150] Chunking: backup.py
  -> Generated 12 chunks
[2/150] Chunking: log_rotator.sh
  -> Generated 8 chunks
...

=== Final Statistics ===
Total chunks indexed: 1,847
Embedding model: text-embed-3-lg
Vector dimension: 3072
Time elapsed: 127.3 seconds
```

#### 5. Start API Server

```bash
# Development mode (run directly)
python api/server.py

# Production mode (with systemd service - see VM deployment guide)
sudo systemctl start rag-api
```

API will be available at: **http://localhost:8000**

Interactive docs: **http://localhost:8000/docs**

## 📖 Usage Examples

### Using the API

#### 1. Script Discovery

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Script for nightly log rotation and archiving",
    "top_k": 5,
    "query_type": "discovery"
  }'
```

**Response:**
```json
{
  "answer": "The primary script for log rotation is `log_rotator.py` located at `/opt/scripts/log_rotator.py`. It provides the following functionality:\n\n1. **compress_logs()** (line 45-78): Compresses logs older than retention period\n2. **archive_to_s3()** (line 80-95): Uploads archived logs to S3\n3. **cleanup_old_archives()** (line 97-110): Removes local archives after successful upload\n\nUsage:\n```bash\npython /opt/scripts/log_rotator.py --log-dir /var/log --retention-days 30\n```",
  "sources": [
    {
      "file": "/opt/scripts/log_rotator.py",
      "language": "python",
      "function": "compress_logs",
      "lines": "45-78",
      "relevance_score": 0.912
    }
  ],
  "metadata": {
    "query_type": "discovery",
    "chunks_retrieved": 5,
    "llm_model": "claude-sonnet-4-5"
  }
}
```

#### 2. Root Cause Analysis

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Why did the nightly backup job fail on 2024-11-20?",
    "top_k": 10,
    "filters": {"language": "bash"},
    "query_type": "rca"
  }'
```

**Response:**
```json
{
  "answer": "The backup failure on 2024-11-20 was caused by a missing environment variable in the updated `s3_upload.py` script...",
  "sources": [...],
  "metadata": {
    "query_type": "rca",
    "chunks_retrieved": 12,
    "llm_model": "claude-opus-4-1"
  }
}
```

#### 3. Simple Script Search

```bash
curl -X POST "http://localhost:8000/search" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "database backup and restore",
    "language": "bash",
    "top_k": 5
  }'
```

### Using Python Client

```python
from retrieval.rag_engine import RAGEngine
from retrieval.portkey_client import PortkeyClient
from retrieval.qdrant_manager import QdrantManager

# Initialize
portkey = PortkeyClient()
qdrant = QdrantManager(qdrant_url="http://localhost:6333")
engine = RAGEngine(qdrant, portkey)

# Query
result = engine.query(
    query_text="Script for rotating Nginx logs",
    top_k=5
)

print(result['answer'])
for source in result['sources']:
    print(f"  {source['file']}: {source['function']}")
```

## 🔧 Configuration

### LLM Model Selection

The system automatically selects the optimal LLM based on query type:

| Query Type | Default Model | Use Case |
|------------|---------------|----------|
| **RCA** (complex) | claude-opus-4-1 | Multi-hop reasoning, large context |
| **Discovery** | claude-sonnet-4-5 | Fast, accurate script finding |
| **Batch** | claude-haiku-4-5 | Cost-optimized bulk processing |

Override in `config/models.py` or via environment variables.

### Embedding Model

Default: **text-embed-3-lg** (3072 dimensions)

Change by setting:
```python
DEFAULT_EMBEDDING_MODEL=text-embed-3-sm  # For cost savings
```

### Metadata Filters

Available filters for queries:

```python
filters = {
    "language": "python",           # python, perl, bash
    "script_name": "backup.py",     # Exact filename
    "function_name": "compress",    # Function name
    "chunk_type": "function"        # file_summary, function, class
}
```

## 📊 Monitoring & Observability

### Health Check

```bash
curl http://localhost:8000/health
```

**Response:**
```json
{
  "status": "healthy",
  "qdrant_connected": true,
  "portkey_configured": true,
  "total_chunks": 1847
}
```

### Statistics

```bash
curl http://localhost:8000/stats
```

**Response:**
```json
{
  "total_chunks": 1847,
  "vector_dimension": 3072,
  "embedding_model": "text-embed-3-lg",
  "collection_name": "legacy_code_chunks"
}
```

### Qdrant Dashboard

Access Qdrant's web UI at: **http://localhost:6333/dashboard**

### Neo4j Browser (Optional)

Access Neo4j browser at: **http://localhost:7474**
- Username: `neo4j`
- Password: `password123` (change in production!)

## 💰 Cost Estimation

### One-Time Indexing (10,000 scripts)

| Component | Volume | Cost |
|-----------|--------|------|
| Embeddings (text-embed-3-lg) | 25M tokens | ~$3.25 |
| Metadata extraction | 20M tokens | ~$1.00 |
| **Total** | | **~$4.25** |

### Monthly Operation (1,000 queries/day)

| Scenario | Cost/Month |
|----------|------------|
| **Sonnet-optimized** (default) | ~$900 |
| **Haiku-optimized** (70% Haiku) | ~$300 |
| **With caching** (30% reduction) | ~$210 |

See `LEGACY_CODE_RAG_SYSTEM_DESIGN.md` for detailed cost breakdown.

## 🛠️ Advanced Usage

### Incremental Updates

Re-index only modified files:

```bash
# Get timestamp of last ingestion
LAST_UPDATE=$(date -d "2024-11-20" +%s)

# Update with Python
from ingestion.pipeline import IngestionPipeline
pipeline.incremental_update(
    directory_path=Path("/path/to/scripts"),
    modified_since=LAST_UPDATE
)
```

### Custom Chunking Strategy

Modify `ingestion/code_chunker.py`:

```python
class CustomChunker(CodeChunker):
    def __init__(self):
        super().__init__(overlap_lines=10)  # More context

    def _chunk_python(self, file_path, content):
        # Add custom logic
        chunks = super()._chunk_python(file_path, content)
        # Add cross-file dependency chunks
        return chunks + self._extract_dependencies(file_path)
```

### Adding Graph-Based Dependency Tracking

```python
from neo4j import GraphDatabase

# Build dependency graph
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password123"))

with driver.session() as session:
    session.run("""
        CREATE (s:Script {path: $path, language: $lang})
        """, path="/opt/backup.py", lang="python")

    session.run("""
        MATCH (s1:Script {path: $from}), (s2:Script {path: $to})
        CREATE (s1)-[:CALLS]->(s2)
        """, from="/opt/backup.py", to="/opt/compress.sh")
```

Query execution chain:
```cypher
MATCH path = (start:Script)-[:CALLS*]->(end:Script)
WHERE start.path = '/opt/cron_runner.sh'
RETURN path
```

## 🧪 Testing

```bash
# Run tests
pytest tests/

# Test ingestion pipeline
pytest tests/test_ingestion.py -v

# Test RAG engine
pytest tests/test_rag_engine.py -v
```

## 📁 Project Structure

```
reference_implementation/
├── api/
│   └── server.py              # FastAPI REST API
├── config/
│   └── models.py              # Model configurations
├── ingestion/
│   ├── code_chunker.py        # Multi-language code parser
│   └── pipeline.py            # Ingestion orchestrator
├── retrieval/
│   ├── portkey_client.py      # Portkey API wrapper
│   ├── qdrant_manager.py      # Vector DB operations
│   └── rag_engine.py          # End-to-end RAG query engine
├── docker-compose.yml         # Multi-service deployment
├── Dockerfile                 # API server container
├── requirements.txt           # Python dependencies
├── .env.example               # Environment template
└── README.md                  # This file
```

## 🚨 Troubleshooting

### Issue: "Portkey API key not found"

**Solution:**
```bash
export PORTKEY_API_KEY=your_key_here
# Or add to .env file
```

### Issue: "Qdrant connection refused"

**Solution:**
```bash
# Check if Qdrant is running
docker-compose ps qdrant

# Restart if needed
docker-compose restart qdrant
```

### Issue: "No chunks retrieved for query"

**Solutions:**
1. Check if data was ingested: `curl http://localhost:8000/stats`
2. Try broader query terms
3. Remove restrictive filters
4. Lower score threshold in `qdrant_manager.py`

### Issue: High API costs

**Solutions:**
1. Switch to `claude-haiku-4-5` for most queries
2. Enable caching (Redis) for repeated queries
3. Use `text-embed-3-sm` instead of `text-embed-3-lg`

## 📚 Additional Resources

- **System Design Document**: See `../LEGACY_CODE_RAG_SYSTEM_DESIGN.md`
- **Portkey Documentation**: https://docs.portkey.ai
- **Qdrant Documentation**: https://qdrant.tech/documentation
- **FastAPI Documentation**: https://fastapi.tiangolo.com

## 🤝 Contributing

Contributions welcome! Areas for improvement:

1. **Enhanced Perl/Bash parsing** using tree-sitter or PPI
2. **Sparse vector support** for hybrid search
3. **Execution tracing integration** with Grafana/Prometheus
4. **Auto-documentation generation** for undocumented code
5. **Security analysis** (detect hardcoded secrets)

## 📄 License

MIT License - See LICENSE file

## 🙏 Acknowledgments

- Built with Anthropic Claude models via Portkey
- Powered by Qdrant vector database
- Designed for production DevOps environments

---

**Questions?** Open an issue or contact the maintainers.

**Ready to deploy?** See `LEGACY_CODE_RAG_SYSTEM_DESIGN.md` for production deployment guidelines.
