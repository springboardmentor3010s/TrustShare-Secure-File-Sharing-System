# TrustShare REST API Documentation (v1)

Base path: `/api/v1` (unless noted). Authenticated routes require `Authorization: Bearer <access_token>`.

## Health

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/health` | Public | FastAPI service & backend component health check |
| GET | `/api/health` | Public | Alias for proxied environments |

## Authentication (`/api/v1/auth`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/auth/register` | Public (rate-limited) | Register user, return JWT pair & set refresh cookie |
| POST | `/auth/login` | Public (rate-limited) | Authenticate user, log activity, trigger failed-login alerts |
| POST | `/auth/token` | Public | OAuth2 password-form compatible token endpoint |
| POST | `/auth/refresh` | Cookie/Body | Rotate refresh token and issue new access token |
| POST | `/auth/logout` | Auth | Revoke session tokens and log `SESSION_TERMINATED` |

## Users & RBAC (`/api/v1/users`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/users/me` | Auth | Current authenticated user profile |
| PATCH | `/users/me` | Auth | Update own profile metadata |
| PATCH | `/users/me/password` | Auth | Change password and revoke previously issued tokens |
| GET | `/users/collaborators` | Auth | Search eligible collaborators for sharing |
| GET | `/users/roles` | Auth | List RBAC roles |
| GET | `/users/` | Admin | Paginated user directory |
| PATCH | `/users/{user_id}/role` | Admin | Update user role (audited + notified) |
| PATCH | `/users/{user_id}/status` | Admin | Suspend or reactivate user (audited + notified) |

## Folders (`/api/v1/folders`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/folders/` | Auth | Create folder |
| GET | `/folders/` | Auth | List user folders |
| DELETE | `/folders/{folder_id}` | Auth | Delete folder |

## Files & Encryption (`/api/v1/files`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/files/dashboard` | Auth | Summary file/quota metrics for current user |
| POST | `/files/upload` | Auth | Upload and AES-256-GCM encrypt file |
| GET | `/files/` | Auth | Paginated file listing |
| GET | `/files/{file_id}` | Auth (Owner/Shared/Admin) | File metadata and permission list |
| GET | `/files/{file_id}/preview` | Auth (`VIEWER`/`DOWNLOADER`/Owner) | Stream decrypted file inline (`Content-Disposition: inline`, `no-store`) |
| GET | `/files/{file_id}/download` | Auth (`DOWNLOADER`/Owner) | Stream decrypted file as attachment (`VIEWER` receives HTTP 403) |
| DELETE | `/files/{file_id}` | Auth (Owner/Admin) | Delete file metadata & encrypted object |
| PUT | `/files/{file_id}/permissions/{user_id}` | Auth (Owner/Admin) | Modify collaborator permission (`VIEWER`/`DOWNLOADER`) |

## Secure Sharing (`/api/v1/shares`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/shares/` | Auth (Owner/Admin) | Create user share or temporary hashed share link (returns raw token once) |
| GET | `/shares/?scope=all\|by_me\|with_me` | Auth | List shares |
| POST | `/shares/access/validate` | Public (rate-limited) | Validate link token metadata (tracks expired/revoked alerts) |
| GET | `/shares/access/{token}/preview` | Public (rate-limited) | Inline decrypted preview for valid `VIEWER` or `DOWNLOADER` link |
| GET | `/shares/access/{token}/download` | Public (rate-limited) | Download decrypted file (`VIEWER` link receives HTTP 403; atomic limit decrement) |
| GET | `/shares/{share_id}` | Auth | Get share details |
| PATCH | `/shares/{share_id}` | Auth (Owner/Admin) | Update share permission, expiry, or max downloads |
| DELETE | `/shares/{share_id}` | Auth (Owner/Admin) | Revoke share |

## Audit Logs & Activity (`/api/v1/audit-logs`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/audit-logs/` | Admin | Paginated, filtered audit log search (`action`, `outcome`, `user_id`, `resource_id`, date range) |
| GET | `/audit-logs/user/{user_id}` | Self or Admin | Paginated activity history for a user |
| GET | `/audit-logs/file/{file_id}` | Owner or Admin | Paginated activity history for a file |
| GET | `/audit-logs/{event_id}` | Admin (or own event) | Fetch a single audit event record |

## Notifications (`/api/v1/notifications`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/notifications/` | Auth | Paginated notifications with unread/category filters |
| GET | `/notifications/unread-count` | Auth | Unread notification count |
| PATCH | `/notifications/read-all` | Auth | Mark all notifications as read |
| PATCH | `/notifications/{notification_id}/read` | Auth | Mark single notification as read |

## Security Alerts (`/api/v1/security`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/security/alerts` | Admin | Paginated rule-based security alerts |
| GET | `/security/alerts/{alert_id}` | Admin | Get single security alert |
| PATCH | `/security/alerts/{alert_id}/status` | Admin | Transition alert status (`open`/`acknowledged`/`resolved`/`dismissed`) |
| POST | `/security/alerts/{alert_id}/acknowledge` | Admin | Convenience endpoint to acknowledge an alert |

## Analytics (`/api/v1/analytics`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/analytics/user` | Auth | Personal file, active/expiring share, and unread notification metrics |
| GET | `/analytics/files` | Auth | Time-series upload/preview/download/share analytics (`days=7\|14\|30`) |
| GET | `/analytics/security` | Admin | Failed logins, unauthorized attempts, alert severity breakdown |
| GET | `/analytics/admin` | Admin | Platform-wide user, role, file, share, and security totals |
| GET | `/analytics/storage` | Auth / Admin | Storage consumption by category/user and quota utilization |
