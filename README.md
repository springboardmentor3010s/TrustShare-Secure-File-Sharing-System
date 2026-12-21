# TrustShare — Secure File-Sharing & Digital Collaboration Platform

TrustShare is an enterprise-grade encrypted file-sharing and digital collaboration platform built through **Milestone 2** (Project Initialization, Core Auth & File Management, AES-256-GCM Envelope Encryption, Private Cloud Storage, and Controlled Sharing).

---

## 1. Project Introduction

TrustShare protects sensitive organizational files by enforcing server-side **AES-256-GCM authenticated encryption** with per-file Data Encryption Keys (DEKs), envelope key wrapping, Role-Based Access Control (RBAC), resource-level permissions, and revocable expiring share links. Plaintext files are never written to cloud storage, and encryption keys are never exposed to clients.

---

## 2. System Architecture

```
React + TypeScript + Tailwind + Axios Frontend (Port 3000)
        |
        | HTTPS / REST API (/api/v1)
        |
FastAPI Backend (Port 8000, Uvicorn ASGI)
        |
        | JWT Authentication + RBAC + Resource Authorization
        |
Service Layer
  ├── AuthService & UserService
  ├── FileService & FolderService
  ├── EncryptionService (AES-256-GCM TSAEAD1 Chunked AEAD)
  ├── KeyManagementService (Local KEK / AWS KMS)
  ├── StorageService (AWS S3 / Local Encrypted Vault)
  ├── SharingService & PermissionService
  └── AuditService
        |
Repository Layer (SQLAlchemy 2.0 + Atomic Conditional Updates)
        |
  ├── PostgreSQL (Users, Roles, Folders, Files, EncryptionMetadata, FileVersions, Permissions, Shares)
  ├── MongoDB (Audit & Activity Event Logs)
  └── Redis (Refresh Token Rotation JTIs, Access Blacklist, Rate Limiting)
        |
  └── Private Cloud Storage (AWS S3 Bucket via boto3 / Local Encrypted Vault)
```

---

## 3. Technology Stack

- **Backend**: Python 3.11+/3.12+, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, Alembic, `cryptography`, `PyJWT`, `bcrypt`, `python-multipart`, `httpx`, `boto3`
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Axios, React Router, Lucide Icons
- **Databases**: PostgreSQL 16 (primary relational store), MongoDB 7 (audit events), Redis 7 (token rotation, revocation, rate limiting)
- **Cloud & Containers**: AWS S3 (`boto3`), AWS KMS (`KeyProvider`), Docker, Docker Compose, Nginx

---

## 4. Directory Structure

```
trustshare/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/            # config, security, exceptions, dependencies, constants, logging
│   │   ├── api/v1/          # router and versioned endpoints (auth, users, folders, files, shares)
│   │   ├── models/          # SQLAlchemy 2.0 ORM models
│   │   ├── schemas/         # Pydantic v2 request/response schemas
│   │   ├── services/        # Business, cryptographic, storage, sharing, permission services
│   │   ├── repositories/    # Data access layer
│   │   ├── database/        # PostgreSQL, MongoDB, Redis managers + role seeder
│   │   ├── middleware/      # Security headers middleware
│   │   ├── utils/           # Filename sanitization, MIME & magic-byte validation
│   │   └── integrations/    # boto3 AWS S3 client factory
│   ├── migrations/          # Alembic migrations (0001 Milestone 1 + 0002 Milestone 2)
│   ├── tests/               # pytest unit, integration, and security test suites
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── .env.example
├── src/                     # React + TypeScript + Tailwind + Axios application
├── server.ts                # Express + Vite dev/preview proxy to FastAPI
├── docker-compose.yml
├── package.json
└── README.md
```

---

## 5. Prerequisites

- Docker & Docker Compose (recommended for PostgreSQL, MongoDB, Redis)
- Or local Python 3.11+/3.12+ and Node.js 20+
- Optional AWS account with a private S3 bucket (and IAM user/role or KMS key) for `STORAGE_PROVIDER=s3`

---

## 6. Environment Setup

Copy the example environment files and populate secrets before running in staging or production:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Generate strong secrets:

```bash
# JWT_SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# ENCRYPTION_MASTER_KEY (256-bit URL-safe base64)
python3 -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

---

## 7. Database Configuration

1. **PostgreSQL**: Primary relational source of truth for users, RBAC roles (`Super Admin`, `Organization Admin`, `Manager`, `Employee`, `Guest`), folders, files, encryption metadata, file versions, file permissions, and shares.
2. **MongoDB**: Stores immutable security and file activity audit events (`USER_LOGIN`, `FILE_UPLOADED`, `FILE_DOWNLOADED`, `SHARE_CREATED`, `SHARE_REVOKED`, `ACCESS_DENIED`).
3. **Redis**: Tracks active refresh token JTIs (for single-use refresh rotation), blacklisted access token JTIs on logout, and per-IP sliding-window rate limits.

---

## 8. Backend Installation (Local)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 9. Frontend Installation (Local)

From the repository root:

```bash
npm install
npm run dev
```

`server.ts` runs Express on port `3000`, starts the FastAPI backend on `127.0.0.1:8000`, runs Alembic migrations, proxies `/api/*` and `/health`, and serves the React SPA.

---

## 10. Database Migration Instructions

```bash
cd backend
alembic upgrade head      # Apply Milestone 1 (0001) and Milestone 2 (0002) migrations
alembic current           # Inspect active revision
```

---

## 11. Cloud Storage Configuration (AWS S3)

To store encrypted ciphertext objects in AWS S3:

1. Create a private S3 bucket with **Block all public access** enabled and default SSE-S3 or SSE-KMS enabled.
2. Create an IAM policy granting `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, and `s3:HeadObject` scoped to `arn:aws:s3:::YOUR_BUCKET/*`.
3. Set in `backend/.env`:
   - `STORAGE_PROVIDER=s3`
   - `AWS_REGION=us-east-1`
   - `AWS_S3_BUCKET_NAME=your-private-bucket`
   - `AWS_ACCESS_KEY_ID=...`
   - `AWS_SECRET_ACCESS_KEY=...`
4. Optionally enable KMS key wrapping by setting `KEY_PROVIDER=aws_kms` and `AWS_KMS_KEY_ID=...`.

When `STORAGE_PROVIDER=local` is used in local development without AWS credentials, `LocalEncryptedStorageProvider` stores only `TSAEAD1` AES-256-GCM ciphertext inside a path-confined local vault directory.

---

## 12. Encryption Architecture (AES-256-GCM Envelope Encryption)

Every uploaded file is encrypted on the FastAPI server before leaving for storage:

1. **Validation**: Filename sanitization (path traversal blocked), extension/MIME allowlist, magic-byte signature verification, and quota validation.
2. **Unique DEK**: `KeyManagementService.generate_data_key()` generates a fresh 256-bit Data Encryption Key (`os.urandom(32)`).
3. **Chunked AEAD (`TSAEAD1`)**:
   - Fixed 16-byte header (`TSAEAD1` magic + format version + chunk size).
   - Streams plaintext in 1 MiB bounded-memory chunks.
   - Each chunk `i` uses a unique 96-bit nonce `base_nonce (8B) || uint32_be(i)` and AAD `TSAEAD1 || file_id || chunk_index || is_final`.
   - Prevents ciphertext tampering, chunk reordering, cross-file swapping, and truncation attacks.
4. **Envelope Key Wrapping**: The DEK is wrapped with AES-256-GCM using the server Master Key (or AWS KMS) bound to `file_id` and `key_version`.
5. **Verified Retrieval**: During download, every chunk's GCM tag and the full plaintext SHA-256 digest are verified in a `SpooledTemporaryFile` before any plaintext byte is streamed to the client.

---

## 13. Authentication & Authorization Architecture

- **Passwords**: Hashed with `bcrypt` (12 rounds) and validated for complexity.
- **JWT**: Short-lived access tokens (`15m`) kept strictly in React memory (never `localStorage`/`sessionStorage`). Refresh tokens (`7d`) are issued via `HttpOnly; Secure; SameSite=None` cookies and rotated single-use via Redis JTIs.
- **RBAC + Resource Permissions**:
  - Roles: `Super Admin`, `Organization Admin`, `Manager`, `Employee`, `Guest`.
  - First registered account bootstraps `Super Admin`; subsequent registrations default to `Employee`.
  - File access is governed by `PermissionService` (`OWNER`, `EDITOR`, `DOWNLOADER`, `VIEWER`). Organizational admins do not bypass private file confidentiality without explicit permission.

---

## 14. Sharing Workflow

- **User-to-User Sharing**: File owners select a registered collaborator, choose `VIEWER` or `DOWNLOADER` permission, optional expiration, and optional download cap.
- **Temporary Share Links**: Generates a 256-bit token via `secrets.token_urlsafe(32)`, stores only its SHA-256 hash (`token_hash`) in PostgreSQL, and enforces expiration, revocation, and concurrent download limits using an atomic conditional SQL `UPDATE`.

---

## 15. API Documentation

When the backend is running, interactive OpenAPI documentation is available at:

- Swagger UI: `http://localhost:8000/api/docs`
- ReDoc: `http://localhost:8000/api/redoc`

Key endpoints under `/api/v1`:
- `POST /auth/register`, `POST /auth/login`, `POST /auth/token`, `POST /auth/refresh`, `POST /auth/logout`
- `GET /users/me`, `PATCH /users/me`, `GET /users/collaborators`, `GET /users/`, `GET /users/roles`, `PATCH /users/{id}/role`, `PATCH /users/{id}/status`
- `POST /folders/`, `GET /folders/`, `DELETE /folders/{id}`
- `GET /files/dashboard`, `POST /files/upload`, `GET /files/`, `GET /files/{id}`, `GET /files/{id}/download`, `DELETE /files/{id}`, `PUT /files/{id}/permissions/{user_id}`
- `POST /shares/`, `GET /shares/`, `GET /shares/{id}`, `PATCH /shares/{id}`, `DELETE /shares/{id}`, `POST /shares/access/validate`, `GET /shares/access/{token}/download`

---

## 16. Testing Instructions

Run the complete unit, integration, and security test suites with pytest:

```bash
cd backend
PYTHONPATH=. .venv/bin/pytest -v tests/
```

---

## 17. Docker Execution

```bash
# Build and start PostgreSQL, MongoDB, Redis, FastAPI Backend, and React Frontend
docker compose up --build -d

# Run migrations (also executed automatically on backend container start)
docker compose exec backend alembic upgrade head

# View logs
docker compose logs -f backend frontend

# Run backend tests inside container
docker compose exec backend pytest -v tests/

# Stop services
docker compose down
```

---

## 18. Troubleshooting

- **Missing secrets in production**: Ensure `JWT_SECRET_KEY` (32+ chars), `ENCRYPTION_MASTER_KEY` (32 bytes base64/hex), and PostgreSQL `DATABASE_URL` are set when `ENVIRONMENT=production`.
- **Cloud storage 503 (`STORAGE_NOT_CONFIGURED`)**: Verify `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET_NAME`, and `AWS_REGION` when `STORAGE_PROVIDER=s3`.
- **401 after refresh in local dev**: Ensure cookies are allowed for `localhost` and requests go through the port 3000 proxy (`/api/v1`).
