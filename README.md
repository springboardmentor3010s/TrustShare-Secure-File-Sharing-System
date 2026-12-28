# TrustShare – Secure File-Sharing & Digital Collaboration Platform

<p align="center">
  <strong>Secure File Sharing | AES-256-GCM Encryption | Role-Based Access Control</strong>
</p>

---

# 🌐 1. LIVE DEPLOYMENT

TrustShare is deployed using separate frontend and backend cloud services.

| Service | Deployment Link |
|---|---|
| **Live Frontend Application** | https://trust-share-puce.vercel.app |
| **Backend API** | https://trustshare-backend-crpi.onrender.com |
| **Interactive API Documentation** | https://trustshare-backend-crpi.onrender.com/docs |

**Deployment Infrastructure:**
- Frontend hosted on Vercel.
- Backend hosted on Render.
- Database hosted on Supabase PostgreSQL.
- Encrypted files stored in a private Supabase S3-compatible storage bucket.

*Note: The backend uses a free Render instance and may take some time to wake up after inactivity.*

---

# 🐳 2. RUN LOCALLY USING DOCKER

TrustShare supports local execution using Docker and Docker Compose.

### Prerequisites

- Docker Desktop
- Git
- Windows, macOS or Linux

**Download Docker Desktop:** https://www.docker.com/products/docker-desktop/

### Step 1 – Clone the Repository

```bash
git clone https://github.com/springboardmentor3010s/TrustShare-Secure-File-Sharing-System.git

cd TrustShare-Secure-File-Sharing-System
```

### Step 2 – Configure Environment Variables

Configure the required backend environment variables using the provided environment example file.

Do not upload passwords, API keys, database credentials or other sensitive configuration values to GitHub.

### Step 3 – Start the Application

```bash
docker compose up --build
```

This builds the application containers and starts the configured services.

### Step 4 – Access the Application

- **Local Frontend:** http://localhost:8080

### Step 5 – Stop the Application

```bash
docker compose down
```

---

# 3. PROJECT OVERVIEW

TrustShare is a secure web-based file-sharing and digital collaboration platform designed to protect sensitive documents through authentication, role-based access control, server-side file encryption and activity monitoring.

The platform provides a centralized workspace where individuals and organizations can manage files, share documents with authorized users and monitor important activities.

It combines secure file storage, controlled access, encryption and cloud deployment in one application.

## Project Objectives

- Provide secure user authentication and authorization.
- Support individual and organization-based file management.
- Enable controlled file sharing with external users.
- Protect uploaded files using AES-256-GCM encryption.
- Maintain secure encryption-key management.
- Record user activities and security-related events.
- Generate notifications, audit reports and security alerts.
- Monitor file usage and storage analytics.
- Deploy the application using cloud infrastructure.

---

# 4. USER ROLES AND RESPONSIBILITIES

TrustShare supports four participant types with different access requirements.

| Role | Responsibilities |
|---|---|
| **Individual User** | Creates an account, manages personal files, uploads documents, retrieves files and shares files with permitted users. |
| **Organization User** | Works within an organization workspace, manages organization-related files and collaborates with authorized members. |
| **External User** | Receives access to files shared with them and views or downloads content according to assigned permissions. |
| **Administrator** | Oversees platform activity, reviews audit records and security alerts, monitors storage analytics and handles platform-level administration. |

Access is controlled through authentication and permission checks. Users can access only the files and functions permitted by their role.

---

# 5. MAJOR APPLICATION FEATURES

## 5.1 Authentication and Access Control

- User registration and login.
- JWT-based authentication.
- Password hashing using Argon2.
- Protected application routes.
- Role and permission checks.

## 5.2 File Management

- File upload and retrieval.
- File listing and dashboard.
- File organization and management.
- Search and file-access workflows.
- Shared-file visibility.

## 5.3 File Encryption and Security

- Server-side AES-256-GCM encryption.
- Random 256-bit encryption key for each file.
- Master-key protection for file-encryption keys.
- Encrypted object storage.
- Authorized file retrieval and backend decryption.

## 5.4 Secure File Sharing

- Controlled file-sharing workflow.
- Permission-based file access.
- Sharing with authorized users.
- Temporary sharing links and expiry controls.

## 5.5 Activity Monitoring

- Registration, login and file-upload activity tracking.
- Activity history with timestamps.
- Audit records containing user, action and event details.
- Failed-login event recording.

## 5.6 Notifications and Analytics

- File-upload notifications.
- Notification messages and timestamps.
- Storage usage dashboard.
- File count and file-type statistics.
- Upload, download and active-share metrics.
- Activity reports with CSV export.

## 5.7 Security Alerts

- Monitoring of repeated failed login attempts.
- Detection of suspicious login activity.
- High-severity security alert generation.
- Security-event visibility for administrative review.

---

# 6. PROJECT MILESTONES

The development of TrustShare was organized into four milestones.

## MILESTONE 1 – PROJECT INITIALIZATION, DESIGN AND CORE SETUP

**Objective:** Establish the foundation of TrustShare through requirements definition, architecture planning, interface design and core application setup.

### Task 1 – Project Objectives and Secure Collaboration Workflows

- Defined the purpose and objectives of TrustShare.
- Identified secure file-sharing requirements.
- Planned authentication and authorization workflows.
- Defined file-upload, file-access and sharing processes.
- Identified the need for activity monitoring and secure storage.

### Task 2 – System Architecture and Database Design

- Designed the initial application architecture.
- Separated frontend, backend, database and storage responsibilities.
- Planned database entities for users, roles, files, permissions and shared links.
- Identified security requirements for authentication, encryption and access control.

### Task 3 – UI Wireframes and Workflow Design

Prepared seven low-fidelity wireframes:

1. Login / Sign-in
2. Dashboard
3. My Files
4. File Upload
5. Secure File Sharing
6. Shared with Me
7. Activity History

The planned user journey was:

`Sign In → Dashboard → My Files → Upload → Share → Activity History`

### Task 4 – Frontend Setup

- Organized the React and Vite frontend structure.
- Prepared the initial application pages and components.
- Planned navigation and user interactions.
- Established the frontend foundation for API integration.

### Task 5 – Backend Setup

- Prepared the Python FastAPI backend.
- Organized API routes and backend application structure.
- Configured frontend-backend communication.
- Prepared request handling and validation workflows.

### Task 6 – Database Setup

- Planned the database structure for application users and file metadata.
- Defined relationships between users, roles, files and permissions.
- Prepared the initial database integration approach.

### Task 7 – Authentication and Role-Based Access

- Defined user registration and login workflows.
- Implemented authentication and JWT-based access.
- Prepared role-based authorization.
- Restricted access to protected application functions.

### Task 8 – File Upload and Dashboard

- Established the initial file-upload workflow.
- Included file validation and metadata handling.
- Developed the file-management dashboard.
- Organized file listing and file-access actions.

### Milestone 1 Outcome

Milestone 1 established the project foundation through requirements, architecture, UI wireframes, frontend and backend setup, authentication and initial file-management workflows.

---

## MILESTONE 2 – ENCRYPTION AND SECURE FILE SHARING

**Objective:** Protect uploaded documents using server-side encryption, secure encryption-key management and permission-based file sharing.

### Task 1 – AES-256-GCM File Encryption

- Implemented server-side file encryption using AES-256-GCM.
- Generated a random 256-bit encryption key for each file.
- Encrypted file contents before storage.
- Used authenticated encryption to provide confidentiality and integrity protection.

### Task 2 – Encryption-Key Management

- Generated separate encryption keys for individual files.
- Protected file-encryption keys using a server-side master key.
- Kept encryption keys separate from the user interface.
- Established a protected key-management workflow.

### Task 3 – Encrypted File Storage

- Stored encrypted file content instead of ordinary readable files.
- Integrated the encrypted file-storage workflow.
- Maintained the relationship between file metadata and protected file content.

### Task 4 – File Retrieval and Decryption

The retrieval workflow includes:

1. User requests a file.
2. Backend verifies the user's identity and access permission.
3. Encrypted file is retrieved from storage.
4. Protected file key is recovered.
5. Backend decrypts the file.
6. Original file is returned to the authorized user.

### Task 5 – Permission-Based File Sharing

- Established controlled file-sharing workflows.
- Applied ownership and sharing permission checks.
- Supported sharing with authorized recipients.
- Restricted unauthorized file access.

### Task 6 – Temporary Sharing Links

- Included temporary sharing-link functionality in the sharing workflow.
- Defined expiry-based access restrictions.
- Allowed access to be controlled according to sharing permissions.

### Milestone 2 Outcome

Milestone 2 added the file-protection layer to TrustShare through AES-256-GCM encryption, protected key management, encrypted storage, authorized retrieval and controlled sharing.

---

## MILESTONE 3 – MONITORING, NOTIFICATIONS AND ANALYTICS

**Objective:** Improve application visibility, accountability and security monitoring through activity tracking, audit records, notifications, analytics and suspicious-login detection.

### Task 1 – Activity Monitoring

- Recorded important user activities.
- Tracked registration, login and file-upload events.
- Displayed activity details and timestamps.
- Provided an Activity History interface.

### Task 2 – Audit Logging

- Maintained records of important application events.
- Recorded user information, action, details and event time.
- Included failed-login activity.
- Provided an audit report for reviewing application activity.

### Task 3 – Notifications

- Implemented application notifications for relevant events.
- Generated notifications for file-upload activities.
- Displayed notification messages and timestamps.
- Included notification status management.

### Task 4 – Activity and Security Reports

- Organized application activity into report format.
- Displayed login, failed-login and upload records.
- Supported CSV report export.
- Provided a structured view of recorded application events.

### Task 5 – Storage Analytics

The analytics dashboard displays:

- Total files.
- Storage used.
- Upload count.
- Download count.
- Active shares.
- File-type breakdown.
- Recent upload and download activity.

**Demonstration example:** The dashboard displayed one PDF file, approximately 1.4 MB of storage usage and one upload.

### Task 6 – Suspicious Login Activity Detection

- Monitored repeated failed login attempts.
- Implemented rule-based suspicious-login detection.
- Generated security alerts for repeated authentication failures.
- Displayed alert severity for administrative review.

**Demonstrated scenario:** Five incorrect password attempts within 15 minutes generated a HIGH-severity security alert.

### Milestone 3 Outcome

Milestone 3 introduced activity history, audit logging, notifications, CSV reporting, storage analytics and suspicious-login alerts, improving the application's monitoring and accountability capabilities.

---

## MILESTONE 4 – TESTING, DATABASE MIGRATION AND DEPLOYMENT

**Objective:** Validate the application, migrate existing data and encrypted files to cloud infrastructure and deploy the frontend and backend.

### Task 1 – Local Application Validation

- Validated the application using Docker.
- Built and started frontend and backend services.
- Checked application connectivity.
- Verified core application workflows.

### Task 2 – Database Migration

- Migrated application data from SQLite to Supabase PostgreSQL.
- Transferred existing database records.
- Compared source and destination table counts.

**Migration results:**
- 11 database tables migrated.
- 129 database records migrated.
- All 11 source and destination table counts matched.

### Task 3 – Cloud Object Storage Integration

- Integrated Supabase S3-compatible object storage.
- Configured a private storage bucket.
- Transferred six encrypted files.
- Verified file integrity using SHA-256 hash checks.
- Retrieved an encrypted file and successfully decrypted it.

### Task 4 – Backend Deployment

- Deployed the FastAPI backend using Render.
- Configured backend environment variables.
- Verified backend startup.
- Verified API availability through Swagger documentation.

### Task 5 – Frontend Deployment

- Deployed the React and Vite frontend using Vercel.
- Configured the deployed backend API URL.
- Added frontend routing configuration for application routes.
- Updated CORS settings to allow communication between the deployed frontend and backend.

### Task 6 – Integration and Final Validation

- Verified frontend-backend connectivity.
- Tested login on the deployed application.
- Checked dashboard loading and existing file visibility.
- Verified file retrieval and storage integration.
- Resolved deployment configuration issues.

### Testing Results

A total of **23 test cases were executed, with all 23 passing** in the documented test set.

| Testing Category | Test Cases | Result |
|---|---:|---|
| Build and Startup | 4 | PASS |
| Database Migration | 4 | PASS |
| Encrypted Storage | 3 | PASS |
| Authentication and File Access | 4 | PASS |
| Backend Deployment | 3 | PASS |
| Frontend and Integration | 5 | PASS |
| **Total** | **23** | **23 PASS** |

### Key Verification Results

- Docker images and application services started successfully.
- Database migration was verified across 11 tables and 129 records.
- Encrypted file storage and integrity checks succeeded.
- File retrieval and decryption were verified.
- Authentication and dashboard functionality were checked.
- Backend deployment and API documentation were verified.
- Frontend deployment, routing, CORS and deployed login were checked.

### Milestone 4 Outcome

Milestone 4 completed the cloud deployment and documented the core application, database migration, encrypted-storage and integration verification.

---

# 7. SYSTEM ARCHITECTURE

TrustShare follows a layered architecture consisting of the frontend, backend, database and object storage.

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React.js and Vite | User interface and application workflows |
| Backend | Python and FastAPI | APIs, authentication, authorization and file processing |
| Database | Supabase PostgreSQL | Structured application records |
| Object Storage | Supabase S3-compatible Storage | Private storage of encrypted files |
| Authentication | JWT | Authenticated application access |
| Password Security | Argon2 | Password hashing |
| Encryption | AES-256-GCM | File confidentiality and integrity |
| Containerization | Docker and Docker Compose | Local application environment |

## File Processing Workflow

1. User signs in.
2. User selects a file for upload.
3. Backend validates the request and permissions.
4. A per-file encryption key is generated.
5. Backend encrypts the file using AES-256-GCM.
6. Encrypted content is stored in private object storage.
7. File metadata is maintained in the database.
8. During retrieval, the backend checks authorization, retrieves the encrypted object and decrypts it for the authorized user.

---

# 8. TECHNOLOGY STACK

| Category | Technologies |
|---|---|
| Frontend | React.js, Vite, JavaScript, CSS3 |
| Backend | Python, FastAPI, SQLAlchemy, Uvicorn |
| Database | Supabase PostgreSQL, SQLite |
| Authentication | JWT |
| Password Security | Argon2 |
| File Encryption | AES-256-GCM |
| Object Storage | Supabase S3-compatible Storage |
| Containerization | Docker, Docker Compose |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |
| Version Control | Git and GitHub |

---

# 9. FINAL PROJECT RESULTS

TrustShare progressed from initial project design to a functional, cloud-deployed secure file-sharing application.

The major outcomes include:

1. **Functional Application:** Authentication, file management, sharing workflows and dashboards.
2. **Data Protection:** AES-256-GCM encryption and protected encryption-key management.
3. **Role-Based Access:** Separate access requirements for individual users, organization users, external users and administrators.
4. **Operational Visibility:** Activity history, audit records, notifications, analytics and suspicious-login alerts.
5. **Cloud Deployment:** Frontend, backend, database and encrypted object storage integrated into the deployed setup.
6. **Successful Verification:** 23 executed test cases passed, along with database migration, encrypted-storage and deployment checks.

---

# 10. FUTURE ENHANCEMENTS

- Multi-factor authentication enhancements.
- Formal encryption-key rotation and recovery procedures.
- Independent penetration testing and security assessment.
- Advanced organization and team-management capabilities.
- File versioning and retention policies.
- Expanded performance and scalability testing.
- Automated monitoring and alert delivery.
- Backup and disaster-recovery improvements.

---

# 11. CONCLUSION

TrustShare demonstrates how secure authentication, encrypted file storage, controlled file sharing, activity monitoring and cloud deployment can be integrated into one web-based platform.

Across four milestones, the project progressed from planning and application setup to encryption, monitoring, testing, database migration and deployment.

The final outcome is a demonstrable secure file-sharing and digital collaboration platform with documented implementation and verification results.

---

**Project:** TrustShare – Secure File-Sharing & Digital Collaboration Platform  
**Repository:** TrustShare-Secure-File-Sharing-System  
**Development Branch:** Sabeena-Kachary
