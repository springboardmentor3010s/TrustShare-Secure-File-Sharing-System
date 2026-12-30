# TrustShare architecture

## Component overview

```
React/Vite browser
  ├─ Individual workspace: files, shares, announcements
  ├─ Organization workspace: members and priority notices
  └─ Administrator workspace: approval, monitoring, reports
          │ HTTP on loopback / HTTPS with configured Caddy domain
          ▼
FastAPI routes → JWT + server-side sessions → role + object permissions
    │                          │
    │                          ├─ Database: accounts, file metadata, membership,
    │                          │  shares, notifications, alerts and audit
    │                          ├─ Optional Redis session cache
    │                          └─ Optional MongoDB audit mirror
    ▼
AES-256-GCM → encrypted file blobs → local private storage or AWS S3
    └─ Per-file key wrapped using separately persisted master keyring
```

## Data model

- User: email, password hash, role, org name, approval, MFA state, account active
- AuthSession: user, session identifier, expiry, revoked
- StoredFile: owner, ciphertext identifier, wrapped key, size, folder, version, SHA-256
- FileShare: owner, optional registered recipient or external link, file, permission, token hash, expiry, active
- Membership: organization, invited user, pending/active/removed
- Announcement: organization, title/message, priority, optional file and permission
- ActivityLog: account, action, details, timestamp
- Notification and SecurityAlert: user, event, message, status/severity
- ResetToken: account, token digest, expiry/used
- OIDCTicket: short-lived handoff for optional Google OIDC

## Account workflows / UI plan

Sign-in/registration → choose role → backend verifies credentials and role → role-specific dashboard.
Organization signup → pending → admin approval → member invitations → publishing.
User dashboard → upload → My Files → share modal → expiry/permission → recipient dashboard.
Administrator → organization approvals / account management / audit logs / storage and key rotation.
The responsive frontend preserves the original project navigation while adding dedicated organization screens.

## Encryption flow

1. Browser submits multipart upload; backend validates allowed suffix, size, file ownership/version.
2. backend/app/storage.py: encrypt_bytes generates a 256-bit AES key and 96-bit nonce.
3. AESGCM encrypts bytes and authenticates ciphertext. Encoded file begins with TSG1.
4. The per-file key is wrapped using another AES-256-GCM key; metadata stores only the wrapped key.
5. The ciphertext is persisted; keyring is kept outside the upload directory.
6. Retrieval checks ownership / active share / organization attachment permission first.
7. Decrypt and return in memory; no plaintext file generated in uploads.
8. Rotation creates a new wrapping key and rewraps existing per-file keys; old wrapping keys retained for compatibility/backup and encrypted MFA secrets.

## Code locations
- backend/app/main.py: account roles, upload and access decisions, recipient-specific links, organization memberships, audit, MFA and recovery
- backend/app/storage.py: AES-256-GCM envelope encryption, key management, S3/local adapter
- backend/app/integrations.py: SMTP, Mongo audit copy, Redis session cache
- frontend/src/App.jsx: screens and API calls
- backend/tests/test_workflows.py: automated end-to-end tests
- docker-compose.yml, backend/Dockerfile, frontend/Dockerfile, frontend/Caddyfile: deployment setup


## External-user access

External users do not register or receive a persistent account. The owner creates a random high-entropy link through `POST /sharing/external`; only the token digest is stored. `GET /public/shares/{token}` checks that the share is active, unexpired and that its owner account remains active. Preview and download endpoints re-check the same conditions for every file request. Download is rejected for view-only links. Owners revoke external links through the existing `DELETE /sharing/{id}` route. External actions are written to the audit log as anonymous link activity.
