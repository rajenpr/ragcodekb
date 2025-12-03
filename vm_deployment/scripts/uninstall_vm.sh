#!/bin/bash
################################################################################
# RAG System VM Uninstallation Script
################################################################################

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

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

echo "========================================"
echo "  RAG System Uninstallation"
echo "========================================"
echo

print_warn "This will remove all RAG system components"
read -p "Are you sure? (yes/NO): " CONFIRM

if [ "$CONFIRM" != "yes" ]; then
    print_info "Uninstallation cancelled"
    exit 0
fi

check_root

# Stop services
print_info "Stopping services..."
systemctl stop rag-api || true
systemctl stop qdrant || true
systemctl stop neo4j || true

# Disable services
print_info "Disabling services..."
systemctl disable rag-api || true
systemctl disable qdrant || true
systemctl disable neo4j || true

# Remove systemd service files
print_info "Removing systemd services..."
rm -f /etc/systemd/system/rag-api.service
rm -f /etc/systemd/system/qdrant.service
systemctl daemon-reload

# Remove application
print_info "Removing application files..."
rm -rf /opt/rag-system
rm -f /opt/qdrant

# Ask about data removal
read -p "Remove Qdrant data? This cannot be undone! (yes/NO): " REMOVE_DATA
if [ "$REMOVE_DATA" = "yes" ]; then
    print_warn "Removing Qdrant data..."
    rm -rf /var/lib/qdrant
else
    print_info "Keeping Qdrant data in /var/lib/qdrant"
fi

# Ask about log removal
read -p "Remove logs? (yes/NO): " REMOVE_LOGS
if [ "$REMOVE_LOGS" = "yes" ]; then
    print_info "Removing logs..."
    rm -rf /var/log/rag-system
else
    print_info "Keeping logs in /var/log/rag-system"
fi

# Ask about backup removal
read -p "Remove backups? (yes/NO): " REMOVE_BACKUPS
if [ "$REMOVE_BACKUPS" = "yes" ]; then
    print_info "Removing backups..."
    rm -rf /var/backups/rag-system
else
    print_info "Keeping backups in /var/backups/rag-system"
fi

# Remove Nginx configuration
if [ -f /etc/nginx/sites-available/rag-api ]; then
    print_info "Removing Nginx configuration..."
    rm -f /etc/nginx/sites-available/rag-api
    rm -f /etc/nginx/sites-enabled/rag-api
    nginx -t && systemctl reload nginx
fi

# Remove crontabs
print_info "Removing crontab entries..."
(crontab -l 2>/dev/null | grep -v "/opt/rag-system") | crontab - || true

echo
print_info "Uninstallation complete!"
echo
echo "Note: Neo4j and system packages were not removed."
echo "To remove them manually:"
echo "  sudo apt remove neo4j  # Ubuntu/Debian"
echo "  sudo dnf remove neo4j  # RHEL/Rocky"
echo
