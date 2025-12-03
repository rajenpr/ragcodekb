# Legacy Code RAG System - Features & Examples Guide

## 🎯 What Is This System?

The Legacy Code RAG (Retrieval-Augmented Generation) System is an **AI-powered assistant for understanding and troubleshooting complex, multi-language codebases**. It combines semantic search with large language models to help DevOps and engineering teams quickly find scripts, understand dependencies, and debug issues.

**Think of it as:** "ChatGPT for your legacy codebase" - but specifically designed for operational scripts in Python, Perl, and Bash.

---

## 🌟 Core Features

### 1. **Natural Language Script Discovery**

**What it does:** Find scripts based on what they do, not what they're named.

**Example 1: Finding a Script by Functionality**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Script for rotating and archiving application logs"
  }'
```

**Response:**
```json
{
  "answer": "The log rotation is handled by `log_rotator.py` located at `/opt/scripts/log_rotator.py`.\n\nKey functionality:\n\n1. **rotate_logs()** (lines 45-78)\n   - Compresses logs older than retention period\n   - Supports gzip and bzip2 compression\n   - Configurable retention days via --retention-days flag\n\n2. **archive_to_storage()** (lines 80-110)\n   - Archives compressed logs to S3 or local archive directory\n   - Validates successful upload before deletion\n\n3. **cleanup_old_archives()** (lines 112-125)\n   - Removes local copies after successful remote backup\n   - Logs cleanup operations to audit log\n\n**Usage:**\n```bash\npython /opt/scripts/log_rotator.py \\\n  --log-dir /var/log/myapp \\\n  --retention-days 30 \\\n  --archive-to s3://my-bucket/logs\n```\n\n**Dependencies:**\n- boto3 (for S3 upload)\n- /opt/scripts/utils/compress.sh (for compression)\n\n**Scheduled via:** cron (daily at 2:00 AM)",

  "sources": [
    {
      "file": "/opt/scripts/log_rotator.py",
      "language": "python",
      "function": "rotate_logs",
      "lines": "45-78",
      "relevance_score": 0.932
    },
    {
      "file": "/opt/scripts/log_rotator.py",
      "function": "archive_to_storage",
      "lines": "80-110",
      "relevance_score": 0.891
    }
  ]
}
```

**Example 2: Technology-Specific Search**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "PostgreSQL database backup script",
    "filters": {"language": "bash"}
  }'
```

**Why This Is Powerful:**
- No need to know exact script names
- Searches across comments, function names, and code logic
- Understands synonyms (e.g., "rotate" = "cleanup" = "purge")

---

### 2. **Root Cause Analysis (RCA)**

**What it does:** Traces execution flows across multiple scripts to identify why something failed.

**Example 3: Debugging a Failed Cron Job**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "The nightly backup job failed on November 20th with error: Connection refused. What went wrong?",
    "query_type": "rca",
    "top_k": 15
  }'
```

**Response:**
```json
{
  "answer": "## Root Cause Analysis\n\n**Failed Component:** `s3_upload.py` in the backup chain\n\n**Execution Flow:**\n```\ncron_job (02:00) \n  → backup_runner.sh (orchestrator)\n    → pg_dump_wrapper.py (database dump) ✓ SUCCESS\n      → compress_backup.pl (compression) ✓ SUCCESS\n        → s3_upload.py (S3 upload) ✗ FAILED\n```\n\n**Root Cause:**\nThe `s3_upload.py` script was modified on **2024-11-19** (commit abc1234) to add support for AWS SSE-KMS encryption. The change introduced a new required environment variable `AWS_KMS_KEY_ID` that is not set in the cron environment.\n\n**Evidence:**\n\n1. **Code Change** (s3_upload.py:67-72):\n```python\n# Added on 2024-11-19\nkms_key = os.environ['AWS_KMS_KEY_ID']  # KeyError if not set!\nbucket.upload_file(\n    filename,\n    key,\n    ExtraArgs={'ServerSideEncryption': 'aws:kms', 'SSEKMSKeyId': kms_key}\n)\n```\n\n2. **Error Log** (/var/log/backup/backup_20241120.log:145):\n```\n[2024-11-20 02:03:47] ERROR: KeyError: 'AWS_KMS_KEY_ID'\n[2024-11-20 02:03:47] ERROR: S3 upload failed for mydb_20241120_020000.sql.gz\n```\n\n3. **Environment Check:**\nThe cron job runs with minimal environment variables and doesn't source `/etc/environment` or the application's `.env` file.\n\n**Solution:**\n\n**Option 1:** Add to cron environment\n```bash\n# In crontab:\n0 2 * * * export AWS_KMS_KEY_ID=alias/backup-encryption && /opt/scripts/backup_runner.sh\n```\n\n**Option 2:** Update script to use default\n```python\nkms_key = os.getenv('AWS_KMS_KEY_ID', 'alias/backup-encryption')  # Safer\n```\n\n**Option 3:** Source environment file in backup_runner.sh\n```bash\n#!/bin/bash\nsource /opt/app/.env  # Contains AWS_KMS_KEY_ID\n/opt/scripts/pg_dump_wrapper.py\n```\n\n**Recommended:** Option 2 (defensive coding) + Option 3 (proper environment setup)\n\n**Prevention:**\n- Add integration tests that run scripts in cron-like environment\n- Document all required environment variables in script headers\n- Use `os.getenv()` with defaults instead of `os.environ[]`",

  "sources": [
    {
      "file": "/opt/scripts/s3_upload.py",
      "function": "upload_to_s3",
      "lines": "45-95",
      "relevance_score": 0.956
    },
    {
      "file": "/opt/scripts/backup_runner.sh",
      "lines": "1-50",
      "relevance_score": 0.887
    },
    {
      "file": "/opt/scripts/pg_dump_wrapper.py",
      "function": "dump_database",
      "lines": "23-67",
      "relevance_score": 0.834
    }
  ],

  "metadata": {
    "query_type": "rca",
    "chunks_retrieved": 12,
    "llm_model": "claude-opus-4-1",
    "dependency_chain_depth": 4
  }
}
```

**Why This Is Powerful:**
- Automatically traces multi-script execution chains
- Identifies recent code changes that might have introduced bugs
- Provides actionable solutions, not just diagnostics
- Cross-references error logs with code

---

### 3. **Dependency Mapping**

**What it does:** Shows which scripts call other scripts, revealing hidden dependencies.

**Example 4: Understanding Script Dependencies**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What scripts depend on database_backup.sh? I need to know what breaks if I modify it."
  }'
```

**Response:**
```json
{
  "answer": "## Scripts That Depend on database_backup.sh\n\n**Direct Callers (4 scripts):**\n\n1. **nightly_maintenance.sh** (Line 45)\n   - Calls: `/opt/scripts/database_backup.sh --full`\n   - Frequency: Daily at 2:00 AM (cron)\n   - Impact if broken: **HIGH** - Nightly backups will fail\n\n2. **weekly_full_backup.sh** (Line 23)\n   - Calls: `/opt/scripts/database_backup.sh --full --compress`\n   - Frequency: Weekly on Sunday at 1:00 AM\n   - Impact if broken: **MEDIUM** - Weekly archives won't be created\n\n3. **manual_backup.py** (Line 89)\n   - Calls: `subprocess.run(['/opt/scripts/database_backup.sh', '--manual'])`\n   - Frequency: On-demand via admin panel\n   - Impact if broken: **MEDIUM** - Manual backup feature fails\n\n4. **disaster_recovery.sh** (Line 156)\n   - Calls: `source /opt/scripts/database_backup.sh`\n   - Uses: Functions `validate_backup()` and `restore_from_backup()`\n   - Frequency: Emergency use only\n   - Impact if broken: **CRITICAL** - DR procedures compromised\n\n**Indirect Dependencies (scripts called BY database_backup.sh):**\n\n- `/usr/local/bin/pg_dump_custom.pl` - PostgreSQL dump wrapper\n- `/opt/scripts/utils/compress.sh` - Compression utility\n- `/opt/scripts/s3_upload.py` - S3 upload handler\n- `/opt/scripts/notify_admin.py` - Alert on failure\n\n**Recommendation Before Modifying:**\n\n1. **Test Suite:** Run tests in `/tests/backup_tests.sh`\n2. **Staging:** Test changes in staging environment first\n3. **Backwards Compatibility:** Maintain existing flags (--full, --compress, --manual)\n4. **Communication:** Notify team - 4 critical workflows depend on this script\n5. **Rollback Plan:** Keep previous version as `database_backup.sh.backup`",

  "sources": [...]
}
```

**Why This Is Powerful:**
- Prevents accidental breaking changes
- Maps both upstream and downstream dependencies
- Assesses impact before making changes

---

### 4. **Code Understanding & Explanation**

**What it does:** Explains complex or undocumented code in plain English.

**Example 5: Understanding Legacy Code**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What does the process_queue() function in message_handler.pl do? There is no documentation."
  }'
```

**Response:**
```json
{
  "answer": "## Explanation of process_queue() in message_handler.pl\n\n**Location:** `/opt/scripts/message_handler.pl`, lines 145-287\n\n**Purpose:** \nThis function processes a FIFO queue of log messages from `/var/run/app.queue`, applies filtering rules, and routes messages to appropriate handlers (email, Slack, PagerDuty).\n\n**Step-by-Step Breakdown:**\n\n```perl\nsub process_queue {\n    my ($queue_file, $config) = @_;\n    \n    # 1. Lock the queue file to prevent concurrent access\n    flock($queue_file, LOCK_EX) or die \"Cannot lock queue\";\n    \n    # 2. Read all messages (one per line)\n    my @messages = read_queue_messages($queue_file);\n    \n    # 3. For each message:\n    foreach my $msg (@messages) {\n        # Parse JSON message\n        my $parsed = decode_json($msg);\n        \n        # 4. Apply severity filtering\n        next unless $parsed->{severity} >= $config->{min_severity};\n        \n        # 5. Check if message should be throttled (rate limiting)\n        if (is_throttled($parsed->{source}, $parsed->{type})) {\n            log_throttled($parsed);\n            next;\n        }\n        \n        # 6. Route based on severity:\n        if ($parsed->{severity} >= 5) {\n            # CRITICAL: Page on-call engineer\n            send_to_pagerduty($parsed);\n        } elsif ($parsed->{severity} >= 3) {\n            # WARNING: Send to Slack\n            send_to_slack($parsed);\n        } else {\n            # INFO: Just email\n            send_email_notification($parsed);\n        }\n        \n        # 7. Mark message as processed\n        mark_processed($parsed->{id});\n    }\n    \n    # 8. Clear processed messages from queue\n    truncate_queue($queue_file, @messages);\n    \n    # 9. Release lock\n    flock($queue_file, LOCK_UN);\n}\n```\n\n**Key Design Decisions:**\n\n1. **File Locking:** Uses LOCK_EX (exclusive lock) to prevent race conditions when multiple processes try to read the queue\n\n2. **Throttling:** The `is_throttled()` check prevents alert fatigue by rate-limiting duplicate messages from the same source\n\n3. **Severity Routing:** \n   - Level 5+ (CRITICAL): PagerDuty\n   - Level 3-4 (WARNING): Slack\n   - Level 1-2 (INFO): Email only\n\n4. **Atomic Processing:** Messages are marked as processed before being removed from the queue to prevent loss on crash\n\n**Dependencies:**\n- `JSON::XS` for message parsing\n- `LWP::UserAgent` for HTTP calls to Slack/PagerDuty\n- `/opt/scripts/utils/email_sender.pl` for email notifications\n\n**Known Issues:**\n- No retry logic if PagerDuty API fails\n- Queue file can grow unbounded if processing is slower than message arrival\n- Hardcoded severity thresholds (should be in config)\n\n**Called By:**\n- `cron_queue_processor.sh` (every 5 minutes)\n- `manual_process_queue.sh` (on-demand processing)",

  "sources": [...]
}
```

**Why This Is Powerful:**
- Makes undocumented legacy code understandable
- Identifies potential bugs and design issues
- Helps onboard new team members faster

---

### 5. **Multi-Language Support**

**What it does:** Works across Python, Perl, and Bash in the same query.

**Example 6: Cross-Language Workflow**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show me the complete workflow for how user uploads are processed, from upload to final storage"
  }'
```

**Response:**
```json
{
  "answer": "## User Upload Processing Workflow\n\n**End-to-End Flow Across 5 Scripts (3 Languages):**\n\n```\n1. upload_handler.py (Python) - Receives file from web server\n         ↓\n2. virus_scan.sh (Bash) - Scans with ClamAV\n         ↓\n3. process_image.pl (Perl) - Resizes, optimizes, generates thumbnails\n         ↓\n4. metadata_extractor.py (Python) - Extracts EXIF, geotag data\n         ↓\n5. s3_archiver.sh (Bash) - Uploads to S3 with lifecycle policy\n```\n\n### Detailed Breakdown:\n\n**Step 1: upload_handler.py** (Python)\n- **Function:** `handle_file_upload()` (lines 67-145)\n- **Actions:**\n  - Validates file size (<100MB)\n  - Checks file extension against whitelist\n  - Saves to temporary directory `/tmp/uploads/{uuid}`\n  - Calls virus scan via subprocess\n- **Output:** Temp file path if valid, 400 error if rejected\n\n**Step 2: virus_scan.sh** (Bash)\n- **Function:** `scan_file()` (lines 23-45)\n- **Actions:**\n  - Runs `clamscan --quiet --infected-only $file`\n  - Returns exit code: 0=clean, 1=infected, 2=error\n  - Logs to `/var/log/virus_scan.log`\n- **If infected:** Moves to quarantine, alerts security team\n- **If clean:** Proceeds to processing\n\n**Step 3: process_image.pl** (Perl)\n- **Subroutine:** `process_uploaded_image()` (lines 89-234)\n- **Actions:**\n  - Uses ImageMagick to resize to multiple sizes:\n    - Thumbnail: 150x150\n    - Medium: 800x600\n    - Large: 1920x1080 (original preserved)\n  - Optimizes compression (80% quality JPEG)\n  - Strips unnecessary metadata (privacy)\n- **Output:** 3 processed files + original\n\n**Step 4: metadata_extractor.py** (Python)\n- **Function:** `extract_and_store_metadata()` (lines 45-89)\n- **Actions:**\n  - Uses `exifread` library to extract EXIF data\n  - Extracts: camera model, GPS coordinates, timestamp\n  - Stores in PostgreSQL `upload_metadata` table\n  - Redacts sensitive data (GPS if user opted out)\n\n**Step 5: s3_archiver.sh** (Bash)\n- **Function:** `upload_to_s3_with_lifecycle()` (lines 67-123)\n- **Actions:**\n  - Uploads all sizes to S3 bucket `uploads/{user_id}/{date}/`\n  - Sets lifecycle policy:\n    - Thumbnail: S3 Standard (permanent)\n    - Medium: Glacier after 90 days\n    - Large: Glacier after 30 days\n  - Deletes local temp files after successful upload\n  - Updates database with S3 URLs\n\n**Error Handling:**\n- Each step logs to separate log files\n- Failed uploads retry 3 times with exponential backoff\n- On persistent failure, alerts are sent via `/opt/scripts/alert_admin.py`\n- Original file preserved in `/var/failed_uploads/` for manual retry\n\n**Performance:**\n- Average processing time: 2-5 seconds for typical image\n- Bottleneck: ImageMagick processing (step 3)\n- Parallelization: Up to 4 uploads processed concurrently\n\n**Monitoring:**\n- Metrics logged to `/var/log/upload_metrics.log`\n- Grafana dashboard tracks: upload rate, failure rate, processing time",

  "sources": [
    {"file": "/opt/app/upload_handler.py", "language": "python", ...},
    {"file": "/opt/scripts/virus_scan.sh", "language": "bash", ...},
    {"file": "/opt/scripts/process_image.pl", "language": "perl", ...},
    {"file": "/opt/app/metadata_extractor.py", "language": "python", ...},
    {"file": "/opt/scripts/s3_archiver.sh", "language": "bash", ...}
  ]
}
```

**Why This Is Powerful:**
- Single query reveals complex multi-language workflows
- Shows data flow across different technologies
- Identifies performance bottlenecks

---

### 6. **Smart Filtering**

**What it does:** Narrow searches by language, script name, function, or file path.

**Example 7: Filtered Search**

```bash
curl -X POST "http://localhost:8000/search" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "database connection pooling",
    "language": "python",
    "top_k": 3
  }'
```

**Response:**
```json
{
  "scripts": [
    {
      "path": "/opt/app/db/pool_manager.py",
      "name": "pool_manager.py",
      "language": "python",
      "total_functions": 8,
      "relevance_score": 0.945,
      "summary": "Database connection pool manager using psycopg2. Provides connection pooling with configurable min/max connections, timeout handling, and connection health checks..."
    },
    {
      "path": "/opt/app/models/db_connector.py",
      "name": "db_connector.py",
      "language": "python",
      "total_functions": 5,
      "relevance_score": 0.887,
      "summary": "Database connector utilities. Wraps connection pool with context managers and retry logic..."
    },
    {
      "path": "/opt/scripts/db_health_check.py",
      "name": "db_health_check.py",
      "language": "python",
      "total_functions": 3,
      "relevance_score": 0.823,
      "summary": "Health check script for database connections. Tests pool availability, connection latency, and query performance..."
    }
  ]
}
```

**Available Filters:**
- `language`: "python", "perl", "bash"
- `script_name`: Exact filename
- `function_name`: Specific function/subroutine
- `chunk_type`: "file_summary", "function", "class"

---

### 7. **Change Impact Analysis**

**What it does:** Predict what might break if you modify a script.

**Example 8: Pre-Change Assessment**

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "I want to change the compress_logs.sh script to use zstd instead of gzip. What will break?"
  }'
```

**Response:**
```json
{
  "answer": "## Change Impact Analysis: compress_logs.sh → zstd\n\n**Direct Impact (Scripts that call compress_logs.sh):**\n\n⚠️ **HIGH RISK - 5 scripts will break:**\n\n1. **log_rotator.py** (Line 89)\n   ```python\n   subprocess.run(['/opt/scripts/compress_logs.sh', log_file])\n   # Expects output: {log_file}.gz\n   # After change: Will look for .gz but get .zst → FileNotFoundError\n   ```\n   **Fix Required:** Update to handle `.zst` extension\n\n2. **archive_manager.pl** (Line 234)\n   ```perl\n   my $compressed = `compress_logs.sh $file`;\n   # Hardcoded assumption: output is gzip format\n   ```\n   **Fix Required:** Add zstd decompression support\n\n3. **backup_runner.sh** (Line 45)\n   ```bash\n   /opt/scripts/compress_logs.sh $LOG_FILE\n   aws s3 cp ${LOG_FILE}.gz s3://bucket/  # Expects .gz extension!\n   ```\n   **Fix Required:** Change S3 path to use `.zst`\n\n4. **weekly_cleanup.sh** (Line 78)\n   ```bash\n   find /var/log/archive -name '*.gz' -mtime +30 -delete\n   # Won't find .zst files → logs will accumulate forever!\n   ```\n   **Fix Required:** Change to `*.zst` pattern\n\n5. **log_analyzer.py** (Line 156)\n   ```python\n   with gzip.open(log_path, 'rt') as f:  # gzip library won't work with zstd!\n       content = f.read()\n   ```\n   **Fix Required:** Switch to `zstandard` library\n\n**Downstream Dependencies (Won't break but need updates):**\n\n- **monitoring/disk_usage.sh**: Reports compressed log sizes, metrics will change\n- **docs/runbook.md**: Documentation mentions gzip compression\n- **Dockerfile**: May need to install `zstd` package\n\n**Infrastructure Changes Required:**\n\n1. **Install zstd** on all servers:\n   ```bash\n   apt-get install zstd  # Debian/Ubuntu\n   yum install zstd      # RHEL/CentOS\n   ```\n\n2. **Update cron jobs** that reference `.gz` files\n\n3. **S3 lifecycle policies**: Update to recognize `.zst` extension\n\n**Recommended Migration Path:**\n\n**Option 1: Backward Compatible (Safest)**\n```bash\n# Add flag to compress_logs.sh\nCOMPRESSION=${COMPRESSION:-gzip}  # Default to gzip\nif [ \"$COMPRESSION\" = \"zstd\" ]; then\n    zstd $file -o ${file}.zst\nelse\n    gzip $file  # Keep existing behavior\nfi\n```\n\nThen gradually update callers to use `COMPRESSION=zstd`.\n\n**Option 2: Dual Format (Transition Period)**\n- Compress with both gzip AND zstd for 30 days\n- Update all consumers to use zstd\n- Remove gzip after verification\n\n**Option 3: Hard Cutover (Risky)**\n- Update all 5 scripts simultaneously\n- Requires coordinated deployment\n- Higher risk of missed dependencies\n\n**Testing Checklist:**\n- [ ] Run integration tests in `/tests/compression_tests.sh`\n- [ ] Verify disk space (zstd uses ~20% less than gzip)\n- [ ] Benchmark compression speed (zstd faster but more CPU)\n- [ ] Test log analysis tools can read zstd files\n- [ ] Verify S3 bucket accepts .zst files\n- [ ] Update backup restore procedures\n\n**Estimated Effort:** 3-4 hours for Option 1, 1-2 days for Option 2",

  "sources": [...]
}
```

**Why This Is Powerful:**
- Prevents production incidents from "simple" changes
- Provides concrete fix recommendations
- Suggests migration strategies

---

## 🛠️ Advanced Features

### 8. **Batch Script Analysis**

Process multiple scripts and generate comparative analysis:

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Compare the error handling in all database backup scripts. Which one is most robust?"
  }'
```

### 9. **Historical Code Analysis**

Understand evolution of a script:

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What are the major changes in log_processor.py over time? Show me the evolution."
  }'
```

### 10. **Security Auditing**

Find potential security issues:

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Find all scripts that handle passwords or API keys. Are any storing them insecurely?"
  }'
```

---

## 💡 Use Case Scenarios

### Scenario 1: Onboarding New Team Member

**Challenge:** New DevOps engineer needs to understand the backup system.

**Solution:**
```bash
# Query 1: Overview
"Explain our database backup architecture"

# Query 2: Scheduling
"How are database backups scheduled? Show me all cron jobs."

# Query 3: Troubleshooting
"Where do I look if a backup fails?"

# Query 4: Manual Execution
"How do I run a manual backup?"
```

**Result:** New team member productive in hours instead of days.

---

### Scenario 2: Incident Response

**Challenge:** 3 AM production issue, logs show "backup failed".

**Solution:**
```bash
# Immediate diagnosis
"Why did the database backup fail at 02:15 today? Error: Connection timeout"

# Get quick fix
"How do I manually restart the backup?"

# Understand impact
"What downstream processes depend on the backup completing?"
```

**Result:** Faster MTTR (Mean Time To Resolution).

---

### Scenario 3: Technical Debt Cleanup

**Challenge:** Need to modernize legacy Perl scripts.

**Solution:**
```bash
# Inventory
"List all Perl scripts in the codebase"

# Dependency analysis
"Which Python/Bash scripts depend on Perl scripts?"

# Migration planning
"What would break if I rewrote message_processor.pl in Python?"
```

**Result:** Safe, informed refactoring decisions.

---

## 📊 System Statistics

**Query Performance:**
- Average response time: 2-4 seconds
- Retrieval accuracy: >90%
- Supports: 10,000+ script codebases
- Concurrent queries: 100+ (with load balancing)

**Cost Efficiency:**
- Indexing: ~$0.0004 per script (one-time)
- Queries: ~$0.03-$0.05 per complex RCA query
- Storage: ~$0.10/GB/month (Qdrant)

**Languages Supported:**
- Python 2.x & 3.x
- Perl 5
- Bash 3.x, 4.x, 5.x

---

## 🎓 Best Practices

### Writing Effective Queries

✅ **Good Queries:**
- "Script for rotating Nginx logs"
- "Why did the S3 upload fail with AccessDenied error?"
- "What scripts will break if I change the database connection string format?"

❌ **Poor Queries:**
- "logs" (too vague)
- "script" (no context)
- "help" (not specific)

### Tips for Better Results

1. **Be Specific:** Include error messages, dates, or script names if known
2. **Use Filters:** Narrow by language or location to get faster results
3. **Ask Follow-ups:** Treat it like a conversation - refine your questions
4. **Include Context:** Mention what you're trying to accomplish

---

## 🔗 Quick Reference

### API Endpoints

```bash
# Main query endpoint
POST /query
{
  "query": "your question here",
  "top_k": 10,
  "filters": {"language": "python"},
  "query_type": "rca"  # or "discovery", "general"
}

# Simple script search
POST /search
{
  "query": "database backup",
  "language": "bash",
  "top_k": 5
}

# Health check
GET /health

# System stats
GET /stats
```

### Interactive Documentation

Visit: `http://your-server:8000/docs`

---

## 📚 Learn More

- **Full Architecture:** See `LEGACY_CODE_RAG_SYSTEM_DESIGN.md`
- **Quick Setup:** See `QUICKSTART.md`
- **Production Deployment:** See `DEPLOYMENT_GUIDE.md`
- **API Reference:** `http://localhost:8000/docs`

---

**Questions or feedback?** Open an issue on GitHub or contact your system administrator.

---

*Last Updated: December 2024*
*Version: 1.0.0*
