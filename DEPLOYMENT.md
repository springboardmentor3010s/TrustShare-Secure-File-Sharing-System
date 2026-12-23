# TrustShare Deployment Guide

> **Note**: This guide documents the Docker Compose configuration and production rollout checklist for deploying TrustShare to cloud infrastructure (AWS EC2/ECS, RDS, DocumentDB, ElastiCache, S3, KMS, TLS termination).

## 1. Docker Compose Deployment

### Prerequisites
- Docker Engine 24+ and Docker Compose v2
- Strong generated secrets (never reuse defaults)

### Configure Environment
```bash
cp backend/.env.example backend/.env
```
Set required values in `backend/.env`:
- `ENVIRONMENT=production` (or `staging`)
- `ALLOW_DEV_FALLBACKS=false`
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` (match `DATABASE_URL`)
- `JWT_SECRET_KEY` (32+ bytes): `python -c "import secrets; print(secrets.token_urlsafe(48))"`
- `ENCRYPTION_MASTER_KEY` (32 bytes base64): `python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
- `CORS_ORIGINS=https://your-domain.example`
- Optional SMTP: `SMTP_ENABLED=true`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS=true`
- Optional alert tuning: `SECURITY_WINDOW_SECONDS`, `ALERT_*_THRESHOLD`

### Build & Start
```bash
docker compose up --build -d
docker compose ps
```

The backend container automatically executes `alembic upgrade head` on startup before launching Uvicorn on internal port `8000`. Database services (`postgres`, `mongodb`, `redis`) and `backend` use `expose` only; only the hardened Nginx `frontend` container exposes port `3000` (configurable via `FRONTEND_PORT`).

### Verify Health
```bash
curl -fsS http://localhost:3000/health
```

## 2. Production Cloud Hardening Checklist

1. **TLS / HTTPS**: Terminate TLS in front of the Nginx container (e.g., AWS ALB, Caddy, or host Nginx with Let's Encrypt) and enforce HTTP→HTTPS redirect plus HSTS.
2. **Managed Databases**: Replace container databases with managed PostgreSQL (RDS), MongoDB-compatible audit store (Atlas / DocumentDB with TTL indexes), and Redis (ElastiCache) inside private VPC subnets.
3. **Object Storage & KMS**:
   - Set `STORAGE_PROVIDER=s3`, `AWS_S3_BUCKET_NAME`, `AWS_REGION`, and block all public S3 access.
   - Enable S3 versioning and bucket-level encryption as defense-in-depth alongside TrustShare's AES-256-GCM envelope encryption.
   - Set `KEY_PROVIDER=aws_kms` and `AWS_KMS_KEY_ID` using an IAM role with least-privilege `kms:GenerateDataKey`/`kms:Decrypt` (prefer IAM roles over static keys).
4. **Secrets Management**: Store `JWT_SECRET_KEY`, database URLs, and SMTP credentials in AWS Secrets Manager / SSM Parameter Store or Kubernetes Secrets rather than plaintext `.env` files.
5. **Backups & Monitoring**: Enable automated database snapshots, persist `vault_data` if using local storage, and ship container logs to centralized observability.
6. **SMTP Verification**: Confirm SPF/DKIM/DMARC records and test delivery of security/share notifications after enabling `SMTP_ENABLED=true`.
