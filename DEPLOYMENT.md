# Optional deployment (not required for Windows demo)

The default Windows start uses SQLite and local encrypted files. You need Docker Desktop only for this optional setup. Keep the local Windows version separate from Docker data.

## Docker Compose

1. Copy .env.docker.example to .env in the project root. Replace every placeholder, using long random alphanumeric secrets (the database URL embeds passwords; URL-safe strings avoid escaping issues).
2. Start Docker Desktop.
3. In the project folder run `docker compose up --build -d`.
4. Visit http://localhost:8080. API at http://localhost:8080/api/docs.
5. Check `docker compose logs -f backend`. Stop with `docker compose down` (do not add -v unless you intend to erase all data).

PostgreSQL holds authoritative metadata and audit records; MongoDB mirrors audit events, Redis caches session lifecycle state. SQL checks remain authoritative for access and revocation. Data resides in named volumes. Back up the backend keyring together with database and storage. Never expose database ports publicly.

## Optional AWS S3 encrypted storage

Create a private S3 bucket in AWS and disable public access. Give the backend IAM identity narrowly scoped GetObject, PutObject, DeleteObject permission on the bucket's trustshare/ prefix. Set S3_BUCKET and AWS_DEFAULT_REGION. Use a secure AWS credential provider/role or inject environment credentials securely. Never commit credentials. Set S3_ENDPOINT_URL for a compatible private object store if needed. Do not toggle storage backends on an existing dataset without an explicit migration.
Only AES ciphertext is placed in the bucket. AWS also supplies transport security with its normal HTTPS endpoints. The wrapping keyring is not uploaded to S3.

## Optional SMTP

Set SMTP_HOST, SMTP_PORT (587 STARTTLS), SMTP_USER, SMTP_PASSWORD and SMTP_FROM. The application attempts email for sharing, security, expiration, invitations and announcements. In-app notifications work without SMTP. Recovery codes work offline; email reset tokens expire in 20 minutes.

## Optional Google OAuth2 / OIDC

Create a Google OAuth web client. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and PUBLIC_BASE_URL in backend/.env (local) or in the Docker root .env. Register the exact callback:
`PUBLIC_BASE_URL/api/auth/oidc/callback` (replace PUBLIC_BASE_URL with the URL, no trailing slash).
Example local URL: http://127.0.0.1:5173/api/auth/oidc/callback.
Google sign-in creates regular accounts only; it does not silently link an existing password account by email. Organization and Administrator use password-based login. Optional MFA is also enforced at ticket exchange.
This integration needs real credentials and verification against Google.

## HTTPS and cloud

For a cloud server, configure a real hostname DNS record pointing to it, change SITE_ADDRESS to your domain and expose HTTP_PORT=80, HTTP_TARGET_PORT=80, HTTPS_PORT=443; allow inbound 80 and 443. Caddy obtains certificates for a domain it can validate. Use strong unique secrets, private networks, encrypted backups, managed keys, monitoring, secure cloud credentials, and review dependencies and application security before exposing to real users. Local default HTTP is not secure for external networks.

Docker, cloud, SMTP and Google are provided as optional integrations/configuration, not a live deployment completed in this environment.
