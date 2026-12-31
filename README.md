# TrustShare v2.0 — Intelligent Encrypted File-Sharing & Digital Collaboration Platform

> **Infosys Springboard Internship Project** — Complete end-to-end implementation across **Milestones 1–4** by **Ayushman Saha**.

TrustShare is a security-first encrypted file-sharing and team collaboration platform built with **Next.js 15 (React 19 + TypeScript)**, **FastAPI (Python 3.12)**, **MySQL / TiDB Cloud (TLS)**, **Supabase Private Object Storage**, and **AES-256-GCM Envelope Encryption**.

- **Live Backend Health:** `https://trustshare-backend-2tf0.onrender.com/api/health`
- **GitHub Repository:** `https://github.com/ayushmansaha1013/TRUSTSHARE`
-**Link of live website** 'https://trustshare-rho.vercel.app'
---

## Key Highlights & Verified Metrics

| Metric | Verified Result |
| :--- | :--- |
| Automated Backend Tests (`pytest -v`) | **12 / 12 passed** (`26.17 s`, 0 failures) |
| Frontend Production Build (`next build`) | **14 / 14 routes compiled** (`9.7 s`, 0 TypeScript errors) |
| AES-256-GCM Decryption (1 MB) | **0.44 ms** (`2,294.1 MB/s`) |
| 1 MB Encrypted API Download | **2,230.27 ms → 68.67 ms** (**32.5× faster**, −96.9%) |
| 10 Concurrent Share Downloads | **16,789.17 ms → 712.9 ms** (**23.5× faster**, −95.8%) |
| Live Cloud Stack | Render Docker + Vercel + TiDB Cloud MySQL (TLS) + Private Supabase Storage |

---

## Implemented Modules (Milestones 1–4)

### Milestone 1 — Authentication, 4 Role Portals & Free TOTP 2FA
- **4 Dedicated Entry Portals** on `/login` and `/register` (with interactive 3D Vault UI):
  - **Individual** (`/dashboard`) — personal encrypted vault, share links, and insights
  - **Organization** (`/teams`) — auto-provisioned multi-tenant workspaces and member management
  - **External** (`/shared`) — strictly read-only guest portal for received files
  - **Admin** (`/admin`) — platform governance, 12-service health grid, user controls, and optional `ADMIN_SETUP_CODE` gate
- Salted `bcrypt` password hashing, JWT Access (15 min) + Refresh (7 days) tokens with `jti` session revocation
- **Free Offline TOTP 2FA** (`pyotp` + `qrcode`, compatible with Google Authenticator, Microsoft Authenticator, and Authy at $0 cost)
- **6 One-Time Backup Recovery Codes** (`XXXX-XXXX`, stored as SHA-256 hashes) + **Admin Reset 2FA** recovery
- OTP password recovery (10-minute expiry, auto-revokes active sessions) & Google OAuth2 demo flow

### Milestone 2 — Encrypted File Vault & Key Management
- **Server-Side AES-256-GCM Envelope Encryption**: every file gets a unique random 256-bit Data Encryption Key (DEK) and 96-bit nonce, with AAD bound to `file:<id>:v:<version>`
- **HKDF Key Rotation (`v1 → v2`)**: seamless backward-compatible decryption across key versions
- **Tamper Detection**: 1-byte modification in stored `.enc` blobs fails GCM authentication immediately
- Folder hierarchy CRUD, search/filtering/sorting, file versioning, path traversal sanitization, 25 MB upload cap, and IDOR isolation

### Milestone 3 — Secure Sharing, Analytics & Intrusion Detection (IDS)
- Cryptographic shareable links (`SHA-256(token)` stored in DB — never plaintext tokens)
- Access levels (`public`, `authenticated`, `specific_email`), permissions (`view` vs. `download`), optional password, expiry (`410 Gone`), instant revocation (`403`), and **atomic SQL `max_downloads` enforcement**
- Real-time IDS alerts for brute-force logins (`429`) and share-link probing, Z-score anomaly risk scoring, in-app alert bell, and downloadable CSV/JSON audit & analytics reports

### Milestone 4 — Multi-Tenant Custom Roles, Docker, Testing & Cloud Deployment
- **Custom Workspace Roles & Role-Based 2FA Gate**: organization owners/admins can create custom roles (e.g., `Manager`, `Security Manager`) with granular permissions and `Require 2FA` enforcement (`403` gate until 2FA is enabled)
- **API Gateway & Observability**: security headers (`X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`), rate-limit headers, optional signed math Captcha, Prometheus `/api/metrics`, and Grafana datasource provisioning
- **Docker & CI/CD**: `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` (FastAPI, Next.js, MySQL, Nginx, Prometheus, Grafana), and GitHub Actions CI (`.github/workflows/ci.yml`)
- **Performance Optimization**: switched encrypted downloads from chunked `StreamingResponse` to direct binary `Response` (**32.5× faster** single download, **23.5× faster** concurrent downloads)

---

## Demo Accounts (Password: `TrustShare@2026`)

| Portal Role | Email | Default Landing View |
| :--- | :--- | :--- |
| Individual | `individual@trustshare.app` | `/dashboard` |
| Organization | `org@trustshare.app` | `/teams` |
| External Guest | `external@trustshare.app` | `/shared` |
| Admin | `admin@trustshare.app` | `/admin` |

---

## Local Setup

### Option A — Docker Compose (Full Stack)
```powershell
docker compose up -d
```
Services started: Next.js frontend, FastAPI backend, MySQL, Nginx reverse proxy, Prometheus, and Grafana.

### Option B — Manual Local Run (Windows PowerShell)

**1. Backend (FastAPI):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs` *(uses SQLite by default if `DATABASE_URL` is not set to MySQL).*

**2. Frontend (Next.js 15):**
```powershell
cd frontend
npm install
npm run dev
```
App URL: `http://localhost:3000`

**3. Run Automated Tests & Benchmarks:**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts\benchmark_performance.py
```

---

## Production Cloud Architecture ($0/month)

| Layer | Service | Role |
| :--- | :--- | :--- |
| **Frontend** | Vercel | Hosts Next.js 15 UI over HTTPS (`NEXT_PUBLIC_API_URL` → Render) |
| **Backend API** | Render (Docker) | Builds & runs `backend/Dockerfile` over HTTPS |
| **Database** | TiDB Cloud Serverless MySQL | Stores users, roles, file metadata, share rules, and audit logs over TLS (`DB_SSL=true` + `certifi`) |
| **Encrypted Files** | Supabase Private Storage | Persists AES-256-GCM `.enc` blobs in private bucket `trustshare-encrypted` |

---

## Included Project Deliverables

- `TrustShare_Infosys_Springboard_Presentation.pdf` — Final milestone slideshow (Milestones 1–4)
- `TrustShare_Infosys_Springboard_Report.pdf` — Comprehensive 12-page internship report
- `TrustShare_Milestone4_Testing_Document.pdf` — 10-page Milestone 4 QA, security testing, and benchmark record
- `TrustShare_IEEE_Paper.pdf` — IEEE-formatted technical paper
- `DEPLOY_RENDER_VERCEL.md` — Step-by-step cloud deployment guide
