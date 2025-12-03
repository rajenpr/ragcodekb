# 🚀 Quick Start - Legacy Code RAG in 5 Minutes

Get the RAG system running locally in under 5 minutes.

## Prerequisites

- Python 3.10+ installed
- Docker installed
- Portkey API key ([Get one here](https://portkey.ai))

## Steps

### 1. Clone & Setup (1 min)

```bash
cd ragcodekb/reference_implementation

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure (1 min)

```bash
# Set your Portkey API key
export PORTKEY_API_KEY="your_key_here"
```

### 3. Start Services (1 min)

```bash
# Start Qdrant vector database
docker run -d -p 6333:6333 --name qdrant qdrant/qdrant:latest
```

### 4. Ingest Sample Code (2 min)

```bash
# Create a test directory with some scripts
mkdir -p /tmp/test_scripts

# Add a sample Python script
cat > /tmp/test_scripts/backup.py << 'EOF'
#!/usr/bin/env python3
"""Backup utility for database archives"""

import os
import subprocess
from datetime import datetime

def backup_database(db_name: str, output_dir: str) -> bool:
    """
    Backup a database to the specified directory

    Args:
        db_name: Name of the database
        output_dir: Directory to store backup

    Returns:
        True if successful, False otherwise
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"{output_dir}/{db_name}_{timestamp}.sql"

    try:
        subprocess.run([
            "pg_dump",
            "-U", "postgres",
            "-d", db_name,
            "-f", backup_file
        ], check=True)

        print(f"Backup successful: {backup_file}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Backup failed: {e}")
        return False

if __name__ == "__main__":
    backup_database("mydb", "/var/backups")
EOF

# Add a sample Bash script
cat > /tmp/test_scripts/log_rotate.sh << 'EOF'
#!/bin/bash
# Log rotation script for application logs

LOG_DIR="/var/log/myapp"
ARCHIVE_DIR="/var/log/myapp/archive"
RETENTION_DAYS=30

rotate_logs() {
    local log_file="$1"
    local timestamp=$(date +%Y%m%d_%H%M%S)

    if [ -f "$log_file" ]; then
        gzip -c "$log_file" > "${ARCHIVE_DIR}/$(basename $log_file).${timestamp}.gz"
        > "$log_file"
        echo "Rotated: $log_file"
    fi
}

cleanup_old_logs() {
    find "$ARCHIVE_DIR" -name "*.gz" -mtime +${RETENTION_DAYS} -delete
    echo "Cleaned up logs older than ${RETENTION_DAYS} days"
}

# Main
mkdir -p "$ARCHIVE_DIR"
rotate_logs "${LOG_DIR}/app.log"
rotate_logs "${LOG_DIR}/error.log"
cleanup_old_logs
EOF

chmod +x /tmp/test_scripts/*.sh

# Ingest the test scripts
python ingestion/pipeline.py /tmp/test_scripts \
  --qdrant-url http://localhost:6333 \
  --collection quickstart_demo \
  --recursive
```

**Expected Output:**
```
=== Initializing RAG Ingestion Pipeline ===
✓ Portkey client initialized
✓ Qdrant manager initialized
✓ Collection ready

=== Step 1: Chunking Files ===
[1/2] Chunking: backup.py
  -> Generated 3 chunks
[2/2] Chunking: log_rotate.sh
  -> Generated 4 chunks

=== Step 2: Generating Embeddings ===
Embedded batch 1/1

=== Step 3: Upserting to Qdrant ===
Upserted batch 1/1

=== Ingestion Complete ===
Files processed: 2
Total chunks: 7
Time elapsed: 8.3 seconds
```

### 5. Query! (30 sec)

```bash
# Start API server (in a new terminal)
python api/server.py
```

**Test Query:**

```bash
# In another terminal
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How do I backup a database?",
    "top_k": 5
  }'
```

**Response:**
```json
{
  "answer": "To backup a database, use the `backup_database()` function in `/tmp/test_scripts/backup.py`...",
  "sources": [
    {
      "file": "/tmp/test_scripts/backup.py",
      "language": "python",
      "function": "backup_database",
      "lines": "8-28",
      "relevance_score": 0.923
    }
  ],
  "metadata": {
    "query_type": "discovery",
    "chunks_retrieved": 3
  }
}
```

## 🎉 Success!

You now have a working RAG system for code!

### Try More Queries

```bash
# Script discovery
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "Script for rotating logs"}'

# Root cause analysis
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "Why might the backup fail?", "query_type": "rca"}'
```

### Interactive API Docs

Visit: **http://localhost:8000/docs**

---

## Next Steps

1. **Ingest Your Real Codebase**: Replace `/tmp/test_scripts` with your actual scripts
2. **Deploy to Production**: See `DEPLOYMENT_GUIDE.md`
3. **Customize**: See `reference_implementation/README.md` for advanced configuration

---

## Cleanup

```bash
# Stop services
docker stop qdrant
docker rm qdrant

# Remove test data
rm -rf /tmp/test_scripts
```

---

**Questions?** See the full documentation in `LEGACY_CODE_RAG_SYSTEM_DESIGN.md`
