# TrustShare

TrustShare is a file-sharing application with a Next.js frontend and a FastAPI backend. Files are encrypted by the backend before storage. Owners can share them with registered users or create temporary access links.

## Implemented features

- Account registration, Argon2id password hashing, JWT login, refresh sessions, logout, and one-time password reset tokens sent by SMTP.
- File upload, listing, rename, preview, download, and deletion.
- AES-256-GCM encryption with a unique data-encryption key (DEK) and nonce per uploaded file.
- DEKs wrapped with a configured local key-encryption key (KEK), or AWS KMS when configured.
- Local filesystem storage by default, with an optional private AWS S3 storage adapter.
- Authenticated user sharing with `view` or `download` permission, recipient listings, and owner-controlled revocation.
- Temporary sharing links with a custom date and time for expiry, a maximum-use limit, and revocation.
- Share-token hashes stored in the database; the raw link token is returned only when the link is created.
- Backend authorization before file retrieval. Encrypted bytes are fully decrypted and authenticated before plaintext is returned.
- PDF preview through local PDF.js, plus image and plain-text previews. Other file types can be downloaded.
- MongoDB audit event recording and basic administrator user-management and analytics API routes.

The interface's `view` permission controls access through TrustShare; it cannot prevent screenshots, copying, or other capture after content is displayed.

## Requirements

- Windows with Docker Desktop running (Docker Desktop may use WSL 2 internally).
- Node.js and npm for the frontend.
- Python 3.11+ only if running the backend outside Docker.

PostgreSQL, MongoDB, and Redis do not need to be installed separately when using Docker Compose.

## First-time setup (Windows CMD)

Open Command Prompt in the project folder:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare"
```

Create the environment file if it does not exist:

```cmd
copy .env.example .env
```

Generate a random 32-byte local key:

```cmd
python -c "import secrets; print(secrets.token_hex(32))"
```

Open `.env`:

```cmd
notepad .env
```

Set `KEK_KEY` to the generated 64-character hexadecimal value. Also replace the `JWT_SECRET` placeholder with a long random secret. Keep both values private and back them up securely. **Do not change `KEK_KEY` after uploading files**; existing file keys need it for decryption.

Password reset email is optional for general use, but requires working SMTP settings. See [Password reset email](#password-reset-email).

Install frontend packages once:

```cmd
cd frontend
npm.cmd install
cd ..
```

## Run TrustShare

Start Docker Desktop and wait for it to be ready. In the first CMD window, start the databases and backend:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare"
docker compose up --build
```

Keep that window open. The first run downloads and builds the containers; later starts are usually faster.

In a second CMD window, start the frontend:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare\frontend"
npm.cmd run dev
```

Open:

- Application: <http://localhost:3000>
- Backend API documentation: <http://localhost:8000/docs>
- Backend health check: <http://localhost:8000/health>

Register an account, sign in, and use **My Files** to upload and share files.

## Run it again later

Keep the existing `.env` and `KEK_KEY`. Start Docker Desktop, then run `docker compose up` from the project folder. Start the frontend in a second CMD window with `npm.cmd run dev` from `frontend`.

If source or dependency files have changed and need rebuilding, stop the services with `Ctrl+C` and run:

```cmd
docker compose up --build
```

Stop the frontend and backend with `Ctrl+C` in their respective CMD windows. Docker data remains stored between runs.

To remove containers while retaining database and uploaded-file data:

```cmd
docker compose down
```

To remove Docker images and all TrustShare database and uploaded-file volumes as well:

```cmd
docker compose down --rmi all --volumes --remove-orphans
```

The second command permanently deletes TrustShare data from Docker volumes. Project source files are not removed.

## File retrieval and sharing

### Retrieve a file

The backend checks the authenticated user's ownership or permission before accessing the stored object. It retrieves the ciphertext, unwraps the DEK, and verifies the AES-GCM authentication tag. If authentication fails, the file is not returned as a valid download or preview.

- `GET /files/{file_id}/content`: owner or registered recipient with `view` or `download` permission.
- `GET /files/{file_id}/download`: owner or registered recipient with `download` permission.

The UI provides previews for PDFs, images, and plain text. Other file types should be downloaded.

### Share with a registered user

From **My Files**, choose **Share**, select **Registered user**, enter the recipient's registered email address, and set `view` or `download` permission. Owners can review and revoke recipient permissions in the same dialog. Recipients find accessible files in **Shared Files**.

### Create a temporary link

From **My Files**, choose **Share** and select **Temporary link**. Choose the permission, a local date and time for expiry, and optionally a maximum number of accesses. Expiration must be in the future and within 30 days. The selected local time is sent with its timezone offset and stored as UTC.

The link is a bearer credential: anyone who has it can use it until it expires, reaches its limit, or is revoked. Share it only with the intended recipient. The URL token is shown once at creation; only its SHA-256 hash is stored. Owners can review link status and revoke links in **Shared Files**.

## Encryption and key configuration

For local development, set `KEK_KEY` in `.env` to the generated 32-byte hexadecimal value. The backend generates a separate random AES-256 DEK for each file and wraps that DEK with the KEK.

For AWS KMS-managed wrapping, set `AWS_KMS_KEY_ID` and `AWS_REGION`. The backend role or credentials need permission to generate, encrypt, and decrypt data keys. Keep the key and its permissions protected. Existing file keys must remain decryptable using the KMS key or KEK that originally wrapped them.

## Optional AWS S3 storage

Local filesystem storage is the default. To use S3, configure `.env`:

```dotenv
STORAGE_BACKEND=s3
S3_BUCKET=your-private-bucket
S3_PREFIX=trustshare
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
```

Use an IAM role where possible, rather than static credentials. Restrict its S3 permissions to the application's bucket and prefix and allow only the required object operations (`s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject`). Keep S3 Block Public Access enabled and require TLS. The application encrypts files before upload; S3 server-side encryption is also requested (`AES256` by default).

For S3 SSE-KMS, set `S3_SSE_ALGORITHM=aws:kms`, set `S3_KMS_KEY_ID`, and grant the backend identity the required KMS permissions.

## Password reset email

The forgot-password screen sends reset instructions through SMTP. Configure these values in the root `.env` file:

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-provider-app-password
SMTP_FROM=your-email@gmail.com
SMTP_STARTTLS=true
SMTP_USE_SSL=false
```

For Gmail, use a Google App Password (which requires 2-Step Verification), not your normal account password. Do not commit or share SMTP credentials. For implicit TLS, commonly port 465, set `SMTP_USE_SSL=true` and `SMTP_STARTTLS=false`.

Recreate the backend after editing `.env` so the container receives the new settings:

```cmd
docker compose up --build --force-recreate backend
```

Reset links expire after 30 minutes and can be used once. The API intentionally responds generically so it does not reveal whether an email address belongs to an account. If mail does not arrive, check Spam and inspect backend logs:

```cmd
docker compose logs --tail=50 backend
```

## Run backend locally (without Docker)

The backend defaults to SQLite and local storage when run directly. From CMD:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare\backend"
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

Set `KEK_KEY` in the current CMD window (replace the placeholder with your existing key), then start the server:

```cmd
set KEK_KEY=your-existing-64-character-hex-key
python -m uvicorn app.main:app --reload --port 8000
```

If you use this local option, run the frontend in another CMD window as described above. Local SQLite data is separate from the Docker PostgreSQL database.

## Tests

Run the backend tests from the backend directory:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare\backend"
python -m pip install pytest
python -m pytest -q
```

Build and type-check the frontend:

```cmd
cd "C:\Users\david\OneDrive\Documents\DAVID 10\Java\TrustShare\frontend"
npm.cmd run build
```

