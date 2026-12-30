<div align="center">

# TrustShare

### Intelligent Encrypted File Sharing & Digital Collaboration Management Platform

**Your files. Your privacy. Your control.**

A secure, role-aware workspace that brings encrypted file storage, controlled sharing, team collaboration and administrative oversight together in one application.

**Infosys Springboard Virtual Internship** · Full-stack project · Four milestones

`Next.js` · `FastAPI` · `AES-256-GCM` · `PostgreSQL` · `Docker`

</div>

---

## First look

![TrustShare login screen with centered sign-in card, secure document illustrations and sharing network](docs/screenshots/login.png)

*The final authentication interface: a centered form, a teal-and-lavender background and visuals representing protected documents and collaboration.*

## About TrustShare

Sharing a document should not mean losing control over it. Ordinary file-sharing workflows often leave users wondering who has access, whether a link is still active and what happens to a file once it reaches cloud storage.

TrustShare was built around a simple idea: **a file owner should be able to decide who gets access, what they can do and when that access ends.**

The platform supports individuals, organizations and administrators. It combines secure authentication, encrypted cloud storage, permission-based sharing, team workspaces, notifications and activity visibility. The project was developed incrementally across four internship milestones, from the initial data model and authentication flow to a responsive application running in Docker.

### Project at a glance

| Area | What TrustShare provides |
| --- | --- |
| Personal workspace | Upload, organize, preview, download and manage documents |
| Encrypted storage | Server-side AES-256-GCM encryption before storing file contents in object storage |
| Controlled sharing | Direct sharing, secure guest links and external email invitations |
| Organization collaboration | Organization memberships, team groups and permission-based file sharing |
| Visibility and accountability | Activity history, share-access logs, notifications and administrative analytics |
| Deployment | Dockerized full-stack environment with persistent database volumes and an Nginx gateway |

**Current status:** source code submitted to the assigned GitHub branch; full-stack Docker deployment completed locally. The public-hosted deployment and its end-to-end verification are a separate final step.

## Explore the workspaces

### Individual dashboard — a personal secure workspace

- Upload supported documents and images (PDF, PNG, JPG/JPEG and TXT), with a 10 MB per-file limit.
- Create folders, move files, rename them and remove files.
- Preview and download authorized files.
- Share with registered TrustShare users, generate guest-access links or send email invitations.
- Choose view or download permission, set expiration and revoke shares.
- View received files, shared-file history, storage statistics, recent activity and notifications.
- Navigate between sections through the Explore Dashboard menu and sign out securely from the client session.

![TrustShare individual dashboard showing the overview, five summary cards and quick actions](docs/screenshots/individual-dashboard.png)

*Individual workspace overview.*

### Organization dashboard — collaboration with boundaries

- Create or join an organization through the supported account and membership workflows.
- Switch between associated organizations and the personal workspace.
- Manage organization files, folders and members according to the account's organization role.
- Create teams through groups and organize members for targeted collaboration.
- Share organization documents with individuals, groups or the entire organization where permitted.
- Review sent and received shares, preview or download permitted files and manage sharing access.
- Display unread notifications, membership information, group totals and the current access level.

![TrustShare organization dashboard showing membership metrics, team navigation and workspace overview](docs/screenshots/organization-dashboard.png)

*Organization workspace for team collaboration and role-aware access.*

### Administrator dashboard — platform-level visibility

- View total users, enabled accounts, stored files, storage consumption and share statistics.
- Analyze storage usage by user.
- Explore file-type distribution through an interactive donut chart that switches between file count and storage usage.
- Compare cumulative upload, download and share-access activity.
- Review active and inactive shares, account status, recent activity and security-event breakdowns.
- Filter the returned security-event records and manage notifications.

All dashboard analytics are based on the backend's recorded data, rather than hardcoded demonstration numbers. Enabled-account counts should not be interpreted as live user presence.

![TrustShare administrator dashboard showing usage metrics, activity, storage by user and a file-type donut chart](docs/screenshots/admin-dashboard.png)

*Administrative overview with interactive analytics and activity visibility.*

> Interface screenshots are from the final redesigned frontend running with simulated API responses. Demo names, documents and numerical values are illustrative; real installations display their own backend data.

## Architecture

TrustShare separates the presentation layer, business logic, application data and encrypted file contents. The local Docker environment connects these components through a shared network.

```mermaid
flowchart LR
    U["Individual / Organization / Admin / Guest"] --> G["Nginx gateway<br/>Port 8080"]
    G -->|Pages| F["Next.js + React<br/>Port 3000"]
    G -->|API requests| B["FastAPI<br/>Port 8000"]
    B --> A["Authentication and permission checks"]
    A --> E["File operations and AES-256-GCM"]
    A --> P[("PostgreSQL<br/>Application records")]
    B --> M[("MongoDB<br/>Activity log store")]
    B --> R[("Redis<br/>Short-lived counters")]
    E --> S[("Tigris<br/>Encrypted file objects")]
    B --> N["SMTP<br/>Guest invitations"]
```

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS | Responsive interface, dashboards, forms and guest-access pages |
| Backend | Python, FastAPI, Uvicorn, SQLAlchemy | REST API, authentication, business rules and database access |
| Relational database | PostgreSQL | Users, roles, organization memberships, file metadata, shares and related records |
| Document store | MongoDB | Activity/logging data service |
| In-memory store | Redis | Short-lived security counters and supporting operations |
| Object storage | Tigris, S3-compatible API, Boto3 | Remote storage of encrypted file contents |
| Security | Cryptography, bcrypt, JWT, SHA-256 share-token hashing | Password hashing, authenticated encryption, authentication and share-token handling |
| Email | SMTP, Python email service | External file-sharing invitations |
| Infrastructure | Docker, Docker Compose, Nginx | Containerized services, health checks, persistent volumes and unified local access |
| Version control | Git and GitHub | Source history and internship project submission |

## A file's journey through TrustShare

The application does not simply upload a readable document to a public link. File content and access information are handled separately.

```mermaid
flowchart LR
    A["1. Choose file"] --> B["2. Authenticate and validate upload"]
    B --> C["3. Encrypt file contents"]
    C --> D["4. Store ciphertext in object storage"]
    B --> M[("Metadata in PostgreSQL")]
    D --> E["5. Create share with permission and expiry"]
    M --> E
    E --> F["6. Recipient requests access"]
    F --> G{"Valid share and permitted action?"}
    G -->|Yes| H["Retrieve and decrypt on server"]
    H --> I["Preview or authorized download"]
    G -->|No| J["Reject access"]
    I --> K["Record activity / share access"]
```

### Sharing, designed around the recipient

| Sharing method | Best suited for | How it works |
| --- | --- | --- |
| TrustShare user | An existing registered user | The owner selects the recipient; the share appears in the recipient's Shared with Me section. |
| Copy link | A recipient outside the platform | A guest-access URL carries a random share token that is verified by the backend. |
| Email invitation | An external email recipient | The server sends an invitation with an Open shared file button leading to guest access. |
| Organization member | A specific colleague | Access follows organization membership and the selected permissions. |
| Team group | A collaboration team | The owner shares with a defined group of organization members, subject to role checks. |
| All organization members | Organization-wide documents | This broader scope is available to authorized organization administrators. |

**View** permission permits preview through the application while disabling the protected download operation. **Download** permission permits preview and download. Expiry and revocation are enforced by backend access checks. View-only access is not a digital-rights-management guarantee: a recipient who can see content may still capture what is displayed.

## From concept to working platform: the four milestones

| Milestone | Development focus | What was built |
| --- | --- | --- |
| **1 — Foundations** (Weeks 1–2) | Build the core system | FastAPI and Next.js project setup, databases and schema, registration/login, JWT authentication, user roles, file and folder management, activity-record foundations |
| **2 — Secure storage and sharing** (Weeks 3–4) | Protect files and control access | AES-256-GCM encryption/decryption, Tigris integration, secure share tokens, direct sharing, expiry and revocation, guest preview and permissions |
| **3 — Monitoring and notifications** (Weeks 5–6) | Improve visibility and accountability | Security-event recording, failed-login monitoring, suspicious-activity checks, share-access and activity logs, notifications, administrative reports and analytics |
| **4 — Integration and delivery** (Weeks 7–8) | Complete and validate the platform | Organization workspaces, group sharing, email invitations and guest access, responsive UI improvements, interactive admin charts, functional regression testing, Docker deployment and GitHub submission |

The development process was iterative. Rather than treating each module as an isolated feature, the workflows were repeatedly validated across the frontend, API, databases and storage layer.

### Engineering lessons and fixes

- **Upload contract alignment:** matched the frontend multipart form field to the FastAPI endpoint, resolving HTTP 422 upload errors.
- **Sharing integration:** reconciled the personal sharing routes and response fields so direct shares, copy-link URLs and guest-access pages work with the backend token flow.
- **Permissions and decryption:** investigated preview/download failures and distinguished missing storage objects from incompatible historical encryption formats.
- **Email invitations:** corrected the generated URL and restored the invitation's clickable button. The URL is configured through `APP_BASE_URL`, not a hardcoded temporary tunnel.
- **Container reliability:** corrected Redis authentication and health checks, and configured the backend to resolve the database service names inside Docker.
- **User experience:** refined the notification layering, file actions, workspace navigation, mobile alignment, login/register illustrations and analytics charts while preserving the established frontend API contracts.

## Security model

Security controls are applied at the server, not only through visible UI buttons.

| Control | Purpose |
| --- | --- |
| Password hashing | bcrypt is used instead of storing plaintext passwords. |
| JWT authentication | Protected application routes require a valid authentication token. |
| Role and membership checks | Distinguish personal, organization and administrator permissions. |
| AES-256-GCM | Encrypt file contents on the server before object storage and authenticate the ciphertext. |
| Share-token hashing | Guest share tokens are generated randomly and stored as SHA-256 hashes for lookup. |
| Expiration and revocation | Reject access when a share is expired or revoked. |
| Access-level enforcement | Check authorized preview and download actions for recipients. |
| Security and activity records | Record relevant actions and suspicious events for review. |
| Environment configuration | Keep credentials, JWT secrets, file encryption keys and storage secrets outside source control. |

> **Encryption scope:** TrustShare uses server-side encryption. The server handles encryption and authorized decryption; this is not client-side end-to-end encryption. Losing or replacing the key used to encrypt an existing object can make that object unreadable.

## Repository structure

```text
TrustShare/
├── backend/
│   ├── routers/
│   │   ├── auth.py
│   │   ├── files.py
│   │   ├── sharing.py
│   │   ├── organizations.py
│   │   ├── organization_files.py
│   │   ├── organization_sharing.py
│   │   ├── notifications.py
│   │   └── admin.py
│   ├── migrations/
│   ├── scripts/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── dependencies.py
│   ├── security.py
│   ├── encryption.py
│   ├── cloud_storage.py
│   ├── email_service.py
│   ├── notification_service.py
│   ├── schema.sql
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── app/
│   │   ├── _components/
│   │   ├── admin/
│   │   ├── dashboard/
│   │   ├── organization/
│   │   ├── guest-access/
│   │   ├── login/
│   │   ├── register/
│   │   ├── globals.css
│   │   └── layout.tsx
│   ├── public/
│   ├── package.json
│   └── Dockerfile
├── docs/
│   └── screenshots/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── docker-compose.demo.yml
├── nginx-demo.conf
├── LICENSE
└── README.md
```

The root `README.md` documents the whole platform; the frontend's separate README is not the main project documentation. Local environment files, uploaded user documents, dependencies and generated build artifacts are intentionally excluded from the repository.

## Run TrustShare locally

### Requirements

- Git and Docker Desktop (or Docker Engine with Docker Compose).
- A configured private S3-compatible Tigris bucket and access credentials.
- A configured SMTP email account for external invitations.
- The project's required environment variables, including the database passwords, authentication signing secret and file encryption key.

The Docker images include the runtime dependencies for the backend and frontend. Python 3.13 and Node.js 24 are used by the project's Dockerfiles.

### 1. Clone the project

```powershell
git clone --single-branch --branch Korupally-Shriya https://github.com/springboardmentor3010s/TrustShare-Secure-File-Sharing-System.git TrustShare
cd TrustShare
```

### 2. Configure the environment

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Replace the placeholders in the newly created `.env` file using your own development credentials. Use the exact variable names expected by the provided template and the backend configuration.

| Configuration | What to provide |
| --- | --- |
| PostgreSQL | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` |
| MongoDB | `MONGO_INITDB_ROOT_USERNAME`, `MONGO_INITDB_ROOT_PASSWORD` |
| Redis | `REDIS_PASSWORD` |
| Authentication | The JWT signing secret expected by `backend/security.py` |
| File encryption | `FILE_ENCRYPTION_KEY`, using the 32-byte key encoding expected by `backend/encryption.py` |
| Object storage | The bucket, S3-compatible endpoint, access key and secret key required by `backend/cloud_storage.py` |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_EMAIL`, `SMTP_PASSWORD` |
| External invitation URL | `APP_BASE_URL=http://localhost:8080` for local gateway testing |

Docker Compose configures the backend's database hosts as the service names `postgres`, `mongodb` and `redis`. Local credentials must never be committed, included in screenshots or shared in a public report.

**When using an existing database or encrypted files, preserve the original database credentials and encryption key.** For a fresh installation, create independent strong secrets in the required formats. Do not reuse real production credentials in a demo installation.

### 3. Initialize data services and start the application

Start Docker Desktop and, from the project root, run:

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d postgres mongodb redis
```

A new database must have the application schema and required role records. The repository includes `backend/schema.sql`, `backend/migration.sql` and the organization-group/sharing SQL in `backend/migrations/`. Review the schema and the startup initialization in `backend/main.py`; apply only the initialization and pending migrations needed by the target database.

For example, if the base schema must be initialized manually on a new, empty database using the example database names:

```powershell
Get-Content -Raw .\backend\schema.sql | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U trustshare_user -d trustshare_db
```

Replace the example user and database names if the local `.env` uses different values. Do not replay initialization or migrations blindly against an existing database. After initialization, bring up the complete stack:

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --build
```

### 4. Verify the running services

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml ps
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8000/health/databases
```

| Address | Purpose |
| --- | --- |
| [http://localhost:8080](http://localhost:8080) | Main application through the gateway |
| [http://localhost:3000](http://localhost:3000) | Direct frontend access |
| [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) | FastAPI Swagger documentation |
| [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) | Backend health endpoint |

The application opens at the registration screen. Register a personal or organization account and sign in. Administrator functionality requires an authorized administrator account.

### 5. Rebuild or stop the environment safely

To rebuild only the frontend after an interface change:

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --no-deps --build frontend
docker compose -f docker-compose.yml -f docker-compose.demo.yml restart gateway
```

To apply a backend environment change, such as a new `APP_BASE_URL`:

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --no-deps --force-recreate backend
docker compose -f docker-compose.yml -f docker-compose.demo.yml restart gateway
```

To stop the stack while keeping its containers and data:

```powershell
docker compose -f docker-compose.yml -f docker-compose.demo.yml stop
```

Avoid `docker compose down -v` unless you deliberately want to delete the database volumes.

## Testing and validation

Testing included authentication, file-management operations, sharing permissions, guest access, organization collaboration, activity and notification workflows, admin reporting and container health.

| Test area | Validation |
| --- | --- |
| Authentication | Registration, valid login, invalid login and logout checklist |
| File operations | Upload, preview, download, folder creation, move, rename and delete checklist |
| Personal sharing | Registered-user sharing, copy-link creation, guest access and email invitation workflows |
| Organization collaboration | Individual, team-group and organization-wide shares |
| Authorization | View/download permission, expiry, revocation and role-related behavior |
| Monitoring | Notifications, security-event records and administrative analytics |
| Interface | TypeScript checks, successful Next.js production builds, desktop/mobile rendering and navigation checks using sample API responses |
| Infrastructure | Local Docker service health and PostgreSQL, MongoDB and Redis connectivity |

The final internship test checklist was reported executed. Core file and sharing workflows were reported working for newly uploaded files. The final UI changes were additionally checked in a production frontend build with simulated API responses; those interface tests do not prove live email delivery or real database authorization.

**Known compatibility issue:** some older files created during an experimental per-file encryption change were reported to fail decryption, even though new files worked. Recovering those objects requires their original compatible encryption scheme and key material, not deleting or recreating the database. External access also requires a stable reachable application URL; old email invitations retain the URL used when they were generated.

This project is a functional internship implementation, not an independently penetration-tested or security-certified production service. Additional negative authorization tests, byte-for-byte file integrity comparisons, load testing and operational monitoring would be valuable before broader use.

## Deployment: local versus public

TrustShare has been containerized with Docker Compose. The frontend, backend, PostgreSQL, MongoDB, Redis and Nginx gateway run as services; encrypted file objects are stored remotely in Tigris.

| Deliverable | Status |
| --- | --- |
| Complete source code | Submitted to the assigned GitHub branch |
| Dockerized local application | Implemented and run locally |
| Frontend production build | Verified |
| Local database connectivity | Verified |
| Public application URL | To be configured and verified |

The public deployment is distinct from submitting source code to GitHub or starting local Docker containers. It requires a reachable frontend and API, accessible data services, appropriate secrets and HTTPS configuration. A permanent public application URL should be set as `APP_BASE_URL` when deployed. Localhost guest invitations are suitable only for testing from the host computer, and temporary tunnel URLs are not permanent deployment addresses.

## What makes this project meaningful

TrustShare connects three concerns that are often treated separately: **file protection, collaboration and accountability**. A user can upload a document, choose who receives it, restrict how it is accessed, monitor activity and revoke access when it is no longer needed. Organizations gain group-based collaboration, while administrators gain a measurable view of platform usage and security records.

The project also reflects the end-to-end software development lifecycle: requirements, database design, API development, frontend integration, security controls, defect correction, usability improvements, testing, containerization and version-controlled delivery.

### Future scope

- Complete the permanent public deployment and test it end to end over HTTPS.
- Introduce a versioned encryption-key migration path for historical files.
- Expand automated integration, authorization and recovery tests.
- Add scheduled maintenance and monitoring, including expiry-reminder automation.
- Improve backup and restoration procedures and operational key management.

---

**Developed by Korupally Shriya Reddy**  
Infosys Springboard Virtual Internship

TrustShare — built to make file sharing more controlled, collaborative and accountable.
