# TrustShare Deployment Guide

## 1. Simple Cloud Deployment (Vercel + Render)

This is the recommended zero-server setup. Neither `backend/Dockerfile` nor `frontend/Dockerfile` needs any edits during deployment.

### Databases & Storage (all have free tiers)
- **PostgreSQL** (`DATABASE_URL`) — Render Postgres (auto-provisioned by `render.yaml`) or Neon.
- **MongoDB** (`MONGODB_URL`) — MongoDB Atlas M0 free tier (do **not** run MongoDB inside the Render backend container: Render's disk is ephemeral and free instances only have 512 MB RAM).
- **Redis** (`REDIS_URL`) — Upstash Redis free tier (`rediss://...`).
- **Encrypted Files** (`STORAGE_PROVIDER=s3`) — Private AWS S3 bucket (or Cloudflare R2 via `AWS_S3_ENDPOINT_URL`).

### Backend on Render
1. Push your branch to GitHub.
2. In Render, choose **New → Blueprint** and select this repo (reads `render.yaml`), **or** create a **Web Service** with:
   - Runtime: `Docker`
   - Root Directory: `backend`
   - Dockerfile Path: `./Dockerfile`
   - Health Check Path: `/health`
3. Fill in the env vars in Render (all other defaults are already configured in `render.yaml`):
   - `CORS_ORIGINS`: `https://<your-app>.vercel.app` (no trailing slash needed; stripped automatically)
   - `MONGODB_URL`: `mongodb+srv://...` (from Atlas)
   - `REDIS_URL`: `rediss://...` (from Upstash)
   - `ENCRYPTION_MASTER_KEY`: generate with `python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
   - `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET_NAME`
   - Optional: `AWS_S3_ENDPOINT_URL`, `AWS_S3_ACL` (leave blank for buckets with ACLs disabled)

### Frontend on Vercel
1. Import the repo in Vercel (`vercel.json` already configures the build and SPA rewrites).
2. Add one env var:
   - `VITE_API_BASE_URL`: `https://<your-render-service>.onrender.com/api/v1`
3. Deploy, then copy your live Vercel URL into `CORS_ORIGINS` on Render.

---

## 2. Local Full-Stack Docker Compose (Optional)

Run the entire 5-service stack (`postgres`, `mongodb`, `redis`, `backend`, `frontend`) locally using the exact same Dockerfiles:

```bash
docker compose up --build -d
docker compose ps
curl -fsS http://localhost:3000/health
```

- Frontend (Nginx): `http://localhost:3000`
- Backend API (via Nginx proxy): `http://localhost:3000/api/v1`

---

## 3. Production Hardening Checklist (Optional Later)

1. **Secrets Rotation**: Rotate any dev keys/AWS credentials before going public.
2. **AWS KMS**: Set `KEY_PROVIDER=aws_kms` and `AWS_KMS_KEY_ID` for HSM-backed key wrapping.
3. **SMTP**: Set `SMTP_ENABLED=true` with Resend, Brevo, or AWS SES for email alerts.
4. **Backups**: Enable automated snapshots in Neon/Render Postgres and MongoDB Atlas.
