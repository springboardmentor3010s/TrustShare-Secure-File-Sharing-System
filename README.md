# TrustShare – Secure File-Sharing & Digital Collaboration Platform

A secure file-sharing and digital collaboration platform built with React, FastAPI and cloud-based storage. TrustShare provides authenticated access, encrypted file storage, role-based permissions, controlled sharing and activity monitoring.

## Live Deployment

| Component | Link |
|---|---|
| **Live Application** | https://trust-share-puce.vercel.app |
| **Backend API** | https://trustshare-backend-crpi.onrender.com |
| **API Documentation (Swagger)** | https://trustshare-backend-crpi.onrender.com/docs |

---

## Project Overview

TrustShare is designed to make digital file sharing more secure through authentication, encryption and controlled access.

The platform allows users to upload, store, retrieve and share files while maintaining visibility into important activities and security events.

The project was developed across four milestones, covering application development, encryption, monitoring, testing and deployment.

## User Roles

TrustShare supports four participant roles:

### 1. Individual User
- Create and manage a personal account.
- Upload, organize and retrieve personal files.
- Share files where permitted.
- View shared files, activity and notifications.

### 2. Organization User
- Work within an organization workspace.
- Access organization-related files.
- Collaborate with authorized members.
- Share and retrieve files according to assigned permissions.

### 3. External User
- Receive access to files shared by an individual or organization.
- Open or download permitted content.
- Access files according to the assigned sharing permissions.

### 4. Administrator
- Oversee users, roles and platform activity.
- Review audit records and security alerts.
- Monitor storage and usage analytics.
- Manage platform-level activities.

## Key Features

- Secure user authentication using JWT.
- Role-based access control (RBAC).
- Password hashing using Argon2.
- AES-256-GCM file encryption.
- Protected encryption key management.
- Secure file upload and retrieval.
- Controlled file-sharing workflows.
- Activity history and audit logging.
- Notifications and security alerts.
- Storage usage and analytics dashboard.
- Suspicious login detection.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React.js, Vite |
| Backend | Python, FastAPI |
| Database | Supabase PostgreSQL |
| Object Storage | Supabase S3-compatible private bucket |
| Authentication | JWT |
| Password Hashing | Argon2 |
| File Encryption | AES-256-GCM |
| Containerization | Docker, Docker Compose |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |
| Version Control | Git, GitHub |

## System Architecture

The application follows a layered architecture:

1. **Frontend:** React and Vite provide the user interface and dashboards.
2. **Backend:** FastAPI handles authentication, business logic, API requests and file processing.
3. **Database:** Supabase PostgreSQL stores structured application information and file metadata.
4. **Object Storage:** Supabase private S3-compatible storage holds encrypted file objects.
5. **Security:** JWT authentication, role checks, Argon2 password hashing and AES-256-GCM encryption protect application workflows.

## Project Milestones

### Milestone 1 – Foundation and Core Setup
- Project initialization and architecture planning.
- Frontend and backend development.
- Database schema preparation.
- Authentication and core file-management workflows.
- Frontend and backend integration.

### Milestone 2 – Encryption and Secure File Sharing
- AES-256-GCM file encryption.
- Secure encryption key handling.
- Encrypted file storage and retrieval.
- Controlled file-sharing workflows.
- Access permission validation.

### Milestone 3 – Monitoring, Notifications and Analytics
- Activity monitoring and audit logging.
- Notification functionality.
- Storage and usage analytics dashboard.
- Rule-based suspicious login detection.
- Security alerts for repeated failed login attempts.

### Milestone 4 – Testing, Migration and Deployment
- Docker-based local validation.
- SQLite to Supabase PostgreSQL migration.
- Encrypted object storage migration.
- Cloud deployment of frontend and backend.
- Integration and deployment testing.

## Security Implementation

TrustShare incorporates multiple security mechanisms:

- **JWT Authentication:** Supports authenticated API access.
- **Role-Based Access Control:** Restricts functionality according to assigned permissions.
- **Argon2:** Protects stored passwords through secure hashing.
- **AES-256-GCM:** Provides authenticated encryption for file contents.
- **Protected Key Management:** Uses protected per-file encryption keys.
- **Audit Logging:** Records important platform activities.
- **Suspicious Login Detection:** Identifies repeated failed authentication attempts.

## Database and Storage Migration

During Milestone 4, application data and encrypted files were migrated to cloud services.

| Verification | Result |
|---|---:|
| Database tables migrated | 11 |
| Records migrated | 129 |
| Encrypted files transferred | 6 |
| Database table counts | Matched |
| File integrity | SHA-256 verified |
| File retrieval and decryption | Successful |

## Testing and Validation

The recorded final testing set included 23 test cases.

| Testing Area | Test Cases |
|---|---:|
| Build and Startup | 4 |
| Database Migration | 4 |
| Encrypted Storage | 3 |
| Authentication and Files | 4 |
| Backend Deployment | 3 |
| Frontend and Integration | 5 |
| **Total** | **23** |

**Result: 23/23 tests passed, with zero failures recorded in the executed test set.**

## Running the Project Locally

### Prerequisites
- Python 3.11+
- Node.js and npm
- Git
- Docker Desktop (for Docker-based setup)

### 1. Clone the Repository

```bash
git clone https://github.com/springboardmentor3010s/TrustShare-Secure-File-Sharing-System.git
cd TrustShare-Secure-File-Sharing-System
```

### 2. Configure Environment Variables

Refer to `.env.docker.example` for the sample configuration.

Create the required environment file and replace all placeholder values with your own local configuration.

**Never commit real credentials, passwords, API keys or encryption secrets.**

### 3. Start Using Docker Compose

```bash
docker compose up --build
```

### 4. Access the Application

Open the local application at:

```text
http://localhost:8080
```

For backend API documentation, use:

```text
http://localhost:8000/docs
```

Refer to the project setup scripts and configuration files for the applicable local development settings.

## Future Enhancements

- Multi-factor authentication.
- Additional security monitoring and alert automation.
- Expanded administrative reporting.
- Improved file versioning and retention.
- Extended automated security and integration testing.
- Formal encryption key-rotation workflows.

## Project Outcome

TrustShare brings together secure authentication, encrypted file storage, controlled sharing, monitoring and cloud deployment in a single platform.

The project demonstrates the integration of full-stack application development and practical information security mechanisms to support secure digital collaboration.

---

**Developed by:** Sabeena Kachary  
**Specialization:** Information Security and Management Services  
**Project:** TrustShare – Secure File-Sharing & Digital Collaboration Platform

**Repository:** https://github.com/springboardmentor3010s/TrustShare-Secure-File-Sharing-System
