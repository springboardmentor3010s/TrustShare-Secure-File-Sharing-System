# TrustShare

**Secure File-Sharing and Digital Collaboration Management Platform** (Milestones 1–4 Complete)

TrustShare is a full-stack encrypted document management platform built with a **Python / FastAPI** backend and a **React 19 + TypeScript + Tailwind CSS** frontend. All business logic, cryptography, access control, activity monitoring, security alerting, and analytics execute in the Python backend.

## Key Capabilities

- **Authentication & RBAC (M1)**: bcrypt password hashing, JWT access/refresh token rotation with revocation on logout and password change, and five roles (`Super Admin`, `Organization Admin`, `Manager`, `Employee`, `Guest`).
- **AES-256-GCM Envelope Encryption (M1/M2)**: Chunked authenticated encryption (`TSAEAD1` format, 1 MiB chunks) with unique per-file Data Encryption Keys wrapped by either a local 256-bit master key or AWS KMS (`KEY_PROVIDER=aws_kms`). Ciphertext is stored in either a local encrypted vault (`LocalEncryptedStorageProvider`) or private AWS S3 (`S3StorageProvider`).
- **Controlled Sharing & Preview (M2/M3)**: User-to-user sharing and SHA-256-hashed temporary sharing links supporting expiry timestamps, atomic download limits, revocation, and strict separation between `VIEWER` (inline preview only; HTTP 403 on download) and `DOWNLOADER` (preview + download).
- **Activity Monitoring & Audit Logs (M3)**: Centralized `ActivityService` logging user, file, sharing, and admin events with unique `event_id`, IP address, user agent, outcome, and automatic secret redaction into append-only MongoDB audit logs (TTL-indexed, paginated, RBAC-protected).
- **Notifications & Rule-Based Security Alerts (M3)**: Persistent in-app notifications (with optional non-blocking SMTP delivery) and deterministic, Redis-windowed rule-based security alerts for failed logins, unauthorized access, revoked/expired link attempts, high download volume, and abnormal sharing activity.
- **Analytics & Admin Dashboards (M3)**: Real database-backed analytics (`user`, `files`, `security`, `admin`, `storage`) visualized with Recharts alongside admin tabs for Users & Roles, Security Dashboard, Security Alerts, Audit Logs, and Storage & Health.
- **Containerized Deployment (M4)**: Docker Compose stack with PostgreSQL, MongoDB, Redis, FastAPI backend (Alembic migrations), and hardened Nginx frontend serving the SPA with security headers.

## Quick Start (Docker Compose)

```bash
cp backend/.env.example backend/.env
# Set strong JWT_SECRET_KEY and ENCRYPTION_MASTER_KEY (see backend/.env.example comments)
docker compose up --build
```

- Frontend (Nginx): `http://localhost:3000`
- Backend API (via Nginx proxy): `http://localhost:3000/api/v1`
- Health endpoint: `http://localhost:3000/health`

## Local Development Mode

In environments without PostgreSQL, MongoDB, or Redis daemons, setting `ALLOW_DEV_FALLBACKS=true` enables SQLite plus in-memory MongoDB/Redis fallback stores and the local encrypted vault. Never enable `ALLOW_DEV_FALLBACKS=true` in `staging` or `production` (enforced by startup validation in `backend/app/core/config.py`).

```bash
# Backend tests (from repository root using project venv)
backend/.venv/bin/pytest backend/tests
```

## Documentation Index

- [ARCHITECTURE.md](./ARCHITECTURE.md) — System architecture, storage layering, and data flows
- [SECURITY.md](./SECURITY.md) — Threat controls, encryption format, RBAC, and honest limitations
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) — Complete REST API v1 reference
- [TEST_REPORT.md](./TEST_REPORT.md) — Migration verification and automated pytest results
- [DEPLOYMENT.md](./DEPLOYMENT.md) — Docker Compose and production AWS checklist
- [FINAL_DEMO_GUIDE.md](./FINAL_DEMO_GUIDE.md) — End-to-end 15-step Alice/Bob demonstration scenario
