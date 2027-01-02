# TrustShare — Secure File Sharing System

TrustShare is a full-stack file-sharing and collaboration application with separate experiences for individual users, organizations, external link recipients, and platform administrators. It encrypts file contents before storage and enforces access rules in the API.

> **Security notice:** Do not commit `.env` files, API keys, passwords, encryption keys, OAuth secrets, database dumps, or real uploaded files. Use the example environment files as templates and replace every placeholder locally.

## Features

- **Individual users:** register and sign in, manage files and folders, upload encrypted files, view/download, organize, version, restore, and delete files.
- **Organization users:** manage an organization profile, members, invitations, teams, shared folders, team file access, and organization activity reports.
- **External recipients:** access a shared file through a bearer link without receiving dashboard access. Links are permission-scoped, expiring, revocable, and may have download limits.
- **Administrators:** manage accounts and platform roles, review permissions, and view audit, activity, security, storage, and system-status reports.
- **Security and operations:** JWT authentication with revocable server-side sessions, optional TOTP MFA, password reset support, audit logs, notifications, and suspicious-activity alerts.
- **Storage:** AES-256-GCM encrypted file contents, private AWS S3 storage for configured uploads, and support for legacy encrypted local files.

## Architecture

```text
Browser
  └── Next.js / React frontend
        └── FastAPI REST API
              ├── PostgreSQL — accounts, file metadata, shares, sessions, organizations
              ├── MongoDB — audit logs, activity logs, notifications
              ├── Redis — cache and supporting ephemeral infrastructure
              └── AWS S3 — private encrypted file objects
```

The API validates identity, ownership, permissions, expiration, and download limits before decrypting or delivering file contents. The frontend is not a substitute for API authorization.

## Technology

| Area | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, CSS |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| Relational database | PostgreSQL |
| Audit / notification store | MongoDB |
| Cache | Redis |
| Object storage | AWS S3 (boto3) |
| Cryptography | AES-256-GCM, wrapped per-file data keys |
| Testing | pytest, ESLint, Next.js production build |
| Local deployment | Docker Compose |

## Repository Layout

```text
backend/
  main.py                 FastAPI application and middleware
  routers/                Authentication, files, sharing, organizations, audit, notifications
  tests/                  Isolated backend test suite
  models.py               SQLAlchemy data models
  encryption.py           File encryption and key wrapping
  storage.py              S3 and local encrypted storage access
  .env.example            Backend environment template
  docker-compose.yml      Local multi-service stack
frontend/
  app/                    Next.js routes and role experiences
  package.json            Frontend scripts and dependencies
  .env.example            Frontend environment template
```

## Prerequisites

- Python 3.12+
- Node.js 22+ and npm
- Docker Desktop / Docker Engine for the Compose setup
- AWS account and a private S3 bucket for live S3-backed uploads
- Optional Google OAuth and SMTP provider credentials for those integrations

## Quick Start with Docker Compose

1. In PowerShell, move into the backend directory and create a local environment file:

   ```powershell
   Set-Location backend
   Copy-Item .env.example .env
   ```

2. Edit `backend/.env` locally. Set unique, strong values for the database passwords, `SECRET_KEY`, `ADMIN_BOOTSTRAP_TOKEN`, `FILE_ENCRYPTION_KEY`, and `MFA_ENCRYPTION_KEY`. Also set `AWS_REGION` and `AWS_S3_BUCKET` for S3-backed storage. The Compose database variables (`POSTGRES_*`, `MONGO_ROOT_*`, and `REDIS_PASSWORD`) must match the credentials encoded in `DATABASE_URL`, `MONGO_URL`, and `REDIS_URL`.

   Generate a 32-byte file-encryption key with:

   ```powershell
   python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```

   Keep encryption keys stable and securely backed up. Losing or changing a key without completing the documented key rotation can make existing files unavailable.

3. Start the application and its data services:

   ```powershell
   docker compose up --build -d
   docker compose ps
   ```

   Compose publishes the web app at `http://localhost:3000` and API at `http://localhost:8000`. API docs are available at `http://localhost:8000/docs`; health is checked at `http://localhost:8000/health`.

4. Configure the frontend API URL at build time if the API is hosted elsewhere. The Compose frontend image currently uses `http://localhost:8000` as its default.

The database containers expose ports only on localhost. Do not expose the development API directly to the public internet.

## Run Services Locally without Docker

The API still requires reachable PostgreSQL, MongoDB, and Redis services. Configure `backend/.env` as above, then:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

In another terminal:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Open `http://localhost:3000`. To use another API host, change `NEXT_PUBLIC_API_URL` in `frontend/.env.local` and restart the frontend.

## Initial Administrator Setup

Public registration creates an ordinary user, not an administrator. Configure a separate high-entropy `ADMIN_BOOTSTRAP_TOKEN` in the backend environment, then use the one-time `POST /auth/create-admin` endpoint with that value in the `X-Admin-Bootstrap-Token` header. The bootstrap flow stops accepting requests after the first administrator has been created. Never put the bootstrap token in source control or a public issue.

## Tests and Validation

Run the isolated backend tests:

```powershell
Set-Location backend
python -m pytest tests -q
```

Run frontend checks:

```powershell
Set-Location frontend
npm run lint
npm run build
```

`backend/test_connections.py` checks connectivity to the configured PostgreSQL, MongoDB, and Redis services; it is a network check and is not part of the isolated test suite.

`backend/test_s3.py` performs upload, download, and deletion using the fixed object key `test/connection.txt`. Run it only against a disposable test bucket after inspecting its effects; it can overwrite and then delete an object already stored at that key.

The repository also includes `backend/security_validation.py` for local API security smoke checks. Run it only against a disposable test database because it creates account/activity records and does not clean them up.

### Latest verified snapshot

On January 2, 2027, the isolated backend suite completed with **42 passed**, the frontend production build passed, and the final ESLint run reported no errors or warnings. Direct connectivity checks succeeded for PostgreSQL, MongoDB, Redis, and an AWS S3 upload/download/delete test. Live API smoke checks covered health, individual registration/login/session lookup, encrypted upload and authenticated download, deletion, and organization registration/profile creation.

The live public share-download smoke test returned `404 Share link not found` after share-link creation. The automated sharing tests pass, but the live behavior remains a known issue requiring investigation; do not treat public download as production-verified.

## Environment and Optional Integrations

Use `backend/.env.example` and `frontend/.env.example` as templates. Keep populated local environment files out of commits.

Backend configuration includes:

- Database connection strings: `DATABASE_URL`, `MONGO_URL`, `REDIS_URL`
- Compose service credentials: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `MONGO_ROOT_USERNAME`, `MONGO_ROOT_PASSWORD`, `REDIS_PASSWORD`
- Application secrets: `SECRET_KEY`, `ADMIN_BOOTSTRAP_TOKEN`, `FILE_ENCRYPTION_KEY`, `MFA_ENCRYPTION_KEY`
- S3 settings: `AWS_REGION`, `AWS_S3_BUCKET`; boto3 uses the standard AWS credential provider chain
- Optional mail settings: `SMTP_HOST`, `SMTP_FROM`, and provider-specific port/credentials/TLS settings
- Optional Google OAuth settings: client ID, client secret, redirect URI, and frontend base URL

For S3, use a private bucket with Block Public Access enabled and least-privilege IAM permissions. The API encrypts file bytes before upload and also requests S3-managed server-side encryption. Do not put AWS credentials in this README or commit them.

For production, configure HTTPS/TLS at a trusted reverse proxy or cloud load balancer, use unique secrets, restrict CORS origins, configure database backups, and validate the deployment in a staging environment.

## Important Operational Notes

- File uploads are limited to 25 MiB, must be non-empty, and require an authenticated owner.
- Share links default to seven days and are capped at 30 days; direct registered-user grants follow the same configured maximum.
- Keep every historical encryption key needed for existing files during key rotation. Follow the key-rotation procedure in [backend/README.md](backend/README.md).
- SQLAlchemy creates missing tables and applies limited additive compatibility changes at startup. The repository does not currently include a versioned Alembic migration history.
- Integration checks require working services and credentials. A missing credential/service means that integration was not verified, not that it passed.

## Project Documents

The repository may include generated project materials such as the testing report, internship report, and milestone presentation. Review them before committing and ensure screenshots or exported documents do not contain real credentials or private user data.

