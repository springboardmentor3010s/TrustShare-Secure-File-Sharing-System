# TrustShare deployment guide

This guide prepares the current app for Render (FastAPI), Vercel (Vite/React),
Neon (PostgreSQL), and AWS S3. Redis Cloud is not required by the application.
Nothing in this guide deploys the app or pushes code. Do not select a Deploy
button or push changes until you are ready and have approved that action.

## 1. What the app needs

- **Backend:** Render runs `backend/main.py` using Uvicorn. Dependencies are
  listed in `backend/requirements.txt`; Render uses `render.yaml`.
- **Frontend:** Vercel builds the `frontend` directory with `npm run build`;
  the output directory is `dist`. `frontend/vercel.json` supports client-side
  routes.
- **Database:** The app uses PostgreSQL through SQLAlchemy and Psycopg 3.
  Neon is suitable. The backend does not create tables or migrate a database
  on startup.
- **File storage:** Uploaded files are encrypted by the backend and stored in
  a private S3 bucket. Render's local filesystem is not used for new uploads.
- **Redis/MongoDB:** Neither is used by the running app. Redis and MongoDB are
  only imported by optional standalone connection-test scripts; do not create
  those services for this deployment.
- **Email:** SMTP is optional. Without SMTP configuration, invitations remain
  available in the authenticated app.

## 2. Prepare a new Neon database safely

1. Sign in to Neon and create a **new project/database for this deployment**.
   Do not point the app at a production or existing database.
2. Copy the database connection string from Neon and keep it private.
3. The backend uses Psycopg 3, so set Render's `DATABASE_URL` to the same
   connection details with the SQLAlchemy driver prefix
   `postgresql+psycopg://`. Preserve Neon’s SSL query parameters, such as
   `sslmode=require`. Do not put this URL in source code or the Vite frontend.
4. The schema file `backend/proposed_trustshare_schema.sql` is explicitly a
   proposed, fresh-schema initializer. Review it before use. Only if this is a
   newly created, empty Neon database and you have approved initialization,
   run the whole SQL file once in that database's Neon SQL Editor. It starts a
   transaction and fails rather than silently accepting existing objects.
5. Do **not** run that file against a production, populated, or otherwise
   existing database. It is not a migration and may fail or be inappropriate
   for an existing schema. The app's startup health endpoint does not confirm
   that all application tables exist.

## 3. Create a private S3 bucket

1. In AWS, create an S3 bucket in your chosen region. Keep **Block Public
   Access** enabled; the frontend does not access S3 directly.
2. Create an IAM identity with only the S3 permissions the backend needs
   (`s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject`) on this bucket's
   objects. Do not use root-account access keys. Store its access key and
   secret securely; never commit them or enter them in Vercel.
3. The backend sends server-side encryption (`AES256`) with uploads. Its
   storage code reads `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   `AWS_DEFAULT_REGION`, and `AWS_STORAGE_BUCKET_NAME` from the environment.
   S3 bucket CORS is not needed for this server-to-server access pattern.

## 4. Configure and deploy the backend on Render

1. Before deployment, create strong secrets locally; do not paste them into
   this guide, Git, or the frontend. Generate the AES key with
   `python -c "import secrets; print(secrets.token_hex(32))"` and use it as
   `AES_SECRET_KEY`. It must be exactly 64 hexadecimal characters. Generate
   `JWT_SECRET_KEY` with
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. In Render, create a **Blueprint** from the GitHub repository and select
   branch `HamsiniPenugonda`. Creating/syncing a Blueprint creates cloud
   resources and can trigger the first deployment; do this only after you
   approve deployment. The root `render.yaml` defines a Python web service,
   health check `/health`, dependency install command, and Uvicorn start
   command. Automatic deploys on later commits are disabled in the blueprint.
3. Enter the requested values privately in Render when prompted, or in the
   service's **Environment** settings:
   - `DATABASE_URL`: the Neon URL described above.
   - `JWT_SECRET_KEY`: the generated JWT signing secret.
   - `AES_SECRET_KEY`: the generated 32-byte AES key as hex.
   - `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
     `AWS_DEFAULT_REGION`, `AWS_STORAGE_BUCKET_NAME`: the restricted AWS
     identity and bucket details.
   - `TRUSTSHARE_CORS_ORIGINS`: the exact Vercel production origin, for example
     `https://your-project.vercel.app` (no path or trailing slash). Separate
     multiple allowed origins with commas; add a preview origin only if you
     need to test previews.
   - `FRONTEND_URL`: that same frontend origin; team invitation emails link
     users back to it.
4. Do not set `AES_CURRENT_KEY_VERSION` unless you have also configured the
   corresponding key. It defaults to `1`. `AES_SECRET_KEY_V2` is only for a
   planned key rotation. Preserve every key version needed to decrypt existing
   files; losing a key can make those files unrecoverable.
5. Optional email delivery uses `SMTP_HOST`, `SMTP_PORT`, `SMTP_EMAIL`, and
   `SMTP_PASSWORD`. Leave them unset if you do not configure an SMTP provider.
   Do not configure `REDIS_*` for this app.
6. Before selecting a manual deployment, double-check the branch and all
   environment values. After deployment, confirm Render reports the service
   healthy and `/health` returns `{"status":"Backend is running"}`. Check
   Render logs for database connection/schema errors; `/health` alone does not
   prove database readiness.

## 5. Configure and deploy the frontend on Vercel

1. Import the same GitHub repository in Vercel and select branch
   `HamsiniPenugonda`. Vercel may build and deploy as soon as you finish
   importing the project; do not finish the import until deployment is
   approved.
2. Set **Root Directory** to `frontend`. Use `npm run build` as the build
   command and `dist` as the output directory. Use Node.js 22.13 or newer.
   Vercel normally detects the Vite framework and `npm ci` install command
   automatically.
3. Set the `VITE_API_BASE_URL` environment variable to the Render service's
   base URL, for example `https://trustshare-api.onrender.com`. Do not add a
   trailing slash or `/docs`. This value is public in the built frontend and
   must contain no credentials or secrets.
4. Deploy only when approved. Copy the resulting Vercel production origin
   (scheme and host only) into Render's `TRUSTSHARE_CORS_ORIGINS` and
   `FRONTEND_URL`, then redeploy/restart the backend after approving that
   action. If the Vercel domain changes, update those Render values.

## 6. Verify the live app

1. Open the Vercel site and confirm the UI loads.
2. Register a test account, sign in, and check browser developer tools for
   failed requests or CORS errors.
3. With a non-sensitive test PDF or image, confirm upload, list, download,
   decrypt, and delete. Confirm the S3 object is private and the upload is
   encrypted.
4. Check Render logs for successful database connection and schema checks.
   If registration or login reports a database/schema error, stop and correct
   the Neon URL/schema; do not run SQL against an existing production database.
5. Keep all secrets in Render's environment settings and never add real values
   to `.env.example`, Vercel, screenshots, or logs.

## Local checks before deployment

From `backend`, install dependencies with `python -m pip install -r
requirements.txt`, then run `python -m unittest discover -s tests`. From
`frontend`, run `npm ci`, `npm test`, `npm run lint`, and `npm run build`.
These checks do not contact Neon or deploy anything.
