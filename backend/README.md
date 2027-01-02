# TrustShare backend

The FastAPI API stores account and file metadata in PostgreSQL, audit events in MongoDB, and uses Redis for session/cache infrastructure. New uploads are encrypted with AES-256-GCM before being stored in AWS S3. Legacy encrypted files in the local `uploaded_files` directory remain readable.

## Local setup

1. Copy `.env.example` to `.env` and replace every `replace-with-...` value with a unique secret. Generate `FILE_ENCRYPTION_KEY` with:

   ```powershell
   python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```

   Keep this key backed up securely. Existing encrypted uploads cannot be decrypted if it is lost or changed.

   For rotation, configure `FILE_ENCRYPTION_KEYS` as a JSON map of key IDs to base64-encoded 32-byte keys, set `FILE_ENCRYPTION_ACTIVE_KEY_ID`, and retain the current `FILE_ENCRYPTION_KEY` under `FILE_ENCRYPTION_LEGACY_KEY_ID` (default `legacy`). Restart the API and use the admin **Re-wrap file keys** action or `POST /files/admin/rotate-encryption-keys`. This re-wraps each random file data key without decrypting or rewriting file contents. Verify the file-version counts in `GET /files/admin/encryption-key-status` before removing an old key from the key ring. Never store key material in the database or commit it to source control.

   Older files with encryption version `aes-256-gcm-v1` do not identify their wrapping-key ID. Keep every historical 32-byte wrapping key in `FILE_ENCRYPTION_KEYS` while rotating; the API tries configured keys for these legacy wrapped keys. If a historical key is lost, those file keys cannot be re-wrapped or decrypted.

   Set `ADMIN_BOOTSTRAP_TOKEN` to a separate, high-entropy secret. Create the first administrator by calling `POST /auth/create-admin` with that value in the `X-Admin-Bootstrap-Token` header. Public registration always creates a regular user; the bootstrap endpoint stops accepting requests after the first administrator is created.

   Set `AWS_REGION` and `AWS_S3_BUCKET` for file storage. Boto3 uses the standard AWS credential provider chain; prefer an IAM role or AWS profile over long-lived access keys. Grant the API identity `s3:PutObject`, `s3:GetObject` (also used by `HeadObject`), and `s3:DeleteObject` on the TrustShare object prefix. Grant `s3:ListBucket` on the bucket, restricted to that prefix, so missing objects can be distinguished from access-denied responses. Keep S3 Block Public Access enabled. The API encrypts file contents with AES-256-GCM and requests S3-managed AES-256 server-side encryption as an additional layer.

   MFA uses a separate `MFA_ENCRYPTION_KEY`; generate a high-entropy value of at least 32 characters and keep it stable so existing authenticator secrets remain decryptable. Google sign-in requires `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI` (registered as `https://<api-host>/auth/google/callback`), and `FRONTEND_BASE_URL`. SMTP notifications require `SMTP_HOST`, `SMTP_FROM`, and optionally `SMTP_PORT` (587 by default), `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_USE_SSL=true` when the provider uses implicit TLS. Otherwise SMTP STARTTLS is required. Keep all credentials in the local `.env`; do not commit or paste them into chat.

2. Start the local data services from this directory:

   ```powershell
   docker compose up -d
   ```

   PostgreSQL, MongoDB, and Redis ports are bound to localhost only.

3. Install dependencies and run the API:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   uvicorn main:app --reload
   ```

   The API is available at `http://localhost:8000`; interactive API documentation is at `http://localhost:8000/docs`.

4. Check database connectivity with `python test_connections.py`. Configure the frontend's `NEXT_PUBLIC_API_URL` if the API is not at `http://localhost:8000`.

The database URLs in `.env` must use credentials matching the Compose variables. If a password contains URL-reserved characters, percent-encode it in the corresponding URL.

## API features

### Frontend and performance

- The role dashboards use responsive desktop, tablet and mobile layouts, collapsible navigation and a persistent light/dark theme.
- Individual file management supports search, category filtering, sorting, list/grid views and 10-item pagination.
- Uploads use browser upload progress events without changing the encrypted upload API.
- File-summary responses are cached in Redis for 15 seconds and fall back safely when Redis is unavailable.
- File-list endpoints support `limit` and `offset` query parameters for future backend pagination.

- `/auth/register`, `/auth/login`, and `/auth/me` provide account registration and bearer-token authentication.
- Password login uses the OAuth2 password-bearer flow and JWT access tokens. Optional Google sign-in uses OAuth authorization code with PKCE and requires verified email. MFA uses TOTP authenticator codes; configure `MFA_ENCRYPTION_KEY` before enabling it. `POST /auth/password/forgot` and `/auth/password/reset` provide one-time, expiring password reset links when SMTP is configured.
- Authenticated sessions are stored server-side and can be listed or revoked with `GET /auth/sessions` and `DELETE /auth/sessions/{session_id}`. `POST /auth/logout` revokes the current session.
- Role-protected endpoints are available under `/auth` and `/files/admin`.
- `/files/upload`, `/files/my-files`, `/files/folders`, and `/files/{file_id}/download` provide encrypted file and folder management using AWS S3 for new uploads. All file formats are accepted by policy; uploads still require a valid filename, non-empty content, an authenticated owner, and a size of 25 MB or less. File contents are encrypted and authenticated with AES-256-GCM before storage, and the server does not execute uploaded content. Downloads require file ownership or an active registered-user grant.
- Owners can permanently delete their files with `DELETE /files/{file_id}`. Deletion removes the current encrypted object, stored versions, share links, download limits, and user grants; it is recorded in the audit log.
- Owners can upload a new encrypted file version with `POST /files/{file_id}/versions`, inspect history with `GET /files/{file_id}/versions`, and restore an earlier version with `POST /files/{file_id}/versions/{version_number}/restore`. Each version uses a fresh data key and a distinct private S3 object.
- Owners can grant `view`, `download`, or `download_and_reshare` access to registered users with `POST /files/{file_id}/shares/users`; grants default to 7 days and are capped at 30 days. Revoke a grant with `DELETE /files/{file_id}/shares/users/{grant_id}`.
- `POST /files/{file_id}/shares/links` creates an unguessable bearer link with separately enforced view/download permissions. The raw token is returned once and should be placed in the frontend URL fragment (`/share#TOKEN`); the share page removes it from browser history and sends it to the API in `X-Share-Token`, not in a request path. Links default to 7 days, have a 30-day maximum, and can be revoked with `DELETE /files/{file_id}/shares/links/{link_id}`. External access uses `GET /files/shared/view` or `GET /files/shared/download`; both enforce token validity, permission, expiry, revocation, and download limits server-side. An optional `max_downloads` value from 1 to 10,000 limits total downloads; omit it for unlimited downloads.
- A registered recipient with `download_and_reshare` can create derived bearer links. Their expiry is bounded by the parent grant, and revoking the grant revokes all derived links.
- If an encrypted file is missing from storage, its owner can restore that file record with `POST /files/{file_id}/restore` by supplying the original file. The API encrypts the supplied content with a new data key and preserves the file ID, name, and folder. Restore is rejected while a stored file is present.
- API requests are recorded in the activity log with their route, response status, client IP, and user agent. Account and file workflows are separately recorded in the audit log, including failed API requests and access denials. Audit and activity records are administrator-only.
- The admin monitoring dashboard uses `GET /audit/analytics` for known file-storage totals and active shares, `GET /audit/reports/file-activity` and `GET /audit/reports/security` for date-filterable reports, and `GET /audit/activity` and `GET /audit/logs` for the underlying event streams. Existing files created before size tracking have unknown size and are not included in known storage totals.
- Admins can inspect current platform and collaboration assignments with `GET /audit/permissions` and check PostgreSQL, MongoDB, and Redis availability with `GET /audit/system-status`. These are monitoring endpoints; they do not grant admins normal file-owner or organization-member workflows. Account listing and account status/role management are available through `GET /auth/users` and `PATCH /auth/users/{user_id}`. Public account updates cannot assign the platform admin role.
- Security notifications are stored in MongoDB and shown in the admin dashboard. Deduplicated alerts are generated for five failed sign-ins from one source within 15 minutes, 25 downloads by one account or source IP within 10 minutes, ten access-denied requests from one IP within 10 minutes, or ten shares/links created by one account within 10 minutes. Use `GET /audit/notifications`, `PATCH /audit/notifications/{notification_id}/read`, and `GET /audit/suspicious` to manage alerts and review the active detection thresholds.
- Per-user notifications are available from `/notifications`; file-sharing, shared-link access, successful downloads, and upcoming expirations generate in-app updates and SMTP email when configured. Authenticated downloads notify the downloader and, when different, the file owner across individual shares, organization teams, and shared folders. Expiration reminders are checked by a background task every six hours for access expiring within 24 hours.

### Organization and role workflows

The platform exposes four role experiences:

- **Individual User**: personal upload, folder, version, sharing, permission and activity management.
- **Organizer**: organization profile, members, teams, shared folders, team files and organization reports.
- **External User**: bearer-link-only access to view or download an authorized file until expiry, revocation or its download limit.
- **Admin**: account status/role management, permission review and platform/security monitoring only.

- Organization accounts register and authenticate through `/auth/organization/register` and `/auth/organization/login`. They can create or update a profile with `/organizations` and `/organizations/{organization_id}`; `GET /organizations/me` returns the current account's organization.
- Invited users accept through `POST /organizations/invitations/accept`; their memberships are listed by `GET /organizations/memberships`, and the frontend provides an organization workspace without granting owner or administrator privileges. Managers can review and revoke pending invitations using `/organizations/{organization_id}/invitations`. Teams and shared folders are filtered to the user's assigned teams.
- Organization managers manage members, teams, and shared folders under `/organizations/{organization_id}/members`, `/teams`, and `/folders`; team and folder grants can be updated or revoked. Team leads can manage regular team members and team file shares, but cannot grant lead privileges. Team file shares enforce view/download permissions and expiry. Folder-team grants support view, download, upload, and manage, and combine across a member's teams. Organization activity reports are restricted to owners and managers at `/organizations/{organization_id}/activity`.
- Organization invitations are accepted by an authenticated account using `POST /organizations/invitations/accept`. Invitation links require configured SMTP for unregistered recipients; acceptance verifies that the signed-in email matches the invited address.
- Admin accounts are reserved for platform operations, account administration, permission review, and monitoring. File, sharing, and organization collaboration operations remain unavailable to admins. External link recipients use only the authorized share page and do not receive dashboard or account access from a file token.

SQLAlchemy models create missing tables at API startup, with limited additive compatibility updates for older file and organization columns. This project does not include a versioned Alembic migration history. Back up PostgreSQL before deploying schema changes and validate startup against a staging copy before production rollout.

Terminate public traffic with HTTPS/TLS at a trusted reverse proxy or cloud load balancer. The API does not terminate public TLS itself; do not expose its development HTTP listener directly to the internet.

### Verification

Run the isolated backend test suite from this directory:

```powershell
python -m pytest tests -q
```

The separate `test_connections.py` script checks PostgreSQL, MongoDB, and Redis connectivity. Run it only when those services and their configured URLs are reachable; it performs network checks and is not part of the isolated `tests/` suite.

For a local API smoke test, run `python security_validation.py --api http://localhost:8000` against a disposable test database. It registers a uniquely named test account and generates activity records; it does not clean them up.

Verify the frontend from `frontend/` with `npm run build` and `npm run lint`. Compose files can be checked with `docker compose --env-file .env.example config --quiet`; this validates configuration only and does not start containers. Runtime verification requires Docker Desktop/the Docker engine and real local secrets in `backend/.env`.
