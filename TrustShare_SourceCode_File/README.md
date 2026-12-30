# TrustShare — Secure File Sharing & Organization Collaboration

Updated complete academic project, built from the supplied Milestone 3 archive.
Includes the three-role workflow and missing local features from the project brief.

## Windows: easiest way to run it

1. Extract the **whole ZIP** into a new empty folder (right-click → Extract All).
2. Open that folder. You should see `SETUP.bat`, `START.bat`, `backend` and `frontend` together.
3. Install Python 3.11 and Node.js LTS if not already installed.
4. Double-click **SETUP.bat** once. Wait for **Setup complete**.
5. Double-click **START.bat**. Keep the two server windows open.
6. Open **http://127.0.0.1:5173/** in your browser. API docs: **http://127.0.0.1:8001/docs**.

The commands below are equivalent if you prefer VS Code PowerShell, from the extracted folder:
```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\run.ps1
```
If a previous TrustShare is still running, close its server windows first (Ctrl+C).
Port 8001 avoids the earlier Windows port 8000 issue. Port 5173 is fixed so the frontend URL is predictable.

## Account roles

| Role | How to get it | What it can do |
| --- | --- | --- |
| Administrator | Built-in local demo administrator | Approve/reject organizations, manage accounts, review file metadata, monitor audit/security events, view system analytics, rotate wrapping keys |
| Organization | Register as Organization, wait for admin approval | Upload encrypted official documents, invite regular users, publish priority announcements with view/download permissions, monitor own files/activity |
| User | Register as User | Upload/search/organize files, share with expiry/permissions, preview authorized files, accept organization invitations, view priority notices and personal reports |

### First login (Administrator)
- Account type: **Administrator**
- Email: **admin@trustshare.local**
- Password: **ChangeMe123!**
- You must change this temporary password immediately. Remember your new password.
- No pre-created regular or organization accounts. Make them yourself using Create account.

## What is implemented

- Three distinct role dashboards; authorization checks enforced in the API, not just the menu.
- Organization approval, member invitations and acceptance, member removal, scoped official announcements sorted Urgent → Important → Normal.
- Secure upload validation; unique AES-256-GCM file key, random nonce, authenticated ciphertext, wrapped data keys and admin wrapping-key rotation.
- Local encrypted storage by default. Configurable **private AWS S3 / S3-compatible storage** adapter.
- Folder/category filtering, name/type search, move files, upload new versions, file metadata including SHA-256 digest.
- Recipient-specific temporary secure links, view/download permissions, revocation and automatic expiry.
- In-app PDF/image/text previews; decryption in backend memory after access authorization.
- JWT authentication, Argon2 password hashing, database-backed revocable sessions, account recovery codes, optional authenticator MFA.
- Optional Google OAuth2/OIDC authorization-code flow for regular users, and optional SMTP recovery and notifications.
- User/admin/organization activity, audit logs, notifications, security alerts for repeated failed login, unauthorized access and download spikes; expiration reminders.
- Analytics, storage usage, CSV activity/security exports, admin metadata monitoring.
- Optional Docker Compose deployment with PostgreSQL, MongoDB audit mirror, Redis session cache, and Caddy reverse proxy / automatic TLS with a configured domain.

## Test and demonstration

- Open **docs/DEMO_GUIDE.md** for the exact step-by-step demonstration.
- Open **docs/ARCHITECTURE.md** for architecture, data flow and code locations.
- Open **docs/MILESTONE_CHECKLIST.md** for status against the four project milestones.
- Double-click **TEST.bat** after setup to run automated tests. These create a temporary database and do not affect your own accounts.

## Important limitations / safe-use notes

This is a local academic project, not a production security certification. All features in the default local flow run without external accounts. PostgreSQL, MongoDB, Redis, S3, Google login, SMTP and HTTPS deployment require separate infrastructure and configuration (see DEPLOYMENT.md). They are not live services in this ZIP. External integrations must be tested on the configured services before claiming a cloud deployment.

View-only means the application's download endpoint is blocked. Preview necessarily delivers content to authorized viewers' browsers; it cannot prevent screenshots, copying, browser devtools or screen recording. It is not digital rights management. File-type validation is limited; no antivirus or content sanitization service is included. Admins see metadata, not unrestricted private files. Logs are application audit records, not tamper-proof. The project uses local HTTP during demo only, so never use real sensitive data on an untrusted network.

There is intentionally no pre-existing database, uploaded document, secret key or real user data in this archive. The original archive stored files unencrypted; use a fresh folder and fresh accounts, rather than copying the old database into this version.

**Do not delete or share** `backend/keyring.json`, `backend/.env`, database or encrypted storage if you want to keep your data. Back them up privately together. Losing the keyring makes encrypted files unrecoverable. A production system should use managed KMS, secrets, durable storage, hardened authentication, least privilege, backups and further security review.


## Four supported roles

- **Individual User:** upload, download, organize, share, manage permissions and expiry, and review activity.
- **Organization:** manage its profile and members, share files with accepted members, manage announcements/shared folders, and review activity.
- **External User:** no account required. An owner can create a time-limited link with view-only or view-and-download permission. Links can be revoked at any time.
- **Admin:** platform, account, role/approval, security and activity monitoring. Admin accounts do not upload or download user file contents.

External links are bearer credentials: send them only to the intended recipient. Anyone holding an active link can use its granted permission until expiry or revocation.
