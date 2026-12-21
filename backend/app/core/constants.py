from enum import Enum


class RoleName(str, Enum):
    SUPER_ADMIN = "Super Admin"
    ORGANIZATION_ADMIN = "Organization Admin"
    MANAGER = "Manager"
    EMPLOYEE = "Employee"
    GUEST = "Guest"


ROLE_DESCRIPTIONS: dict[RoleName, str] = {
    RoleName.SUPER_ADMIN: "Full platform governance, role configuration, and organization administration.",
    RoleName.ORGANIZATION_ADMIN: "Organization-wide user management, quota oversight, and security policy control.",
    RoleName.MANAGER: "Team workspace leadership, folder governance, and controlled file collaboration.",
    RoleName.EMPLOYEE: "Standard member with encrypted file upload, management, and sharing capabilities.",
    RoleName.GUEST: "External collaborator restricted to explicitly shared resources and temporary links.",
}

ADMIN_ROLES = {RoleName.SUPER_ADMIN.value, RoleName.ORGANIZATION_ADMIN.value}


class PermissionLevel(str, Enum):
    VIEWER = "VIEWER"
    DOWNLOADER = "DOWNLOADER"
    EDITOR = "EDITOR"
    OWNER = "OWNER"


PERMISSION_RANK: dict[PermissionLevel, int] = {
    PermissionLevel.VIEWER: 1,
    PermissionLevel.DOWNLOADER: 2,
    PermissionLevel.EDITOR: 3,
    PermissionLevel.OWNER: 4,
}


class FileStatus(str, Enum):
    UPLOADING = "UPLOADING"
    AVAILABLE = "AVAILABLE"
    DELETED = "DELETED"
    FAILED = "FAILED"


class FileCategory(str, Enum):
    DOCUMENT = "Document"
    SPREADSHEET = "Spreadsheet"
    PRESENTATION = "Presentation"
    IMAGE = "Image"
    ARCHIVE = "Archive"
    CODE = "Code"
    TEXT = "Text"
    OTHER = "Other"


# Encryption protocol constants
ENCRYPTION_ALGORITHM = "AES-256-GCM"
CHUNKED_ENCRYPTION_MAGIC = b"TSAEAD1"
CHUNKED_ENCRYPTION_VERSION = 1
DEFAULT_CHUNK_SIZE_BYTES = 1024 * 1024  # 1 MiB
GCM_NONCE_BYTES = 12
GCM_TAG_BYTES = 16
DEK_BYTES = 32

# Allowed file extensions and MIME mappings
ALLOWED_EXTENSIONS: dict[str, tuple[set[str], FileCategory]] = {
    ".pdf": ({"application/pdf"}, FileCategory.DOCUMENT),
    ".doc": ({"application/msword"}, FileCategory.DOCUMENT),
    ".docx": (
        {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
        FileCategory.DOCUMENT,
    ),
    ".txt": ({"text/plain"}, FileCategory.TEXT),
    ".md": ({"text/markdown", "text/plain"}, FileCategory.TEXT),
    ".csv": ({"text/csv", "application/csv", "text/plain"}, FileCategory.SPREADSHEET),
    ".xls": ({"application/vnd.ms-excel"}, FileCategory.SPREADSHEET),
    ".xlsx": (
        {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        FileCategory.SPREADSHEET,
    ),
    ".ppt": ({"application/vnd.ms-powerpoint"}, FileCategory.PRESENTATION),
    ".pptx": (
        {"application/vnd.openxmlformats-officedocument.presentationml.presentation"},
        FileCategory.PRESENTATION,
    ),
    ".png": ({"image/png"}, FileCategory.IMAGE),
    ".jpg": ({"image/jpeg"}, FileCategory.IMAGE),
    ".jpeg": ({"image/jpeg"}, FileCategory.IMAGE),
    ".webp": ({"image/webp"}, FileCategory.IMAGE),
    ".zip": ({"application/zip", "application/x-zip-compressed"}, FileCategory.ARCHIVE),
    ".json": ({"application/json", "text/plain"}, FileCategory.CODE),
}

# Magic byte prefixes for strict signature validation on key binary formats
MAGIC_SIGNATURES: dict[str, list[bytes]] = {
    ".pdf": [b"%PDF-"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".webp": [b"RIFF"],
    ".zip": [b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"],
    ".docx": [b"PK\x03\x04"],
    ".xlsx": [b"PK\x03\x04"],
    ".pptx": [b"PK\x03\x04"],
}
