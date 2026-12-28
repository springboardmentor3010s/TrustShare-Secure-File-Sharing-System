# TrustShare – Secure File-Sharing & Digital Collaboration Platform

## 1. Project Overview

TrustShare is a secure web-based file-sharing and digital collaboration platform designed to protect sensitive documents through authentication, role-based access control, server-side file encryption and activity monitoring.

The platform provides a centralized workspace where individuals and organizations can manage files, share documents with authorized users and monitor important activities. It combines secure file storage, controlled access, encryption and cloud deployment in one application.

## 2. Project Objectives

- Provide secure user authentication and authorization.
- Support individual and organization-based file management.
- Enable controlled file sharing with external users.
- Protect uploaded files using AES-256-GCM encryption.
- Maintain secure encryption-key management.
- Record user activities and security-related events.
- Generate notifications, audit reports and security alerts.
- Monitor file usage and storage analytics.
- Deploy the application using cloud infrastructure.

## 3. User Roles and Responsibilities

TrustShare supports four participant types with different access requirements.

| Role | Responsibilities and Features |
|---|---|
| **Individual User** | Creates and manages a personal account, uploads files, organizes documents, retrieves personal files and shares files with permitted users. |
| **Organization User** | Works within an organization workspace, accesses organization-related files, collaborates with authorized members and shares documents according to assigned permissions. |
| **External User** | Receives access to files shared by an individual or organization and views or downloads permitted content according to the assigned access permissions. |
| **Administrator** | Oversees platform activity, reviews audit records and security alerts, monitors storage analytics and manages platform-level administration. |

Access is controlled through authentication and permission checks. Users can access only the files and functions permitted by the applicable access rules.

## 4. Major Application Features

### Authentication and Access Control
- User registration and login.
- JWT-based authentication.
- Password hashing using Argon2.
- Protected application routes.
- Role and permission checks.

### File Management
- File upload and retrieval.
- File listing and dashboard.
- File organization and management.
- Search and file-access workflows.
- Shared file visibility.

### File Encryption and Security
- Server-side AES-256-GCM encryption.
- Random 256-bit encryption key for each file.
- Master-key protection for file-encryption keys.
- Encrypted object storage.
- Authorized file retrieval and backend decryption.

### Secure File Sharing
- Controlled file-sharing workflow.
- Permission-based file access.
- Sharing with authorized users.
- Temporary access links and expiry controls as part of the sharing workflow.

### Activity Monitoring
- Registration, login and file-upload activity tracking.
- Activity history with timestamps.
- Audit records containing user, action and event details.
- Failed-login event recording.

### Notifications and Analytics
- File-upload notifications.
- Notification messages and timestamps.
- Storage usage dashboard.
- File count and file-type statistics.
- Upload, download and active-share metrics.
- Activity reports with CSV export.

### Security Alerts
- Monitoring of repeated failed login attempts.
- Detection of suspicious login activity.
- High-severity security alert generation.
- Security-event visibility for administrative review.

## 5. Project Milestones

The development of TrustShare was completed across four milestones.

### Milestone 1 – Project Initialization, Design and Core Setup

**Focus:** Establishing the foundation of the application.

Work covered:
- Defined project objectives and secure collaboration workflows.
- Designed the initial system architecture.
- Prepared the database schema.
- Created seven low-fidelity UI wireframes.
- Organized the React and Vite frontend.
- Set up the Python FastAPI backend.
- Established frontend and backend communication.
- Planned authentication and role-based access.
- Developed the initial file-upload workflow and file-management dashboard.

[View Milestone 1 Documentation](MILESTONE-1.md)

### Milestone 2 – Encryption and Secure File Sharing

**Focus:** Protecting files and controlling access.

Work covered:
- Server-side AES-256-GCM encryption.
- Random 256-bit per-file encryption keys.
- Master-key protection for file-encryption keys.
- Encrypted file storage.
- Authorized file retrieval and decryption.
- Permission-based file-sharing workflows.
- Temporary sharing links and access restrictions.

The backend performs encryption before storing file content and decrypts files only during authorized retrieval.

[View Milestone 2 Documentation](MILESTONE-2.md)

### Milestone 3 – Monitoring, Notifications and Analytics

**Focus:** Improving visibility, accountability and security monitoring.

Six features were demonstrated:

1. **Activity Monitoring:** Records registration, login and file-upload activities with details and timestamps.
2. **Audit Logging:** Maintains user activity records, including failed-login events.
3. **Notifications:** Generates notifications for important application events such as file uploads.
4. **Activity and Security Reports:** Displays user actions and timestamps and supports CSV report export.
5. **Storage Analytics:** Displays total files, storage used, uploads, downloads, active shares, file types and recent activity.
6. **Suspicious Activity Detection:** Generates a HIGH-severity alert after five failed login attempts within 15 minutes.

[View Milestone 3 Documentation](MILESTONE-3.md)

### Milestone 4 – Testing, Database Migration and Deployment

**Focus:** Validating the application and deploying it to cloud infrastructure.

Work covered:
- Docker-based application build and startup validation.
- Migration from SQLite to Supabase PostgreSQL.
- Migration of existing application records.
- Integration with Supabase S3-compatible object storage.
- Upload and verification of encrypted file objects.
- Backend deployment using Render.
- Frontend deployment using Vercel.
- Frontend and backend integration.
- CORS configuration and frontend route handling.
- Authentication, file retrieval and deployment verification.

**Migration and verification results:**
- 11 database tables migrated.
- 129 database records migrated.
- All 11 source and destination table counts matched.
- 6 encrypted files transferred and verified.
- SHA-256 integrity checks matched.
- Successful retrieval and decryption of a stored file were verified.

[View Milestone 4 Documentation](MILESTONE-4.md)

## 6. System Architecture

TrustShare follows a layered architecture that separates the frontend, backend, database and object storage.

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React.js and Vite | User interface and application workflows |
| Backend | Python and FastAPI | APIs, authentication, authorization and file processing |
| Database | Supabase PostgreSQL | Structured application records |
| Object Storage | Supabase S3-compatible Storage | Private storage of encrypted file objects |
| Authentication | JWT | Authenticated application access |
| Encryption | AES-256-GCM | File confidentiality and integrity |
| Containerization | Docker and Docker Compose | Local application environment |

### File Processing Workflow

1. User signs in through the application.
2. User selects a file for upload.
3. Backend validates the request and permissions.
4. A per-file encryption key is generated.
5. The backend encrypts the file using AES-256-GCM.
6. Encrypted content is stored in the private object-storage bucket.
7. File metadata is maintained in the database.
8. During retrieval, the backend checks authorization, retrieves the encrypted object and decrypts it for the authorized user.

## 7. Technology Stack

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
| Version Control | Git, GitHub |

## 8. Live Deployment

The application is deployed using separate frontend and backend services.

- **Live Frontend:** https://trust-share-puce.vercel.app
- **Backend API:** https://trustshare-backend-crpi.onrender.com
- **API Documentation:** https://trustshare-backend-crpi.onrender.com/docs

**Deployment architecture:**
- Frontend hosted on Vercel.
- FastAPI backend hosted on Render.
- PostgreSQL database hosted on Supabase.
- Encrypted file objects stored in a private Supabase S3-compatible bucket.

The Render free-tier backend may take some time to wake up after a period of inactivity.

## 9. Testing and Validation Results

A total of **23 test cases were executed, with 23 PASS results and 0 recorded failures** in the documented test set.

| Testing Area | Test Cases | Result |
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
- Encrypted storage and file integrity were verified.
- A retrieved encrypted file was successfully decrypted.
- Login, dashboard loading, file listing and retrieval were checked.
- Render backend deployment and API documentation were verified.
- Vercel frontend deployment, application routing, CORS and deployed login were verified.

## 10. Project Results and Outcome

TrustShare progressed from initial project design to a working, cloud-deployed secure file-sharing application.

The major outcomes include:

1. **Functional Application:** Authentication, file management, sharing workflows and dashboards.
2. **Data Protection:** AES-256-GCM encryption and protected encryption-key management.
3. **Role-Based Access:** Separate access requirements for individual users, organization users, external users and administrators.
4. **Operational Visibility:** Activity history, audit records, notifications, analytics and suspicious-login alerts.
5. **Cloud Deployment:** Frontend, backend, database and encrypted object storage integrated into the deployed setup.
6. **Successful Verification:** Core application, database migration, encrypted storage and deployment checks completed successfully.

## 11. Repository Structure

The repository contains the application source code, frontend, backend and milestone documentation.

```text
TrustShare-Secure-File-Sharing-System/
│
├── frontend/
│   └── React + Vite application
│
├── backend/
│   └── FastAPI application
│
├── MILESTONE-1.md
├── MILESTONE-2.md
├── MILESTONE-3.md
├── MILESTONE-4.md
├── README.md
└── LICENSE
```

## 12. Conclusion

TrustShare demonstrates how secure authentication, encrypted file storage, controlled file sharing, activity monitoring and cloud deployment can be integrated into one web-based platform.

The four milestones covered the complete development journey, from planning and application setup to encryption, monitoring, testing, database migration and deployment.

The final outcome is a demonstrable secure file-sharing and digital collaboration platform with documented implementation and verification results.
