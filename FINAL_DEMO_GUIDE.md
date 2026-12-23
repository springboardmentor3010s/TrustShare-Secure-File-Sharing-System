# TrustShare Final Demo Guide (15-Step Alice & Bob Walkthrough)

Use `@example.com` email addresses (e.g. `alice@example.com`, `bob@example.com`, `admin@example.com`) because email validation rejects `.test` domains.

1. **Register Alice (Owner)** — UI `/register` or `POST /api/v1/auth/register` (`201 Created`). Verify JWT access token returned and refresh cookie set.
2. **Register Bob (Collaborator)** — UI `/register` or `POST /api/v1/auth/register` (`201 Created`).
3. **Upload & Encrypt Document (Alice)** — UI `/files` → upload a PDF/PNG/TXT → `POST /api/v1/files/upload` (`201 Created`). Confirm metadata shows AES-256-GCM envelope encryption.
4. **Inspect Alice's Dashboard & Analytics** — UI `/dashboard` and `/analytics` → `GET /api/v1/analytics/user` & `GET /api/v1/analytics/files?days=7` (`200 OK`).
5. **Share Directly with Bob as `VIEWER` (Preview Only)** — UI `/files/{id}` → grant `VIEWER` → `POST /api/v1/shares/` (`201 Created`). Bob receives an in-app notification.
6. **Bob Checks Notifications** — UI `/notifications` (header bell badge updates) → `GET /api/v1/notifications/` (`200 OK`) and mark as read (`PATCH /api/v1/notifications/{id}/read`).
7. **Bob Previews Shared File (Allowed)** — UI `/shared` → click **Preview** → `GET /api/v1/files/{id}/preview` (`200 OK`, inline stream with `Cache-Control: no-store`). Download button stays hidden.
8. **Bob Attempts Direct Download (Blocked)** — Call `GET /api/v1/files/{id}/download` with Bob's token → verify **HTTP 403 Forbidden** and logged unauthorized attempt.
9. **Upgrade Bob to `DOWNLOADER` & Download** — Alice updates permission via UI `/files/{id}` (`PUT /api/v1/files/{id}/permissions/{bob_id}`, `200 OK`). Bob downloads via `GET /api/v1/files/{id}/download` (`200 OK`).
10. **Create Temporary `VIEWER` Share Link** — Alice generates a link with expiry and `max_downloads=1` via `POST /api/v1/shares/` (`201 Created`). Copy raw token shown once.
11. **Access Temporary Link Preview & Block Download** — Open `/share/{token}` → `POST /api/v1/shares/access/validate` (`200 OK`), click **Preview** (`GET /api/v1/shares/access/{token}/preview`, `200 OK`). Attempting `GET /api/v1/shares/access/{token}/download` returns **HTTP 403**.
12. **Revoke Link & Trigger Security Alert** — Alice revokes the share (`DELETE /api/v1/shares/{share_id}`, `200 OK`). Accessing `/share/{token}` again returns `403`/`410` and raises a `REVOKED_ACCESS_ATTEMPT` alert (`threshold=1`).
13. **Trigger Failed-Login Alert** — Submit 3 wrong passwords for `alice@example.com` via `POST /api/v1/auth/login` (`401 Unauthorized` ×3). Raises a failed-login security alert (`ALERT_FAILED_LOGIN_THRESHOLD=3`).
14. **Admin Reviews Security, Alerts & Audit Logs** — Sign in as Admin → UI `/admin`:
    - **Security Dashboard**: `GET /api/v1/analytics/security` (`200 OK`)
    - **Security Alerts**: `GET /api/v1/security/alerts` → acknowledge/resolve (`POST /api/v1/security/alerts/{id}/acknowledge`, `200 OK`)
    - **Audit Logs**: `GET /api/v1/audit-logs/` — verify events contain no passwords, JWTs, raw tokens, or keys
    - **Storage & Health**: `GET /api/v1/analytics/storage` & `GET /health`
15. **Password Change & Token Revocation (Alice)** — UI `/profile` → Change Password (`PATCH /api/v1/users/me/password`, `200 OK`). Confirm old refresh token can no longer mint new access tokens (`POST /api/v1/auth/refresh` returns `401`).
