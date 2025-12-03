# VM Deployment Resources

This directory contains all the scripts and configuration files needed for deploying the RAG system directly on Linux VMs (without Docker).

## 📂 Directory Structure

```
vm_deployment/
├── scripts/
│   ├── install_vm.sh          # Automated installation script
│   ├── uninstall_vm.sh        # Uninstallation script
│   └── health_monitor.sh      # Health monitoring script
├── systemd/
│   ├── rag-api.service        # RAG API systemd service
│   └── qdrant.service         # Qdrant systemd service
├── nginx/
│   └── rag-api.conf           # Nginx reverse proxy config
└── README.md                   # This file
```

## 🚀 Quick Start

### Automated Installation

```bash
# Download and run installation script
curl -O https://raw.githubusercontent.com/your-org/ragcodekb/main/vm_deployment/scripts/install_vm.sh
chmod +x install_vm.sh
sudo ./install_vm.sh
```

The script will:
1. ✅ Detect your OS (Ubuntu/Debian/RHEL/Rocky)
2. ✅ Install all system dependencies
3. ✅ Install and configure Qdrant
4. ✅ Optionally install Neo4j
5. ✅ Set up the RAG application
6. ✅ Create systemd services
7. ✅ Configure Nginx (optional)
8. ✅ Set up firewall rules
9. ✅ Create backup scripts

**Installation time:** ~10-15 minutes on a fresh VM

---

## 📋 Manual Installation

See the [VM_DEPLOYMENT_GUIDE.md](../VM_DEPLOYMENT_GUIDE.md) for detailed step-by-step instructions.

---

## 🗂️ Files Reference

### Scripts

#### `install_vm.sh`
**Purpose:** Fully automated installation of the RAG system

**Usage:**
```bash
sudo ./install_vm.sh
```

**What it installs:**
- Python 3.10+ and dependencies
- Qdrant vector database
- Neo4j graph database (optional)
- RAG application with virtual environment
- Systemd services
- Nginx reverse proxy (optional)
- Firewall rules
- Backup scripts

**Supported OS:**
- Ubuntu 20.04 LTS / 22.04 LTS
- Debian 11 / 12
- RHEL 8 / 9
- Rocky Linux 8 / 9
- Amazon Linux 2023

---

#### `uninstall_vm.sh`
**Purpose:** Complete removal of RAG system

**Usage:**
```bash
sudo ./uninstall_vm.sh
```

**What it removes:**
- All services (rag-api, qdrant)
- Application files (/opt/rag-system)
- Systemd service definitions
- Nginx configuration
- Crontab entries

**Options during uninstall:**
- Keep or remove Qdrant data
- Keep or remove logs
- Keep or remove backups

---

#### `health_monitor.sh`
**Purpose:** Automated health monitoring and auto-recovery

**Features:**
- Checks Qdrant availability
- Checks RAG API health
- Monitors disk space usage
- Monitors memory and CPU
- Auto-restarts services if down
- Email alerts (configurable)

**Usage:**
```bash
# Manual run
/opt/rag-system/health_monitor.sh

# View health log
tail -f /var/log/rag-system/health.log
```

**Automatic scheduling:**
The installation script adds this to crontab to run every 5 minutes:
```
*/5 * * * * /opt/rag-system/health_monitor.sh
```

**Configuration:**
Edit the script to customize:
- `DISK_THRESHOLD` (default: 80%)
- `MEMORY_THRESHOLD` (default: 85%)
- `CPU_THRESHOLD` (default: 90%)
- `ALERT_EMAIL` (for email notifications)
- `ALERT_ENABLED` (true/false)

---

### Systemd Services

#### `rag-api.service`
**Purpose:** Manages the RAG API server

**Installation:**
```bash
sudo cp systemd/rag-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable rag-api
sudo systemctl start rag-api
```

**Management:**
```bash
# Start
sudo systemctl start rag-api

# Stop
sudo systemctl stop rag-api

# Restart
sudo systemctl restart rag-api

# Status
sudo systemctl status rag-api

# Logs
sudo journalctl -u rag-api -f
```

**Configuration:**
- Workers: 4 (adjustable in ExecStart)
- Port: 8000
- Logs: /var/log/rag-system/
- Environment: Loaded from .env file
- Auto-restart: On failure
- Memory limit: 4GB

---

#### `qdrant.service`
**Purpose:** Manages Qdrant vector database

**Installation:**
```bash
sudo cp systemd/qdrant.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable qdrant
sudo systemctl start qdrant
```

**Management:**
```bash
# Start
sudo systemctl start qdrant

# Stop
sudo systemctl stop qdrant

# Restart
sudo systemctl restart qdrant

# Status
sudo systemctl status qdrant

# Logs
sudo journalctl -u qdrant -f
```

**Configuration:**
- HTTP Port: 6333
- gRPC Port: 6334
- Listen: 127.0.0.1 (localhost only, for security)
- Storage: /var/lib/qdrant/storage
- Memory limit: 4GB

---

### Nginx Configuration

#### `rag-api.conf`
**Purpose:** Nginx reverse proxy for production deployment

**Features:**
- HTTPS/SSL termination
- HTTP to HTTPS redirect
- Load balancing (for multiple API instances)
- Request size limits
- Timeouts for long queries
- Security headers
- Access logging
- Health check endpoint (no logging)
- Metrics endpoint (restricted access)

**Installation:**
```bash
# Copy configuration
sudo cp nginx/rag-api.conf /etc/nginx/sites-available/rag-api

# Edit and update domain name
sudo nano /etc/nginx/sites-available/rag-api
# Change: server_name your-domain.com;

# Enable site
sudo ln -s /etc/nginx/sites-available/rag-api /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Reload Nginx
sudo systemctl reload nginx
```

**SSL Certificate (Let's Encrypt):**
```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx  # Ubuntu/Debian

# Get certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal (already configured by certbot)
```

**Load Balancing:**
To add multiple API instances, edit the upstream block:
```nginx
upstream rag_backend {
    server 127.0.0.1:8000;
    server 127.0.0.1:8001;
    server 127.0.0.1:8002;
    keepalive 32;
}
```

---

## 🔧 Common Tasks

### Adding a New API Instance (Horizontal Scaling)

```bash
# 1. Copy the service file
sudo cp /etc/systemd/system/rag-api.service /etc/systemd/system/rag-api-2.service

# 2. Edit the new service
sudo nano /etc/systemd/system/rag-api-2.service

# Change the port:
# ExecStart=.../uvicorn api.server:app --host 0.0.0.0 --port 8001 ...

# 3. Start the new instance
sudo systemctl daemon-reload
sudo systemctl enable rag-api-2
sudo systemctl start rag-api-2

# 4. Update Nginx upstream (see Nginx section above)

# 5. Reload Nginx
sudo systemctl reload nginx
```

---

### Updating the Application

```bash
# 1. Stop the service
sudo systemctl stop rag-api

# 2. Update code
cd /opt/rag-system
sudo -u raguser git pull

# 3. Update dependencies (if needed)
cd reference_implementation
source venv/bin/activate
pip install -r requirements.txt

# 4. Restart service
sudo systemctl start rag-api

# 5. Verify
curl http://localhost:8000/health
```

---

### Re-indexing the Codebase

```bash
cd /opt/rag-system/reference_implementation
source venv/bin/activate

# Full re-index
python ingestion/pipeline.py /path/to/scripts --recreate

# Incremental update (only modified files)
python ingestion/pipeline.py /path/to/scripts
```

---

### Backing Up Data

```bash
# Manual backup
/opt/rag-system/backup.sh

# Verify backup
ls -lh /var/backups/rag-system/

# Restore from backup (see VM_DEPLOYMENT_GUIDE.md)
```

---

### Viewing Logs

```bash
# RAG API logs
sudo journalctl -u rag-api -f

# Last 100 lines
sudo journalctl -u rag-api -n 100

# Errors only
sudo journalctl -u rag-api -p err

# Application log file
tail -f /var/log/rag-system/app.log

# Qdrant logs
sudo journalctl -u qdrant -f

# Nginx access log
tail -f /var/log/nginx/rag-api-access.log

# Health monitoring log
tail -f /var/log/rag-system/health.log
```

---

## 🔒 Security Checklist

- [ ] Qdrant bound to localhost only (127.0.0.1)
- [ ] Neo4j bound to localhost or secured with password
- [ ] Firewall configured (only 22, 80, 443 open)
- [ ] HTTPS/SSL enabled with valid certificate
- [ ] Nginx security headers enabled
- [ ] API authentication enabled (if required)
- [ ] Regular backups configured
- [ ] Log rotation enabled
- [ ] File permissions set correctly
- [ ] SELinux/AppArmor enabled (production)

---

## 📊 Monitoring Checklist

- [ ] Health monitoring script running (cron)
- [ ] Log rotation configured
- [ ] Disk space alerts configured
- [ ] Service status monitoring
- [ ] Error rate tracking
- [ ] Resource usage monitoring (CPU/Memory)
- [ ] Backup verification

---

## 🆘 Troubleshooting

### Service Won't Start

```bash
# Check service status
sudo systemctl status rag-api

# Check logs
sudo journalctl -u rag-api -n 50

# Check configuration
cd /opt/rag-system/reference_implementation
source venv/bin/activate
python api/server.py  # Run manually to see errors
```

### High Memory Usage

```bash
# Check memory usage
free -h
ps aux --sort=-%mem | head -10

# Restart services to free memory
sudo systemctl restart rag-api
sudo systemctl restart qdrant
```

### Slow Query Response

```bash
# Check Qdrant performance
curl http://localhost:6333/collections/legacy_code_chunks

# Check API workers
ps aux | grep uvicorn

# Increase workers in systemd service
sudo systemctl edit rag-api
# Change --workers value
```

---

## 📚 Additional Resources

- **VM Deployment Guide:** [VM_DEPLOYMENT_GUIDE.md](../VM_DEPLOYMENT_GUIDE.md)
- **System Design:** [LEGACY_CODE_RAG_SYSTEM_DESIGN.md](../LEGACY_CODE_RAG_SYSTEM_DESIGN.md)
- **Features & Examples:** [FEATURES_AND_EXAMPLES.md](../FEATURES_AND_EXAMPLES.md)
- **API Documentation:** http://your-server:8000/docs

---

## 💡 Tips

1. **Always test in staging first** before deploying to production
2. **Monitor logs** for the first few hours after deployment
3. **Set up automated backups** immediately after installation
4. **Configure email alerts** in health_monitor.sh
5. **Use HTTPS** in production (Let's Encrypt is free!)
6. **Keep your API key secure** - never commit it to git
7. **Monitor costs** via Portkey dashboard
8. **Scale horizontally** by adding more API instances

---

**Questions?** See the full documentation or open an issue on GitHub.
