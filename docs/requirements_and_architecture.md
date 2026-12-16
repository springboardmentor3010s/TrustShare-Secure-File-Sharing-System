# TrustShare - Secure File-Sharing System

## 1. Project Objective

Develop a secure file-sharing platform that allows users
to upload, store, manage and share files using server-side
AES-256 encryption and controlled access permissions.

## 2. Functional Requirements

### FR-01: User Authentication
- User registration and login
- Multi-factor authentication
- Password recovery
- Session management
- JWT authentication
- OAuth2 integration
- Role-based access control

### FR-02: File Management
- Secure file upload
- File categorization
- Folder management
- File search and filtering
- File version management
- File metadata management

### FR-03: Secure Sharing
- Secure sharing links
- Permission management
- Temporary access expiration
- Access-level configuration
- Download restrictions
- Share activity monitoring

### FR-04: Encryption and Security
- Server-side AES-256 encryption
- Unique encryption key per uploaded file
- Secure key management and rotation
- Secure file decryption
- HTTPS/TLS communication
- Secure token generation

### FR-05: Access Monitoring
- Download tracking
- File access history
- Login activity monitoring
- Audit logging
- Security event monitoring
- Suspicious activity detection

### FR-06: Notifications
- File-sharing notifications
- Access alerts
- Security warnings
- Email notifications
- Download notifications
- Expiration reminders

### FR-07: Analytics Dashboard
- Storage usage statistics
- File upload and download reports
- Sharing activity reports
- Login monitoring
- Unauthorized access monitoring
- Security event reports
- Audit monitoring
- Admin user activity monitoring
- System monitoring

## 3. Non-Functional Requirements

- Security and privacy
- Performance and efficiency
- Reliability
- Scalability
- Maintainability
- Responsive and user-friendly interface
- Light and dark theme support

## 4. Technology Stack

| Component | Technology |
|---|---|
| Frontend | Next.js, React.js, Tailwind CSS |
| API Communication | Axios |
| Backend | Python, FastAPI, Uvicorn |
| Relational Database | PostgreSQL |
| Audit Log Database | MongoDB |
| Cache and Sessions | Redis |
| ORM | SQLAlchemy |
| Validation | Pydantic |
| Database Migrations | Alembic |
| Encryption | Cryptography, AES-256 |
| Authentication | JWT, OAuth2, bcrypt |
| Cloud Storage | AWS S3 or Azure Blob Storage |
| Containerization | Docker, Docker Compose |
| Version Control | Git and GitHub |
| API Testing | Postman |
| Development Environment | VS Code |

## 5. System Architecture

The initial application will follow a modular monolithic
architecture with separate frontend, backend, database
and storage layers.

```mermaid
flowchart TD
    A[Users and Administrators] --> B[Next.js Frontend]
    B <-->|REST API| C[FastAPI Backend]

    C --> D[Authentication and RBAC]
    C --> E[File Management]
    C --> F[Encryption and Secure Sharing]
    C --> G[Monitoring and Notifications]
    C --> H[Analytics and Admin]

    D --> I[(PostgreSQL)]
    E --> I
    F --> I
    F --> J[Encrypted File Storage]
    G --> K[(MongoDB)]
    H --> I
    H --> K
    C --> L[(Redis)]
    D --> M[OAuth2 Provider]
    G --> N[Email Service]
```

## 6. User Roles

### User
- Manage personal files and folders
- Upload and download authorized files
- Create and manage sharing links
- Configure sharing permissions
- View personal activity and analytics
- Receive notifications

### Administrator
- Monitor user activity
- Monitor storage utilization
- Review security events and audit logs
- View system analytics

## 7. Development Approach

The application will initially run on localhost.

Development will take place exclusively on the
Bittu-Kumar Git branch.

Cloud storage integration, production HTTPS/TLS and
deployment remain required project deliverables.

Docker installation is deferred until needed.

The advanced infrastructure components shown in the
reference architecture require scope confirmation before
their implementation is finalized.

## 8. Project Milestones

- Milestone 1: Project Initialization, Design Process
  and Core Setup
- Milestone 2: Encryption and Secure Sharing
- Milestone 3: Monitoring, Notifications and Analytics
- Milestone 4: Testing, Deployment and Documentation

## 9. Reference

TrustShare - Secure File-Sharing System,
provided project requirements PDF.
