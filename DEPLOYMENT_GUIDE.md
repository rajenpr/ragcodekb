# Legacy Code RAG System - Deployment Guide

## 🎯 Overview

This guide provides step-by-step instructions for deploying the Legacy Code RAG system in production.

## 📋 Deployment Checklist

### Phase 1: Infrastructure Setup (Day 1)

- [ ] **Provision Infrastructure**
  - [ ] Qdrant server (Docker or cloud)
  - [ ] Neo4j Community Edition (optional)
  - [ ] Application server (2 vCPU, 4GB RAM minimum)

- [ ] **Configure API Keys**
  - [ ] Obtain Portkey API key
  - [ ] Set up environment variables
  - [ ] Test API connectivity

- [ ] **Network Configuration**
  - [ ] Open required ports (6333, 8000, 7474, 7687)
  - [ ] Configure firewall rules
  - [ ] Set up SSL/TLS certificates (production)

### Phase 2: Data Ingestion (Day 2-3)

- [ ] **Prepare Codebase**
  - [ ] Clone/download legacy scripts
  - [ ] Organize by project/service
  - [ ] Document known dependencies

- [ ] **Run Ingestion Pipeline**
  ```bash
  cd reference_implementation
  python ingestion/pipeline.py /path/to/scripts \
    --qdrant-url http://your-qdrant-server:6333 \
    --collection production_code_chunks \
    --recursive
  ```

- [ ] **Verify Ingestion**
  ```bash
  curl http://your-api-server:8000/stats
  ```

### Phase 3: API Deployment (Day 3)

- [ ] **Deploy API Server**
  ```bash
  docker-compose up -d rag_api
  ```

- [ ] **Configure Monitoring**
  - [ ] Set up health check alerts
  - [ ] Configure logging (CloudWatch/ELK/Datadog)
  - [ ] Set up cost monitoring for Portkey usage

- [ ] **Test Endpoints**
  ```bash
  # Health check
  curl http://your-api-server:8000/health

  # Test query
  curl -X POST http://your-api-server:8000/query \
    -H "Content-Type: application/json" \
    -d '{"query": "test query", "top_k": 5}'
  ```

### Phase 4: Production Optimization (Week 2)

- [ ] **Performance Tuning**
  - [ ] Enable Redis caching for repeated queries
  - [ ] Optimize chunking parameters based on query patterns
  - [ ] Tune Qdrant HNSW parameters

- [ ] **Cost Optimization**
  - [ ] Implement LLM routing (Haiku for simple queries)
  - [ ] Set up query result caching
  - [ ] Monitor and optimize embedding batch sizes

- [ ] **Security Hardening**
  - [ ] Enable API authentication (JWT/API keys)
  - [ ] Implement rate limiting
  - [ ] Set up audit logging

---

## 🚀 Deployment Scenarios

### Scenario 1: Local Development

**Use Case:** Testing and development

```bash
# 1. Start services locally
docker-compose up -d qdrant

# 2. Set environment
export PORTKEY_API_KEY=your_key

# 3. Run API
python api/server.py
```

**Pros:** Fast iteration, no infrastructure costs
**Cons:** Not scalable, local storage only

---

### Scenario 2: Single-Server Production

**Use Case:** Small team (< 100 queries/day)

**Infrastructure:**
- 1x VM (4 vCPU, 8GB RAM)
- Docker Compose for orchestration
- Local Qdrant storage

```bash
# 1. SSH to server
ssh user@your-server

# 2. Clone repo
git clone https://github.com/your-org/rag-system.git
cd rag-system/reference_implementation

# 3. Configure
cp .env.example .env
nano .env  # Add PORTKEY_API_KEY

# 4. Deploy
docker-compose up -d

# 5. Ingest data
docker-compose exec rag_api python ingestion/pipeline.py /app/scripts
```

**Estimated Cost:** ~$50/month (VM) + API usage

---

### Scenario 3: Cloud Production (AWS)

**Use Case:** Enterprise deployment (> 1000 queries/day)

**Architecture:**
```
ALB → ECS Fargate (API) → Qdrant Cloud
                        → Neo4j AuraDB (optional)
```

**Steps:**

1. **Deploy Qdrant**
   ```bash
   # Option A: Qdrant Cloud (managed)
   # Sign up at https://cloud.qdrant.io

   # Option B: Self-hosted on EC2
   aws ec2 run-instances \
     --image-id ami-qdrant \
     --instance-type t3.medium \
     --key-name your-key
   ```

2. **Deploy API on ECS Fargate**
   ```bash
   # Build and push Docker image
   docker build -t your-repo/rag-api:latest .
   docker push your-repo/rag-api:latest

   # Deploy to ECS
   aws ecs create-service \
     --cluster rag-cluster \
     --service-name rag-api \
     --task-definition rag-api-task \
     --desired-count 2 \
     --load-balancer targetGroupArn=...,containerName=rag-api,containerPort=8000
   ```

3. **Configure Auto-Scaling**
   ```bash
   aws application-autoscaling register-scalable-target \
     --service-namespace ecs \
     --resource-id service/rag-cluster/rag-api \
     --scalable-dimension ecs:service:DesiredCount \
     --min-capacity 2 \
     --max-capacity 10
   ```

**Estimated Cost:**
- ECS Fargate (2 tasks): ~$70/month
- Qdrant Cloud (Starter): ~$95/month
- ALB: ~$20/month
- API usage (1000 queries/day): ~$900/month
- **Total: ~$1,085/month**

---

### Scenario 4: Kubernetes (GKE/EKS)

**Use Case:** Multi-region, high-availability

**Kubernetes Manifests:**

**1. Qdrant Deployment**
```yaml
# qdrant-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: qdrant
spec:
  replicas: 2
  selector:
    matchLabels:
      app: qdrant
  template:
    metadata:
      labels:
        app: qdrant
    spec:
      containers:
      - name: qdrant
        image: qdrant/qdrant:latest
        ports:
        - containerPort: 6333
        volumeMounts:
        - name: qdrant-storage
          mountPath: /qdrant/storage
      volumes:
      - name: qdrant-storage
        persistentVolumeClaim:
          claimName: qdrant-pvc
---
apiVersion: v1
kind: Service
metadata:
  name: qdrant-service
spec:
  selector:
    app: qdrant
  ports:
  - port: 6333
    targetPort: 6333
  type: LoadBalancer
```

**2. RAG API Deployment**
```yaml
# rag-api-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: rag-api
spec:
  replicas: 3
  selector:
    matchLabels:
      app: rag-api
  template:
    metadata:
      labels:
        app: rag-api
    spec:
      containers:
      - name: rag-api
        image: your-repo/rag-api:latest
        ports:
        - containerPort: 8000
        env:
        - name: PORTKEY_API_KEY
          valueFrom:
            secretKeyRef:
              name: portkey-secret
              key: api-key
        - name: QDRANT_URL
          value: "http://qdrant-service:6333"
        resources:
          requests:
            memory: "2Gi"
            cpu: "1"
          limits:
            memory: "4Gi"
            cpu: "2"
---
apiVersion: v1
kind: Service
metadata:
  name: rag-api-service
spec:
  selector:
    app: rag-api
  ports:
  - port: 80
    targetPort: 8000
  type: LoadBalancer
```

**Deploy:**
```bash
kubectl apply -f qdrant-deployment.yaml
kubectl apply -f rag-api-deployment.yaml

# Verify
kubectl get pods
kubectl get services
```

---

## 🔒 Security Best Practices

### 1. API Authentication

Add JWT authentication to FastAPI:

```python
# api/auth.py
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer()

async def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)):
    token = credentials.credentials
    if not verify_jwt(token):  # Implement JWT verification
        raise HTTPException(status_code=401, detail="Invalid token")
    return token

# In server.py
@app.post("/query")
async def query_codebase(request: QueryRequest, token: str = Depends(verify_token)):
    ...
```

### 2. Rate Limiting

```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@app.post("/query")
@limiter.limit("10/minute")
async def query_codebase(request: Request, ...):
    ...
```

### 3. Secrets Management

**AWS Secrets Manager:**
```python
import boto3

def get_portkey_key():
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId='prod/portkey-api-key')
    return response['SecretString']
```

**Kubernetes Secrets:**
```bash
kubectl create secret generic portkey-secret \
  --from-literal=api-key=your_portkey_key
```

---

## 📊 Monitoring Setup

### 1. Application Metrics

**Prometheus + Grafana:**

```python
# Add to server.py
from prometheus_client import Counter, Histogram, make_asgi_app

query_counter = Counter('rag_queries_total', 'Total RAG queries', ['query_type'])
query_latency = Histogram('rag_query_duration_seconds', 'Query latency')

@app.post("/query")
async def query_codebase(request: QueryRequest):
    with query_latency.time():
        result = rag_engine.query(...)
        query_counter.labels(query_type=result['metadata']['query_type']).inc()
        return result

# Mount Prometheus metrics
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)
```

### 2. Cost Tracking

**Portkey Dashboard:**
- Monitor token usage per model
- Set up budget alerts
- Track query costs by endpoint

**Custom Logging:**
```python
import logging

logger = logging.getLogger("rag_costs")

def log_query_cost(model, input_tokens, output_tokens, cost):
    logger.info({
        "event": "llm_query",
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,
        "timestamp": datetime.utcnow().isoformat()
    })
```

### 3. Alert Configuration

**CloudWatch Alarms (AWS):**
```bash
aws cloudwatch put-metric-alarm \
  --alarm-name rag-api-high-error-rate \
  --metric-name 5XXError \
  --namespace AWS/ApplicationELB \
  --statistic Sum \
  --period 300 \
  --threshold 10 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 2
```

---

## 🔄 Continuous Deployment

### GitHub Actions Workflow

```yaml
# .github/workflows/deploy.yml
name: Deploy RAG System

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Build Docker image
        run: |
          docker build -t ${{ secrets.DOCKER_REGISTRY }}/rag-api:${{ github.sha }} .
          docker push ${{ secrets.DOCKER_REGISTRY }}/rag-api:${{ github.sha }}

      - name: Deploy to ECS
        run: |
          aws ecs update-service \
            --cluster rag-cluster \
            --service rag-api \
            --force-new-deployment
```

---

## 📈 Scaling Guidelines

| Load Level | Configuration | Estimated Cost |
|------------|---------------|----------------|
| **Dev/Test** | 1 API instance, local Qdrant | ~$50/month |
| **Small (<100 queries/day)** | 1 API instance, Qdrant Cloud Starter | ~$200/month |
| **Medium (100-1K queries/day)** | 2-3 API instances, Qdrant Cloud Pro | ~$1,000/month |
| **Large (1K-10K queries/day)** | 5-10 API instances, clustered Qdrant | ~$5,000/month |
| **Enterprise (>10K queries/day)** | Auto-scaling (10-50 instances), sharded Qdrant | ~$15,000/month |

**Scaling Bottlenecks:**
1. **Qdrant**: Shard collection across multiple nodes
2. **API**: Horizontal scaling with load balancer
3. **Portkey costs**: Implement caching, use cheaper models

---

## 🧪 Production Validation

### Post-Deployment Checklist

```bash
# 1. Health check
curl https://your-domain.com/health

# 2. Test query
curl -X POST https://your-domain.com/query \
  -H "Content-Type: application/json" \
  -d '{"query": "test", "top_k": 5}'

# 3. Check metrics
curl https://your-domain.com/metrics

# 4. Load test
ab -n 100 -c 10 -p query.json -T application/json \
  https://your-domain.com/query

# 5. Verify ingestion
curl https://your-domain.com/stats
# Should show: "total_chunks": > 0
```

---

## 📚 Runbook

### Common Operations

**1. Re-index a single script:**
```bash
docker-compose exec rag_api python -c "
from pathlib import Path
from ingestion.pipeline import IngestionPipeline
pipeline.ingest_single_file(Path('/app/scripts/updated_script.py'))
"
```

**2. Clear collection and re-ingest:**
```bash
docker-compose exec rag_api python ingestion/pipeline.py /app/scripts --recreate
```

**3. Backup Qdrant data:**
```bash
docker-compose exec qdrant /bin/bash -c "tar -czf /tmp/qdrant-backup.tar.gz /qdrant/storage"
docker cp qdrant:/tmp/qdrant-backup.tar.gz ./backups/
```

**4. Restore from backup:**
```bash
docker cp ./backups/qdrant-backup.tar.gz qdrant:/tmp/
docker-compose exec qdrant tar -xzf /tmp/qdrant-backup.tar.gz -C /
docker-compose restart qdrant
```

---

## 🆘 Incident Response

### Issue: API returns 503 errors

**Diagnosis:**
```bash
# Check API health
curl http://localhost:8000/health

# Check Qdrant connectivity
docker-compose logs qdrant

# Check Portkey API key
echo $PORTKEY_API_KEY
```

**Resolution:**
1. Restart services: `docker-compose restart`
2. Check logs: `docker-compose logs -f rag_api`
3. Verify network: `docker-compose exec rag_api ping qdrant`

### Issue: High API costs

**Diagnosis:**
```bash
# Check Portkey dashboard for usage spikes
# Check query patterns in logs
docker-compose logs rag_api | grep "query_type"
```

**Resolution:**
1. Enable query caching
2. Switch to cheaper models for common queries
3. Implement rate limiting

---

## 📞 Support

- **Documentation**: See `LEGACY_CODE_RAG_SYSTEM_DESIGN.md`
- **Issues**: GitHub Issues
- **API Reference**: http://your-domain.com/docs

---

**Deployment Complete!** 🎉

Your Legacy Code RAG system is now production-ready.
