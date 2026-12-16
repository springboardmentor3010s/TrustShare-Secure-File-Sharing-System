# TrustShare - Database Design and User Workflows

## 1. Objective

Design a secure and organized data storage system for
user authentication, file management, encryption,
secure sharing, monitoring and notifications.

## 2. Database Architecture

### PostgreSQL
Stores structured and persistent application data,
including users, folders, file metadata, file versions,
protected encryption keys, sharing links, permissions
and notifications.

### MongoDB
Stores activity logs, audit logs, login history,
download history and security events.

### Redis
Supports session management, caching, rate limiting
and temporary verification data.

### File Storage
Stores encrypted file contents separately from
application metadata.

## 3. PostgreSQL Schema

### 3.1 Users

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| full_name | VARCHAR | User's full name |
| email | VARCHAR | Unique email address |
| password_hash | VARCHAR | Hashed password, nullable for OAuth-only accounts |
| role | VARCHAR | User or admin |
| is_active | BOOLEAN | Account status |
| is_verified | BOOLEAN | Email verification status |
| mfa_enabled | BOOLEAN | MFA status |
| mfa_secret_encrypted | TEXT | Protected MFA secret |
| oauth_provider | VARCHAR | External authentication provider |
| oauth_subject | VARCHAR | External account identifier |
| created_at | TIMESTAMP | Registration time |
| updated_at | TIMESTAMP | Last modification |

### 3.2 Folders

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| owner_id | UUID | Foreign key to users |
| parent_id | UUID | Optional parent folder |
| name | VARCHAR | Folder name |
| created_at | TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | Last modification |

### 3.3 Files

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| owner_id | UUID | Foreign key to users |
| folder_id | UUID | Optional foreign key to folders |
| original_name | VARCHAR | Original filename |
| category | VARCHAR | File category |
| mime_type | VARCHAR | File content type |
| size_bytes | BIGINT | Current file size |
| created_at | TIMESTAMP | Upload time |
| updated_at | TIMESTAMP | Last modification |
| is_deleted | BOOLEAN | Soft deletion status |

### 3.4 File Versions

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| file_id | UUID | Foreign key to files |
| version_number | INTEGER | File version number |
| storage_key | VARCHAR | Encrypted file location |
| size_bytes | BIGINT | Version size |
| checksum | VARCHAR | File integrity checksum |
| uploaded_by | UUID | Foreign key to users |
| created_at | TIMESTAMP | Version creation time |

### 3.5 Encryption Keys

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| version_id | UUID | Unique foreign key to file versions |
| encrypted_key | TEXT | Protected AES encryption key |
| nonce | VARCHAR | Encryption nonce |
| algorithm | VARCHAR | Encryption algorithm |
| key_version | INTEGER | Master key version |
| created_at | TIMESTAMP | Key creation time |
| rotated_at | TIMESTAMP | Last key rotation |

Raw encryption keys must never be stored unprotected.

### 3.6 Share Links

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| file_id | UUID | Foreign key to files |
| created_by | UUID | Foreign key to users |
| token_hash | VARCHAR | Hashed unique sharing token |
| access_level | VARCHAR | Allowed access level |
| allow_download | BOOLEAN | Download permission |
| expires_at | TIMESTAMP | Link expiration |
| is_active | BOOLEAN | Link status |
| max_downloads | INTEGER | Optional download limit |
| download_count | INTEGER | Recorded downloads |
| created_at | TIMESTAMP | Creation time |

### 3.7 File Permissions

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| file_id | UUID | Foreign key to files |
| user_id | UUID | Foreign key to users |
| granted_by | UUID | User granting access |
| access_level | VARCHAR | Granted access level |
| allow_download | BOOLEAN | Download permission |
| expires_at | TIMESTAMP | Optional expiration |
| created_at | TIMESTAMP | Creation time |

### 3.8 Notifications

| Field | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| user_id | UUID | Foreign key to users |
| type | VARCHAR | Notification category |
| title | VARCHAR | Notification title |
| message | TEXT | Notification content |
| is_read | BOOLEAN | Read status |
| created_at | TIMESTAMP | Creation time |

## 4. Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ FOLDERS : owns
    USERS ||--o{ FILES : owns
    FOLDERS o|--o{ FOLDERS : contains
    FOLDERS o|--o{ FILES : contains
    FILES ||--o{ FILE_VERSIONS : has
    USERS ||--o{ FILE_VERSIONS : uploads
    FILE_VERSIONS ||--o| ENCRYPTION_KEYS : protected_by
    FILES ||--o{ SHARE_LINKS : shared_through
    USERS ||--o{ SHARE_LINKS : creates
    FILES ||--o{ FILE_PERMISSIONS : has
    USERS ||--o{ FILE_PERMISSIONS : receives
    USERS ||--o{ FILE_PERMISSIONS : grants
    USERS ||--o{ NOTIFICATIONS : receives
```

## 5. MongoDB Collections

### Activity Logs
- user_id
- file_id
- action
- status
- ip_address
- user_agent
- timestamp
- details

### Security Events
- user_id
- event_type
- severity
- ip_address
- description
- timestamp

### Login History
- user_id
- login_status
- ip_address
- user_agent
- timestamp

Sensitive credentials, raw sharing tokens and encryption
keys must not appear in activity logs.

## 6. Redis Usage

- Session and refresh token management
- Revoked token tracking
- Temporary password recovery tokens
- Temporary email verification tokens
- Rate limiting
- Failed login attempt tracking
- Dashboard caching

Temporary data will use appropriate expiration times.

## 7. User Workflows

### Registration and Login

```mermaid
flowchart TD
    A[Enter credentials] --> B[Validate credentials]
    B --> C{Valid credentials?}
    C -->|No| D[Reject and log attempt]
    C -->|Yes| E{MFA enabled?}
    E -->|Yes| F[Verify MFA]
    F --> G{Valid MFA?}
    G -->|No| D
    G -->|Yes| H[Create session]
    E -->|No| H
    H --> I[Open dashboard]
```

### Secure File Upload

```mermaid
flowchart TD
    A[Select file] --> B[Validate file and permissions]
    B --> C[Generate unique encryption key]
    C --> D[Encrypt file using AES-256]
    D --> E[Store encrypted file]
    E --> F[Save metadata and protected key]
    F --> G[Record upload activity]
```

### Secure File Sharing

```mermaid
flowchart TD
    A[Select owned file] --> B[Configure permissions]
    B --> C[Set expiration]
    C --> D[Generate secure token]
    D --> E[Store token hash and settings]
    E --> F[Return secure sharing link]
    F --> G[Record sharing activity]
```

### Secure File Access and Download

```mermaid
flowchart TD
    A[Request file access] --> B[Validate access]
    B --> C{Authorized and unexpired?}
    C -->|No| D[Deny and log access]
    C -->|Yes| E[Retrieve encrypted file]
    E --> F[Decrypt temporarily in memory]
    F --> G[Deliver permitted file content]
    G --> H[Record access activity]
```

## 8. Security and Integrity Rules

- Passwords must be securely hashed.
- Email addresses must be unique.
- File ownership must be verified by the backend.
- Sharing tokens must be securely generated and hashed.
- Expired or revoked links must deny access.
- Encryption keys must be protected.
- Every uploaded file version must use a unique key.
- Only authorized users may access file contents.
- Security events must be recorded.
- Administrators must not automatically gain access
  to private file contents.
- Database relationships must enforce referential integrity.

## 9. Implementation Plan

Milestone 1:
- Users, folders, files and file versions
- Authentication and role-based access
- Initial database configuration

Milestone 2:
- Encryption keys
- Secure storage
- Sharing links and file permissions

Milestone 3:
- Activity logs and security events
- Notifications
- Analytics and monitoring

## 10. Design Status

This document represents the proposed database design.
The schema will be refined during implementation and
managed using SQLAlchemy and Alembic migrations.
