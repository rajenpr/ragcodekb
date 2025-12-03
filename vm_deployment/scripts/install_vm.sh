#!/bin/bash
################################################################################
# RAG System VM Installation Script
# Supports: Ubuntu 20.04+, Debian 11+, RHEL 8+, Rocky Linux 8+
################################################################################

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
INSTALL_DIR="/opt/rag-system"
LOG_DIR="/var/log/rag-system"
DATA_DIR="/var/lib/qdrant"
BACKUP_DIR="/var/backups/rag-system"
QDRANT_VERSION="v1.7.4"
PYTHON_VERSION="3.10"

# Functions
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_root() {
    if [ "$EUID" -ne 0 ]; then
        print_error "Please run as root or with sudo"
        exit 1
    fi
}

detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
        VER=$VERSION_ID
    else
        print_error "Cannot detect operating system"
        exit 1
    fi
    print_info "Detected OS: $OS $VER"
}

install_dependencies() {
    print_info "Installing system dependencies..."

    case $OS in
        ubuntu|debian)
            apt update
            apt install -y \
                python${PYTHON_VERSION} \
                python${PYTHON_VERSION}-venv \
                python3-pip \
                git \
                curl \
                wget \
                build-essential \
                libpq-dev \
                nginx \
                openjdk-17-jdk \
                unzip \
                tar
            ;;
        rhel|rocky|centos|almalinux)
            dnf update -y
            dnf install -y \
                python${PYTHON_VERSION} \
                python3-pip \
                git \
                curl \
                wget \
                gcc \
                gcc-c++ \
                postgresql-devel \
                nginx \
                java-17-openjdk \
                unzip \
                tar
            ;;
        *)
            print_error "Unsupported OS: $OS"
            exit 1
            ;;
    esac

    print_info "✓ Dependencies installed"
}

install_qdrant() {
    print_info "Installing Qdrant Vector Database..."

    # Download Qdrant binary
    cd /tmp
    wget "https://github.com/qdrant/qdrant/releases/download/${QDRANT_VERSION}/qdrant-x86_64-unknown-linux-gnu.tar.gz"
    tar -xzf qdrant-x86_64-unknown-linux-gnu.tar.gz

    # Install binary
    mv qdrant /opt/qdrant
    chmod +x /opt/qdrant

    # Create data directory
    mkdir -p $DATA_DIR/storage
    chown -R $SUDO_USER:$SUDO_USER $DATA_DIR

    # Create systemd service
    cat > /etc/systemd/system/qdrant.service <<EOF
[Unit]
Description=Qdrant Vector Database
After=network.target

[Service]
Type=simple
User=$SUDO_USER
WorkingDirectory=$DATA_DIR
ExecStart=/opt/qdrant --storage-path $DATA_DIR/storage --host 127.0.0.1
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

    # Start Qdrant
    systemctl daemon-reload
    systemctl enable qdrant
    systemctl start qdrant

    # Wait for Qdrant to start
    sleep 5

    # Verify
    if curl -s http://localhost:6333/ > /dev/null; then
        print_info "✓ Qdrant installed and running"
    else
        print_error "Qdrant installation failed"
        exit 1
    fi
}

install_neo4j() {
    print_info "Installing Neo4j (optional)..."
    read -p "Install Neo4j for dependency tracking? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        print_warn "Skipping Neo4j installation"
        return
    fi

    case $OS in
        ubuntu|debian)
            # Add Neo4j repository
            wget -O - https://debian.neo4j.com/neotechnology.gpg.key | apt-key add -
            echo 'deb https://debian.neo4j.com stable latest' > /etc/apt/sources.list.d/neo4j.list
            apt update
            apt install -y neo4j
            ;;
        rhel|rocky|centos|almalinux)
            # Manual installation for RHEL
            cd /tmp
            wget https://dist.neo4j.org/neo4j-community-5.14.0-unix.tar.gz
            tar -xzf neo4j-community-5.14.0-unix.tar.gz
            mv neo4j-community-5.14.0 /opt/neo4j
            ln -s /opt/neo4j/bin/neo4j /usr/local/bin/neo4j
            ;;
    esac

    # Set initial password
    read -sp "Set Neo4j password: " NEO4J_PASSWORD
    echo
    neo4j-admin set-initial-password "$NEO4J_PASSWORD"

    # Start Neo4j
    systemctl enable neo4j
    systemctl start neo4j

    print_info "✓ Neo4j installed"
}

setup_rag_application() {
    print_info "Setting up RAG application..."

    # Create installation directory
    mkdir -p $INSTALL_DIR
    chown $SUDO_USER:$SUDO_USER $INSTALL_DIR

    # Clone repository
    cd $INSTALL_DIR
    if [ -d ".git" ]; then
        print_warn "Repository already exists, pulling latest changes..."
        sudo -u $SUDO_USER git pull
    else
        print_info "Cloning repository..."
        read -p "Enter Git repository URL [https://github.com/your-org/ragcodekb.git]: " REPO_URL
        REPO_URL=${REPO_URL:-https://github.com/your-org/ragcodekb.git}
        sudo -u $SUDO_USER git clone "$REPO_URL" .
    fi

    cd reference_implementation

    # Create virtual environment
    print_info "Creating Python virtual environment..."
    sudo -u $SUDO_USER python${PYTHON_VERSION} -m venv venv

    # Install Python dependencies
    print_info "Installing Python dependencies..."
    sudo -u $SUDO_USER venv/bin/pip install --upgrade pip
    sudo -u $SUDO_USER venv/bin/pip install -r requirements.txt

    # Create environment file
    if [ ! -f .env ]; then
        cp .env.example .env
        print_warn "Please edit $INSTALL_DIR/reference_implementation/.env and add your PORTKEY_API_KEY"

        # Prompt for Portkey API key
        read -sp "Enter Portkey API Key (or press Enter to configure later): " PORTKEY_KEY
        echo
        if [ ! -z "$PORTKEY_KEY" ]; then
            sed -i "s/PORTKEY_API_KEY=.*/PORTKEY_API_KEY=$PORTKEY_KEY/" .env
            print_info "✓ Portkey API key configured"
        fi

        # Prompt for scripts directory
        read -p "Enter path to your legacy scripts directory: " SCRIPTS_DIR
        if [ ! -z "$SCRIPTS_DIR" ]; then
            sed -i "s|SCRIPTS_DIRECTORY=.*|SCRIPTS_DIRECTORY=$SCRIPTS_DIR|" .env
        fi
    fi

    # Create log directory
    mkdir -p $LOG_DIR
    chown $SUDO_USER:$SUDO_USER $LOG_DIR

    print_info "✓ RAG application setup complete"
}

create_systemd_service() {
    print_info "Creating systemd service for RAG API..."

    cat > /etc/systemd/system/rag-api.service <<EOF
[Unit]
Description=Legacy Code RAG API Service
After=network.target qdrant.service
Wants=qdrant.service

[Service]
Type=simple
User=$SUDO_USER
WorkingDirectory=$INSTALL_DIR/reference_implementation
Environment="PATH=$INSTALL_DIR/reference_implementation/venv/bin"
EnvironmentFile=$INSTALL_DIR/reference_implementation/.env
ExecStart=$INSTALL_DIR/reference_implementation/venv/bin/uvicorn api.server:app --host 0.0.0.0 --port 8000 --workers 4
Restart=on-failure
RestartSec=10
StandardOutput=append:$LOG_DIR/app.log
StandardError=append:$LOG_DIR/error.log

# Security settings
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable rag-api

    print_info "✓ Systemd service created"
}

configure_nginx() {
    print_info "Configuring Nginx reverse proxy..."

    read -p "Configure Nginx reverse proxy? (Y/n): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Nn]$ ]]; then
        read -p "Enter your domain name (or IP address): " DOMAIN
        DOMAIN=${DOMAIN:-localhost}

        cat > /etc/nginx/sites-available/rag-api <<EOF
upstream rag_backend {
    server 127.0.0.1:8000;
}

server {
    listen 80;
    server_name $DOMAIN;

    # Logging
    access_log /var/log/nginx/rag-api-access.log;
    error_log /var/log/nginx/rag-api-error.log;

    # Request size limit
    client_max_body_size 10M;

    location / {
        proxy_pass http://rag_backend;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        # Timeouts
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    location /health {
        proxy_pass http://rag_backend/health;
        access_log off;
    }
}
EOF

        # Enable site
        ln -sf /etc/nginx/sites-available/rag-api /etc/nginx/sites-enabled/
        nginx -t && systemctl reload nginx

        print_info "✓ Nginx configured for $DOMAIN"
    fi
}

configure_firewall() {
    print_info "Configuring firewall..."

    if command -v ufw &> /dev/null; then
        # UFW (Ubuntu/Debian)
        ufw allow 22/tcp
        ufw allow 80/tcp
        ufw allow 443/tcp
        ufw --force enable
        print_info "✓ UFW configured"
    elif command -v firewall-cmd &> /dev/null; then
        # Firewalld (RHEL/Rocky)
        firewall-cmd --permanent --add-service=ssh
        firewall-cmd --permanent --add-service=http
        firewall-cmd --permanent --add-service=https
        firewall-cmd --reload
        print_info "✓ Firewalld configured"
    else
        print_warn "No firewall detected, skipping firewall configuration"
    fi
}

create_backup_script() {
    print_info "Creating backup script..."

    mkdir -p $BACKUP_DIR

    cat > $INSTALL_DIR/backup.sh <<'EOF'
#!/bin/bash
set -e

BACKUP_DIR="/var/backups/rag-system"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

# Backup Qdrant data
echo "Backing up Qdrant..."
tar -czf "$BACKUP_DIR/qdrant_${TIMESTAMP}.tar.gz" -C /var/lib/qdrant storage

# Backup configuration
echo "Backing up config..."
tar -czf "$BACKUP_DIR/config_${TIMESTAMP}.tar.gz" /opt/rag-system/reference_implementation/.env

# Keep only last 7 days
find "$BACKUP_DIR" -type f -mtime +7 -delete

echo "Backup completed: $BACKUP_DIR"
EOF

    chmod +x $INSTALL_DIR/backup.sh

    # Add to crontab
    (sudo -u $SUDO_USER crontab -l 2>/dev/null; echo "0 1 * * * $INSTALL_DIR/backup.sh >> $LOG_DIR/backup.log 2>&1") | sudo -u $SUDO_USER crontab -

    print_info "✓ Backup script created (runs daily at 1 AM)"
}

start_services() {
    print_info "Starting services..."

    systemctl start rag-api

    # Wait for service to start
    sleep 5

    # Verify
    if systemctl is-active --quiet rag-api; then
        print_info "✓ RAG API service started"
    else
        print_error "Failed to start RAG API service"
        journalctl -u rag-api -n 20
        exit 1
    fi
}

print_summary() {
    echo
    echo "========================================"
    print_info "Installation Complete!"
    echo "========================================"
    echo
    echo "Services:"
    echo "  Qdrant:  http://localhost:6333"
    echo "  RAG API: http://localhost:8000"
    echo "  API Docs: http://localhost:8000/docs"
    echo
    echo "Service Management:"
    echo "  sudo systemctl status rag-api"
    echo "  sudo systemctl restart rag-api"
    echo "  sudo journalctl -u rag-api -f"
    echo
    echo "Configuration:"
    echo "  $INSTALL_DIR/reference_implementation/.env"
    echo
    echo "Logs:"
    echo "  $LOG_DIR/app.log"
    echo "  $LOG_DIR/error.log"
    echo
    echo "Next Steps:"
    echo "  1. Edit .env file and configure PORTKEY_API_KEY"
    echo "  2. Run ingestion: cd $INSTALL_DIR/reference_implementation && source venv/bin/activate && python ingestion/pipeline.py /path/to/scripts"
    echo "  3. Test API: curl http://localhost:8000/health"
    echo
    if [ ! -z "$PORTKEY_KEY" ]; then
        print_info "PORTKEY_API_KEY already configured, you can skip step 1"
    else
        print_warn "Don't forget to add PORTKEY_API_KEY to .env file!"
    fi
    echo
}

# Main installation flow
main() {
    echo "========================================"
    echo "  RAG System VM Installation"
    echo "========================================"
    echo

    check_root
    detect_os
    install_dependencies
    install_qdrant
    install_neo4j
    setup_rag_application
    create_systemd_service
    configure_nginx
    configure_firewall
    create_backup_script
    start_services
    print_summary
}

# Run installation
main
