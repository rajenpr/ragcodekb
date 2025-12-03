#!/bin/bash
################################################################################
# RAG System Health Monitoring Script
# Run via cron every 5 minutes: */5 * * * * /opt/rag-system/health_monitor.sh
################################################################################

LOG_FILE="/var/log/rag-system/health.log"
ALERT_EMAIL="admin@example.com"  # Change this
ALERT_ENABLED=false  # Set to true to enable email alerts

# Thresholds
DISK_THRESHOLD=80
MEMORY_THRESHOLD=85
CPU_THRESHOLD=90

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
}

send_alert() {
    local message=$1
    log "ALERT: $message"

    if [ "$ALERT_ENABLED" = true ]; then
        echo "$message" | mail -s "RAG System Alert" "$ALERT_EMAIL"
    fi
}

# Check Qdrant
check_qdrant() {
    if ! curl -sf http://localhost:6333/ > /dev/null 2>&1; then
        send_alert "Qdrant is not responding, attempting restart..."
        systemctl restart qdrant
        sleep 5

        if ! curl -sf http://localhost:6333/ > /dev/null 2>&1; then
            send_alert "Failed to restart Qdrant!"
            return 1
        else
            log "Qdrant restarted successfully"
        fi
    else
        log "Qdrant: OK"
    fi
    return 0
}

# Check RAG API
check_rag_api() {
    if ! curl -sf http://localhost:8000/health > /dev/null 2>&1; then
        send_alert "RAG API is not responding, attempting restart..."
        systemctl restart rag-api
        sleep 5

        if ! curl -sf http://localhost:8000/health > /dev/null 2>&1; then
            send_alert "Failed to restart RAG API!"
            return 1
        else
            log "RAG API restarted successfully"
        fi
    else
        log "RAG API: OK"
    fi
    return 0
}

# Check disk space
check_disk_space() {
    local usage=$(df -h /var/lib/qdrant | awk 'NR==2 {print $5}' | sed 's/%//')

    if [ "$usage" -gt "$DISK_THRESHOLD" ]; then
        send_alert "Disk usage is at ${usage}% (threshold: ${DISK_THRESHOLD}%)"
        return 1
    else
        log "Disk usage: ${usage}% (OK)"
    fi
    return 0
}

# Check memory usage
check_memory() {
    local usage=$(free | grep Mem | awk '{printf "%.0f", $3/$2 * 100}')

    if [ "$usage" -gt "$MEMORY_THRESHOLD" ]; then
        send_alert "Memory usage is at ${usage}% (threshold: ${MEMORY_THRESHOLD}%)"
        return 1
    else
        log "Memory usage: ${usage}% (OK)"
    fi
    return 0
}

# Check CPU usage (5 minute average)
check_cpu() {
    local usage=$(top -bn2 -d 0.5 | grep '^%Cpu' | tail -n 1 | awk '{print 100-$8}' | cut -d. -f1)

    if [ "$usage" -gt "$CPU_THRESHOLD" ]; then
        send_alert "CPU usage is at ${usage}% (threshold: ${CPU_THRESHOLD}%)"
        return 1
    else
        log "CPU usage: ${usage}% (OK)"
    fi
    return 0
}

# Check log file sizes
check_log_sizes() {
    local log_size=$(du -sm /var/log/rag-system | awk '{print $1}')

    if [ "$log_size" -gt 1000 ]; then
        log "WARNING: Log files exceed 1GB, consider rotation"
    else
        log "Log size: ${log_size}MB (OK)"
    fi
}

# Check for errors in recent logs
check_recent_errors() {
    local error_count=$(journalctl -u rag-api --since "5 minutes ago" | grep -ic "error\|exception\|failed" || echo 0)

    if [ "$error_count" -gt 10 ]; then
        send_alert "High error rate detected: $error_count errors in last 5 minutes"
        return 1
    elif [ "$error_count" -gt 0 ]; then
        log "Recent errors: $error_count (within normal range)"
    fi
    return 0
}

# Check Qdrant collection status
check_qdrant_collections() {
    local collections=$(curl -sf http://localhost:6333/collections | grep -o '"points_count":[0-9]*' | grep -o '[0-9]*' || echo 0)

    if [ "$collections" -eq 0 ]; then
        log "WARNING: No data in Qdrant collections"
    else
        log "Qdrant collections: ${collections} points indexed"
    fi
}

# Main health check
main() {
    log "=== Health Check Started ==="

    check_qdrant
    check_rag_api
    check_disk_space
    check_memory
    check_cpu
    check_log_sizes
    check_recent_errors
    check_qdrant_collections

    log "=== Health Check Completed ==="
    echo "" >> "$LOG_FILE"  # Empty line separator
}

# Run health checks
main
