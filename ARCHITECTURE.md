# TrustShare Architecture

## High-Level Topology

```
[ React 19 SPA (Vite / TypeScript / Tailwind v4 / Recharts) ]
                           |
           Nginx (prod) / server.ts proxy (preview)
                           |  /api/*
                           v
[ FastAPI Backend (Python 3.12, SQLAlchemy 2.0, Pydantic v2) ]
    |              |              |                |
    v              v              v                v
PostgreSQL     MongoDB          Redis     Encrypted Object Storage
(Core data,   (Append-only    (Rate limits, (LocalEncryptedStorage
 users, files, audit/activity  alert window  Provider or AWS S3)
 shares, alerts event logs)    counters)     + Key Provider (local
 notifications)                              master key or AWS KMS)
```

> **Backend Boundary**: All business logic, cryptography, RBAC, audit logging, alerting, notifications, and analytics reside strictly in Python (`backend/app`). The root `server.ts` file exists solely as a dev/preview static host and `/api` reverse proxy; it contains no application or database logic.

## Backend Layering (`backend/app/`)

- `core/` — Configuration validation (`config.py`), security primitives (bcrypt, JWT, token hashing), encryption engine (`TSAEAD1` chunked AES-256-GCM envelope encryption), and key providers (`local`, `aws_kms`).
- `database/` — SQLAlchemy session management (`session.py`), MongoDB audit store with indexes and TTL retention (`mongodb.py`), and Redis store with time-window counters (`redis.py`). In `development`/`test` with `ALLOW_DEV_FALLBACKS=true`, MongoDB and Redis gracefully fall back to in-memory stores.
- `models/` — Relational entities for users, roles, refresh tokens, folders, files, file permissions, shares, notifications, and security alerts (managed via Alembic migrations `0001` → `0002` → `0003`).
- `repositories/` — Data access helpers including atomic share download counter updates.
- `services/` — Cohesive domain services:
  - `auth_service.py` — Registration, login, refresh rotation, logout, password change (revokes prior tokens).
  - `user_service.py` — Profile updates, collaborator lookup, admin role/status management.
  - `file_service.py` — Upload/encryption, inline preview decryption, attachment download, deletion, permission updates.
  - `sharing_service.py` — Direct shares, hashed temporary links, validation, expiry/revocation enforcement, preview/download streaming.
  - `permission_service.py` — Centralized access checks distinguishing `OWNER`, `ADMIN`, `DOWNLOADER`, and `VIEWER`.
  - `activity_service.py` — Standardized event emission and `sanitize_metadata` secret redaction.
  - `audit_service.py` — Append-only audit persistence and filtered/paginated queries.
  - `notification_service.py` — In-app notification persistence plus optional non-blocking SMTP delivery.
  - `security_alert_service.py` — Deterministic, threshold-based sliding-window alert engine with deduplicated open-alert upserts.
  - `analytics_service.py` — Live aggregations across SQL tables and audit logs.
- `api/v1/endpoints/` — FastAPI routers mounted under `/api/v1`.

## Encryption & Storage Flow

1. Client uploads a file via `POST /api/v1/files/upload`.
2. Backend validates extension/content type, size limit, and user quota.
3. Backend generates a unique 256-bit Data Encryption Key (DEK), encrypts plaintext in 1 MiB chunks using AES-256-GCM with the `TSAEAD1` envelope format, wraps the DEK using the configured key provider, and writes only ciphertext to storage (`LocalEncryptedStorageProvider` or private AWS S3).
4. Wrapped DEK, storage key, key version, checksum, and MIME metadata are stored in PostgreSQL.
5. On authorized `/preview` or `/download`, ciphertext is fetched, the DEK is unwrapped in memory, chunks are decrypted and authenticated sequentially, and bytes are streamed to the client with `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` (never writing plaintext files to disk).

## Frontend Architecture (`src/`)

- React 19 SPA with Axios API client handling Bearer tokens and refresh rotation.
- Routes include Dashboard, Files, File Detail, Shared With Me / By Me, Public Share Access (`/share/:token`), Analytics (`AnalyticsPage`), Activity History (`ActivityPage`), Notifications (`NotificationsPage`), Profile (`ProfilePage`), and Admin Console (`AdminPage` with 5 tabs).
- `DocumentPreviewModal` fetches decrypted blobs and renders PDFs (`<iframe>` with `#toolbar=0&navpanes=0`), images (`<img>`), and text (`<pre>`) while hiding download controls for `VIEWER` grants.
