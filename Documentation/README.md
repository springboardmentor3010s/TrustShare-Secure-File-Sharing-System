# TrustShare — Secure File-Sharing System

A full-stack secure cloud file-sharing platform built to protect sensitive documents using **Server-Side AES-256 Envelope Encryption**, **Zero-Knowledge Admin Privacy**, and **4-Role Access Control (RBAC)**.

---

## 🌐 Live Deployment Links
- **Live Frontend Web App (Vercel):** `https://trustshare-web-app.vercel.app/`
- **Live Backend API (Render):** `https://trustshare-secure-file-sharing-system-2.onrender.com/`
- **Interactive API Docs (Swagger UI):** `https://trustshare-secure-file-sharing-system-2.onrender.com/docs`

*(Note: The Render backend runs on a free instance and may take 30–40 seconds to wake up on the first request after inactivity.)*

---

## 🔑 Demo Login Credentials

| Role | Email | Password | Access Highlights |
| :--- | :--- | :--- | :--- |
| **System Admin** | `admin@gmail.com` | `admin123` | Zero-Knowledge Privacy, Audit Logs, Security Alerts, Master Key Rotation, PDF Analytics Report |
| **Individual User** | `dharshini@gmail.com` | `dharshini@2008` | AES-256 Encrypted Upload, Folders, Versioning (`v1, v2`), 1-to-1 Temporary Share Links |
| **Team / Org User** | `ram@gmail.com` | `ram@2008` | Create Teams & Sub-Groups, Group File Sharing |
| **Guest User** | `rama@gmail.com` | `rama@2008` | Restricted `View Only` / Conditional Download Access |

---

## 🛡️ Key Features Implemented (Milestones 1–4)
1. **Authentication & Account Security:** JWT Authentication, Multi-Factor Authentication (Email OTP), Google OAuth2 integration, Password Recovery, and `bcrypt` password hashing.
2. **Server-Side AES-256 Encryption & Key Management:** Every uploaded file is encrypted on the FastAPI server with a unique AES-256 key before being stored in cloud object storage (**Filebase S3**), with one-click **Master Key Rotation** for Admins.
3. **Role-Based Access Control (4 Roles):** Strict permission boundaries across **Individual**, **Teams/Organization**, **Guest**, and **Zero-Knowledge Admin** (Admin cannot open or download user files).
4. **File Management & Versioning:** Folder organization, automatic file categorization, search & multi-filtering, and version history tracking (`v1, v2`).
5. **Controlled Sharing & Link Expiration:** Generate secure shareable links with `View Only` or `Download` permissions, expiration timers, link revocation, and download tracking.
6. **Access Monitoring, Alerts & Analytics:** Real-time audit logs, failed-login security alerts, expiration reminders, storage analytics dashboard, and downloadable PDF compliance reports.

---

## 🛠️ Tech Stack
- **Frontend:** React.js (Vite), CSS3, Responsive UI
- **Backend:** Python, FastAPI, SQLAlchemy, Uvicorn
- **Databases & Storage:** PostgreSQL (Render Cloud), MongoDB, Filebase S3 (Encrypted Object Storage)
- **DevOps & Deployment:** Docker, Docker Compose, GitHub (`Shubadharshini-B-C` branch), Render, Vercel

---

## 🐳 Run Locally with Docker
```bash
git clone -b Shubadharshini-B-C https://github.com/springboardmentor3010s/TrustShare-Secure-File-Sharing-System
cd TrustShare-Secure-File-Sharing-System
docker-compose up --build
```
