# TrustShare Security Architecture & Controls

## Cryptographic Protections

- **Encryption at Rest**: Files are encrypted before storage using **AES-256-GCM** chunked authenticated encryption (`TSAEAD1`, 1 MiB chunks).
- **Envelope Key Management**: Each file receives an independent random 256-bit Data Encryption Key (DEK). The DEK is wrapped by either a 256-bit local master key (`ENCRYPTION_MASTER_KEY`) or **AWS KMS** (`KEY_PROVIDER=aws_kms`).
- **Temporary Link Hashing**: Raw sharing tokens are generated with high entropy, returned once at creation, and stored solely as **SHA-256 hashes**.
- **Password & Token Security**: Passwords are hashed with **bcrypt**. Access tokens are short-lived JWTs (default 15 minutes); refresh tokens are rotated on use and revoked on logout or password change (`PATCH /api/v1/users/me/password`).

## Access Control & Permission Enforcement

- Server-side RBAC governs all protected endpoints across `Super Admin`, `Organization Admin`, `Manager`, `Employee`, and `Guest`.
- File access checks strictly separate permissions:
  - `VIEWER`: Allowed to call `GET /api/v1/files/{id}/preview` and `GET /api/v1/shares/access/{token}/preview`. Requests to `/download` endpoints return **HTTP 403**.
  - `DOWNLOADER`: Allowed both inline preview and attachment download.
- Share link validation enforces expiration timestamps, revocation state, and atomic download counters.

## Audit Logging, Secret Redaction & Alerting

- `ActivityService` records unique `event_id`, actor ID, action type, resource ID, UTC timestamp, client IP, user agent, and outcome.
- `sanitize_metadata` strips and redacts sensitive keys before writing to MongoDB audit logs. Passwords, JWTs, raw sharing tokens, encryption keys, and decrypted file bytes are never logged.
- MongoDB audit logs are append-only with indexes on actor, resource, action, timestamp, and a configurable TTL retention policy (`MONGODB_AUDIT_RETENTION_DAYS`, default 365 days).
- **Rule-Based Security Alerts**: `SecurityAlertService` uses Redis sliding-window counters (`SECURITY_WINDOW_SECONDS=300`) and deterministic thresholds:
  - Failed logins: `ALERT_FAILED_LOGIN_THRESHOLD=3`
  - Unauthorized access attempts: `ALERT_UNAUTHORIZED_ACCESS_THRESHOLD=2`
  - Expired share link attempts: `ALERT_EXPIRED_LINK_THRESHOLD=2`
  - Revoked share link attempts: `ALERT_REVOKED_LINK_THRESHOLD=1`
  - High download volume: `ALERT_UNUSUAL_DOWNLOAD_THRESHOLD=10`
  - Abnormal sharing volume: `ALERT_ABNORMAL_SHARING_THRESHOLD=10`
  - Alerts are **rule-based, not machine-learning/AI anomaly detection**.

## Infrastructure & HTTP Hardening

- Production mode (`ENVIRONMENT=staging|production`) refuses to start with SQLite, `ALLOW_DEV_FALLBACKS=true`, weak `JWT_SECRET_KEY` (<32 chars), or missing master key / KMS key ID.
- Docker Compose keeps PostgreSQL, MongoDB, Redis, and FastAPI on the internal Docker network (`expose`, not public host `ports`); only the Nginx frontend binds publicly.
- Nginx disables version disclosure (`server_tokens off`) and sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, and a `Content-Security-Policy` permitting `blob:` iframes/images for authenticated previews.
- Preview and download responses set `Cache-Control: no-store, no-cache, must-revalidate, private`, `Pragma: no-cache`, and `X-Content-Type-Options: nosniff`.

## Honest Limitations

- **Browser Screen Capture / Print**: Inline preview removes download controls for `VIEWER` grants and hides the PDF toolbar (`#toolbar=0&navpanes=0`), which deters casual saving. However, like any standard web application without proprietary OS-level DRM, TrustShare cannot technically prevent screenshots, OS screen recording, or external camera capture of content rendered in a browser.
- **No Built-In Antivirus Scanning**: Uploaded files undergo size, quota, extension, and content-type validation, not malware scanning.
- **Development Fallbacks**: In local development environments without external daemons, `ALLOW_DEV_FALLBACKS=true` uses SQLite and in-memory stores. Production deployments must run PostgreSQL, MongoDB, Redis, HTTPS termination, and AWS S3/KMS (or securely backed-up volume + secret manager).
