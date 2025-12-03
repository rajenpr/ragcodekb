# VM Deployment Guide - Legacy Code RAG System

## 🖥️ Direct VM Installation (No Docker)

This guide covers deploying the RAG system directly on Linux VMs without Docker.

---

## 📋 Prerequisites

### Hardware Requirements

**Minimum (Development/Testing):**
- 2 vCPU
- 4 GB RAM
- 20 GB SSD storage

**Recommended (Production):**
- 4 vCPU
- 8 GB RAM
- 50 GB SSD storage

### Operating System

**Supported:**
- Ubuntu 20.04 LTS / 22.04 LTS (Recommended)
- Debian 11/12
- RHEL 8/9 / Rocky Linux 8/9
- Amazon Linux 2023

---

## 🚀 Quick Installation

### Automated Installation Script

```bash
# Download installation script
curl -O https://raw.githubusercontent.com/your-org/ragcodekb/main/scripts/install_vm.sh
chmod +x install_vm.sh

# Run installation (requires sudo)
sudo ./install_vm.sh

# Follow prompts to configure Portkey API key
```

This script will:
1. Install Python 3.10+
2. Install and configure Qdrant
3. Install and configure Neo4j (optional)
4. Set up the RAG API as a systemd service
5. Configure firewall rules

---

## 📦 Manual Installation (Step-by-Step)

### Step 1: System Preparation

#### Ubuntu/Debian:
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y \
    python3.10 \
    python3.10-venv \
    python3-pip \
    git \
    curl \
    wget \
    build-essential \
    libpq-dev \
    nginx \
    certbot \
    python3-certbot-nginx

# Install Java (for Neo4j - optional)
sudo apt install -y openjdk-17-jdk
```

#### RHEL/Rocky Linux:
```bash
# Update system
sudo dnf update -y

# Install dependencies
sudo dnf install -y \
    python3.10 \
    python3-pip \
    git \
    curl \
    wget \
    gcc \
    gcc-c++ \
    postgresql-devel \
    nginx

# Install Java (for Neo4j - optional)
sudo dnf install -y java-17-openjdk
```

---

### Step 2: Install Qdrant Vector Database

#### Option A: Binary Installation (Recommended)

```bash
# Download Qdrant binary
QDRANT_VERSION="v1.7.4"
wget https://github.com/qdrant/qdrant/releases/download/${QDRANT_VERSION}/qdrant-x86_64-unknown-linux-gnu.tar.gz

# Extract
tar -xzf qdrant-x86_64-unknown-linux-gnu.tar.gz

# Move to /opt
sudo mv qdrant /opt/qdrant
sudo chmod +x /opt/qdrant

# Create data directory
sudo mkdir -p /var/lib/qdrant
sudo chown -R $USER:$USER /var/lib/qdrant

# Create systemd service
sudo tee /etc/systemd/system/qdrant.service > /dev/null <<EOF
[Unit]
Description=Qdrant Vector Database
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=/var/lib/qdrant
ExecStart=/opt/qdrant --storage-path /var/lib/qdrant/storage
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# Start and enable Qdrant
sudo systemctl daemon-reload
sudo systemctl start qdrant
sudo systemctl enable qdrant

# Verify installation
curl http://localhost:6333/
```

#### Option B: Compile from Source

```bash
# Install Rust
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
source $HOME/.cargo/env

# Clone and build Qdrant
git clone https://github.com/qdrant/qdrant.git
cd qdrant
cargo build --release

# Move binary
sudo mv target/release/qdrant /opt/qdrant

# Continue with systemd service setup from Option A
```

**Verify Qdrant is running:**
```bash
sudo systemctl status qdrant
curl http://localhost:6333/
```

---

### Step 3: Install Neo4j (Optional - for dependency tracking)

```bash
# Add Neo4j repository
wget -O - https://debian.neo4j.com/neotechnology.gpg.key | sudo apt-key add -
echo 'deb https://debian.neo4j.com stable latest' | sudo tee /etc/apt/sources.list.d/neo4j.list

# Install Neo4j Community Edition
sudo apt update
sudo apt install neo4j -y

# Configure Neo4j
sudo tee -a /etc/neo4j/neo4j.conf > /dev/null <<EOF
# Bind to all interfaces (change for production)
server.default_listen_address=0.0.0.0

# Enable APOC plugin
dbms.security.procedures.unrestricted=apoc.*
dbms.security.procedures.allowlist=apoc.*
EOF

# Set initial password
sudo neo4j-admin set-initial-password your_password_here

# Start Neo4j
sudo systemctl start neo4j
sudo systemctl enable neo4j

# Verify
sudo systemctl status neo4j
curl http://localhost:7474
```

---

### Step 4: Set Up RAG Application

```bash
# Create application user (optional but recommended)
sudo useradd -r -m -s /bin/bash raguser

# Switch to application directory
sudo mkdir -p /opt/rag-system
sudo chown $USER:$USER /opt/rag-system
cd /opt/rag-system

# Clone repository
git clone https://github.com/your-org/ragcodekb.git .
cd reference_implementation

# Create virtual environment
python3.10 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Create environment file
cp .env.example .env
nano .env  # Edit and add your PORTKEY_API_KEY
```

**Example .env file:**
```bash
# Portkey API Configuration
PORTKEY_API_KEY=your_portkey_api_key_here

# Qdrant Configuration
QDRANT_URL=http://localhost:6333
COLLECTION_NAME=legacy_code_chunks

# Neo4j Configuration (Optional)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here

# Application Configuration
API_HOST=0.0.0.0
API_PORT=8000

# Codebase Path
SCRIPTS_DIRECTORY=/path/to/your/legacy/scripts

# Logging
LOG_LEVEL=INFO
LOG_FILE=/var/log/rag-system/app.log
```

---

### Step 5: Create Systemd Service for RAG API

```bash
# Create log directory
sudo mkdir -p /var/log/rag-system
sudo chown $USER:$USER /var/log/rag-system

# Create systemd service file
sudo tee /etc/systemd/system/rag-api.service > /dev/null <<EOF
[Unit]
Description=Legacy Code RAG API Service
After=network.target qdrant.service
Wants=qdrant.service

[Service]
Type=simple
User=$USER
WorkingDirectory=/opt/rag-system/reference_implementation
Environment="PATH=/opt/rag-system/reference_implementation/venv/bin"
EnvironmentFile=/opt/rag-system/reference_implementation/.env
ExecStart=/opt/rag-system/reference_implementation/venv/bin/uvicorn api.server:app --host 0.0.0.0 --port 8000 --workers 4
Restart=on-failure
RestartSec=10
StandardOutput=append:/var/log/rag-system/app.log
StandardError=append:/var/log/rag-system/error.log

# Security settings
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

# Reload systemd
sudo systemctl daemon-reload

# Start RAG API service
sudo systemctl start rag-api
sudo systemctl enable rag-api

# Check status
sudo systemctl status rag-api
```

---

### Step 6: Configure Nginx Reverse Proxy (Production)

```bash
# Create Nginx configuration
sudo tee /etc/nginx/sites-available/rag-api > /dev/null <<EOF
upstream rag_backend {
    server 127.0.0.1:8000;
}

server {
    listen 80;
    server_name your-domain.com;  # Change this

    # Redirect HTTP to HTTPS
    return 301 https://\$server_name\$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;  # Change this

    # SSL certificates (will be generated by certbot)
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL configuration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    # Logging
    access_log /var/log/nginx/rag-api-access.log;
    error_log /var/log/nginx/rag-api-error.log;

    # Request size limit (for large queries)
    client_max_body_size 10M;

    location / {
        proxy_pass http://rag_backend;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        # Timeouts for long-running queries
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # Health check endpoint
    location /health {
        proxy_pass http://rag_backend/health;
        access_log off;
    }
}
EOF

# Enable site
sudo ln -s /etc/nginx/sites-available/rag-api /etc/nginx/sites-enabled/

# Test Nginx configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx

# Get SSL certificate (for production with domain)
sudo certbot --nginx -d your-domain.com
```

---

### Step 7: Firewall Configuration

```bash
# UFW (Ubuntu/Debian)
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable

# Firewalld (RHEL/Rocky)
sudo firewall-cmd --permanent --add-service=ssh
sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-service=https
sudo firewall-cmd --reload

# Note: Qdrant (6333) and Neo4j (7474, 7687) should NOT be exposed to internet
# They should only be accessible locally or via VPN
```

---

## 📥 Data Ingestion

### Initial Codebase Indexing

```bash
# Activate virtual environment
cd /opt/rag-system/reference_implementation
source venv/bin/activate

# Run ingestion pipeline
python ingestion/pipeline.py /path/to/your/scripts \
  --qdrant-url http://localhost:6333 \
  --collection legacy_code_chunks \
  --recursive

# Example with specific options
python ingestion/pipeline.py /opt/legacy-scripts \
  --qdrant-url http://localhost:6333 \
  --collection production_code \
  --recursive
```

**Expected output:**
```
=== Initializing RAG Ingestion Pipeline ===
✓ Portkey client initialized
✓ Qdrant manager initialized
✓ Collection ready

=== Step 1: Chunking Files ===
[1/150] Chunking: backup.py
  -> Generated 12 chunks
...

=== Final Statistics ===
Total chunks indexed: 1,847
Time elapsed: 127.3 seconds
```

---

## 🔄 Automated Updates (Cron Jobs)

### Set up automatic re-indexing for modified files

```bash
# Create update script
sudo tee /opt/rag-system/update-index.sh > /dev/null <<'EOF'
#!/bin/bash
set -e

cd /opt/rag-system/reference_implementation
source venv/bin/activate

# Get timestamp of last update
LAST_UPDATE_FILE="/var/lib/qdrant/last_update.txt"
if [ -f "$LAST_UPDATE_FILE" ]; then
    LAST_UPDATE=$(cat "$LAST_UPDATE_FILE")
else
    LAST_UPDATE=$(date -d "30 days ago" +%s)
fi

# Run incremental update
python -c "
from pathlib import Path
from ingestion.pipeline import IngestionPipeline
from retrieval.portkey_client import PortkeyClient
from retrieval.qdrant_manager import QdrantManager

portkey = PortkeyClient()
qdrant = QdrantManager(qdrant_url='http://localhost:6333')
pipeline = IngestionPipeline(qdrant, portkey)

pipeline.incremental_update(
    directory_path=Path('$SCRIPTS_DIRECTORY'),
    modified_since=$LAST_UPDATE
)
"

# Update timestamp
date +%s > "$LAST_UPDATE_FILE"

echo "Index update completed at $(date)"
EOF

sudo chmod +x /opt/rag-system/update-index.sh

# Add to crontab (daily at 3 AM)
(crontab -l 2>/dev/null; echo "0 3 * * * /opt/rag-system/update-index.sh >> /var/log/rag-system/update.log 2>&1") | crontab -
```

---

## 📊 Monitoring & Logging

### Log Management

```bash
# View RAG API logs
sudo journalctl -u rag-api -f

# View last 100 lines
sudo journalctl -u rag-api -n 100

# View Qdrant logs
sudo journalctl -u qdrant -f

# View Nginx access logs
sudo tail -f /var/log/nginx/rag-api-access.log

# View application logs
tail -f /var/log/rag-system/app.log
```

### Log Rotation

```bash
# Create logrotate configuration
sudo tee /etc/logrotate.d/rag-system > /dev/null <<EOF
/var/log/rag-system/*.log {
    daily
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 $USER $USER
    sharedscripts
    postrotate
        systemctl reload rag-api > /dev/null 2>&1 || true
    endscript
}
EOF
```

### Health Monitoring Script

```bash
# Create health check script
sudo tee /opt/rag-system/health-check.sh > /dev/null <<'EOF'
#!/bin/bash

# Check Qdrant
if ! curl -s http://localhost:6333/ > /dev/null; then
    echo "ALERT: Qdrant is down"
    sudo systemctl restart qdrant
fi

# Check RAG API
if ! curl -s http://localhost:8000/health > /dev/null; then
    echo "ALERT: RAG API is down"
    sudo systemctl restart rag-api
fi

# Check disk space
DISK_USAGE=$(df -h /var/lib/qdrant | awk 'NR==2 {print $5}' | sed 's/%//')
if [ $DISK_USAGE -gt 80 ]; then
    echo "WARNING: Disk usage is at ${DISK_USAGE}%"
fi

echo "Health check completed at $(date)"
EOF

sudo chmod +x /opt/rag-system/health-check.sh

# Run every 5 minutes
(crontab -l 2>/dev/null; echo "*/5 * * * * /opt/rag-system/health-check.sh >> /var/log/rag-system/health.log 2>&1") | crontab -
```

---

## 🔒 Security Hardening

### 1. API Authentication

Add API key authentication:

```bash
# Generate API key
API_KEY=$(openssl rand -hex 32)
echo "API_KEY=$API_KEY" | sudo tee -a /opt/rag-system/reference_implementation/.env

# Restart service
sudo systemctl restart rag-api
```

Update clients to include API key:
```bash
curl -X POST "http://your-server/query" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "test"}'
```

### 2. Restrict Qdrant Access

```bash
# Bind Qdrant to localhost only
# Edit /etc/systemd/system/qdrant.service
sudo systemctl edit qdrant --full

# Add to ExecStart:
# ExecStart=/opt/qdrant --storage-path /var/lib/qdrant/storage --host 127.0.0.1

sudo systemctl daemon-reload
sudo systemctl restart qdrant
```

### 3. Enable SELinux/AppArmor (Production)

```bash
# RHEL/Rocky: Enable SELinux
sudo setenforce 1

# Ubuntu: Enable AppArmor
sudo systemctl enable apparmor
sudo systemctl start apparmor
```

---

## 💾 Backup & Recovery

### Backup Script

```bash
sudo tee /opt/rag-system/backup.sh > /dev/null <<'EOF'
#!/bin/bash
set -e

BACKUP_DIR="/var/backups/rag-system"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

# Backup Qdrant data
echo "Backing up Qdrant..."
tar -czf "$BACKUP_DIR/qdrant_${TIMESTAMP}.tar.gz" -C /var/lib/qdrant storage

# Backup Neo4j (if installed)
if systemctl is-active --quiet neo4j; then
    echo "Backing up Neo4j..."
    sudo neo4j-admin dump --database=neo4j --to="$BACKUP_DIR/neo4j_${TIMESTAMP}.dump"
fi

# Backup configuration
echo "Backing up config..."
tar -czf "$BACKUP_DIR/config_${TIMESTAMP}.tar.gz" /opt/rag-system/reference_implementation/.env

# Keep only last 7 days
find "$BACKUP_DIR" -type f -mtime +7 -delete

echo "Backup completed: $BACKUP_DIR"
EOF

sudo chmod +x /opt/rag-system/backup.sh

# Schedule daily backups at 1 AM
(crontab -l 2>/dev/null; echo "0 1 * * * /opt/rag-system/backup.sh >> /var/log/rag-system/backup.log 2>&1") | crontab -
```

### Restore Procedure

```bash
# Stop services
sudo systemctl stop rag-api qdrant neo4j

# Restore Qdrant
rm -rf /var/lib/qdrant/storage
tar -xzf /var/backups/rag-system/qdrant_TIMESTAMP.tar.gz -C /var/lib/qdrant

# Restore Neo4j
sudo neo4j-admin load --from=/var/backups/rag-system/neo4j_TIMESTAMP.dump --database=neo4j --force

# Restore config
tar -xzf /var/backups/rag-system/config_TIMESTAMP.tar.gz -C /

# Start services
sudo systemctl start qdrant neo4j rag-api
```

---

## 🧪 Testing Installation

```bash
# Test Qdrant
curl http://localhost:6333/

# Test RAG API health
curl http://localhost:8000/health

# Test query endpoint
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "test query", "top_k": 5}'

# Check stats
curl http://localhost:8000/stats
```

---

## 🔧 Troubleshooting

### Qdrant won't start

```bash
# Check logs
sudo journalctl -u qdrant -n 50

# Check permissions
ls -la /var/lib/qdrant

# Reset data (WARNING: deletes all data)
sudo systemctl stop qdrant
rm -rf /var/lib/qdrant/storage/*
sudo systemctl start qdrant
```

### RAG API fails to start

```bash
# Check logs
sudo journalctl -u rag-api -n 50

# Verify Python dependencies
cd /opt/rag-system/reference_implementation
source venv/bin/activate
pip check

# Test manually
python api/server.py
```

### High memory usage

```bash
# Check process memory
ps aux | grep -E 'qdrant|uvicorn'

# Limit Qdrant memory in systemd
sudo systemctl edit qdrant

# Add:
[Service]
MemoryLimit=2G

sudo systemctl daemon-reload
sudo systemctl restart qdrant
```

---

## 📈 Performance Tuning

### Qdrant Optimization

```bash
# Create Qdrant config file
sudo mkdir -p /etc/qdrant
sudo tee /etc/qdrant/config.yaml > /dev/null <<EOF
storage:
  storage_path: /var/lib/qdrant/storage

service:
  host: 0.0.0.0
  http_port: 6333
  grpc_port: 6334

# Performance settings
cluster:
  enabled: false

log_level: INFO
EOF

# Update systemd service to use config
sudo systemctl edit qdrant --full
# Change ExecStart to:
# ExecStart=/opt/qdrant --config-path /etc/qdrant/config.yaml
```

### FastAPI Workers

```bash
# Adjust workers based on CPU cores
# Edit /etc/systemd/system/rag-api.service
# Change --workers based on: (2 x num_cores) + 1

# For 4-core VM:
ExecStart=.../uvicorn api.server:app --host 0.0.0.0 --port 8000 --workers 9

sudo systemctl daemon-reload
sudo systemctl restart rag-api
```

---

## 📊 Monitoring with Prometheus (Optional)

```bash
# Install Prometheus
wget https://github.com/prometheus/prometheus/releases/download/v2.48.0/prometheus-2.48.0.linux-amd64.tar.gz
tar -xzf prometheus-2.48.0.linux-amd64.tar.gz
sudo mv prometheus-2.48.0.linux-amd64 /opt/prometheus

# Configure Prometheus to scrape RAG API
sudo tee /opt/prometheus/prometheus.yml > /dev/null <<EOF
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'rag-api'
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
EOF

# Create systemd service
sudo tee /etc/systemd/system/prometheus.service > /dev/null <<EOF
[Unit]
Description=Prometheus
After=network.target

[Service]
Type=simple
ExecStart=/opt/prometheus/prometheus --config.file=/opt/prometheus/prometheus.yml
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl start prometheus
sudo systemctl enable prometheus
```

---

## 🌐 Multi-VM Deployment (Production)

For high-availability, separate services across VMs:

**VM 1: Qdrant (Vector DB)**
- 4 vCPU, 8 GB RAM
- Install only Qdrant
- Bind to private network IP

**VM 2: Neo4j (Graph DB)**
- 2 vCPU, 4 GB RAM
- Install only Neo4j
- Bind to private network IP

**VM 3-N: RAG API Servers**
- 2 vCPU, 4 GB RAM each
- Install only RAG API
- Connect to Qdrant and Neo4j via private IPs
- Load balance with Nginx or cloud LB

**VM: Load Balancer**
- 1 vCPU, 2 GB RAM
- Nginx reverse proxy
- SSL termination

---

## 💰 Cost Estimates (Monthly)

**Single VM Deployment:**
- 1x VM (4 vCPU, 8 GB RAM): $40-80
- API usage (1K queries/day): $210-900
- **Total: $250-980/month**

**Multi-VM Production:**
- Qdrant VM: $60
- Neo4j VM: $40
- 2x API VMs: $80
- Load Balancer VM: $20
- **Total Infrastructure: $200/month**
- **+ API usage: $210-900/month**
- **Grand Total: $410-1,100/month**

---

**Installation Complete!** 🎉

Your RAG system is now running natively on VM(s) without Docker.

Access the API at: `http://your-server-ip:8000`
API docs at: `http://your-server-ip:8000/docs`
