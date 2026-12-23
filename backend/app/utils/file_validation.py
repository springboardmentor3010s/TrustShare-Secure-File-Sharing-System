import os
import re
from pathlib import Path

from app.core.constants import ALLOWED_EXTENSIONS, MAGIC_SIGNATURES, FileCategory
from app.core.exceptions import ValidationError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]")


def sanitize_filename(raw_filename: str | None) -> str:
    """
    Strip directory traversal sequences and control characters.
    Never use the resulting filename as a storage object key.
    """
    if not raw_filename or not raw_filename.strip():
        raise ValidationError("Filename cannot be empty.")

    # Reject explicit traversal tokens or null bytes early
    if "\x00" in raw_filename or ".." in raw_filename.replace("\\", "/").split("/"):
        raise ValidationError("Invalid filename: path traversal characters are forbidden.")

    # Extract only basename across both POSIX and Windows separators
    basename = raw_filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = SAFE_FILENAME_RE.sub("_", basename).strip(". ")
    if not cleaned or len(cleaned) > 220:
        raise ValidationError("Invalid filename format or length.")
    return cleaned


def sanitize_folder_name(raw_name: str) -> str:
    cleaned = raw_name.strip()
    if not cleaned or len(cleaned) > 120:
        raise ValidationError("Folder name must be between 1 and 120 characters.")
    if "/" in cleaned or "\\" in cleaned or ".." in cleaned or "\x00" in cleaned:
        raise ValidationError("Folder name contains invalid path characters.")
    return cleaned


def validate_file_metadata_and_signature(
    filename: str,
    content_type: str | None,
    header_bytes: bytes,
    total_size: int,
    max_upload_bytes: int,
) -> tuple[str, str, FileCategory]:
    if total_size <= 0:
        raise ValidationError("Uploaded file cannot be empty.")
    if total_size > max_upload_bytes:
        max_mb = max_upload_bytes // (1024 * 1024)
        raise ValidationError(f"File exceeds the maximum allowed upload size of {max_mb} MB.")

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"File extension '{ext or '(none)'}' is not permitted.")

    allowed_mimes, category = ALLOWED_EXTENSIONS[ext]
    normalized_mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()

    # Allow application/octet-stream only if magic bytes match for known binary formats
    if normalized_mime not in allowed_mimes and normalized_mime != "application/octet-stream":
        raise ValidationError(
            f"Content-Type '{normalized_mime}' does not match allowed types for '{ext}' files."
        )

    expected_magic = MAGIC_SIGNATURES.get(ext)
    if expected_magic:
        if not any(header_bytes.startswith(sig) for sig in expected_magic):
            raise ValidationError(
                f"File signature does not match declared '{ext}' format."
            )
    elif normalized_mime == "application/octet-stream":
        # Text-based formats without magic signatures must carry their proper text/doc MIME
        raise ValidationError(f"Explicit MIME type required for '{ext}' files.")

    resolved_mime = next(iter(allowed_mimes)) if normalized_mime == "application/octet-stream" else normalized_mime
    return safe_name, resolved_mime, category


def build_safe_content_disposition(filename: str) -> str:
    safe = os.path.basename(filename).replace('"', "'")
    return f'attachment; filename="{safe}"'


def build_inline_content_disposition(filename: str) -> str:
    safe = os.path.basename(filename).replace('"', "'")
    return f'inline; filename="{safe}"'


def extract_client_meta(request) -> tuple[str | None, str | None]:
    """Safely extract client IP (honoring proxy X-Forwarded-For) and User-Agent."""
    forwarded = request.headers.get("x-forwarded-for") if request else None
    if forwarded:
        ip = forwarded.split(",")[0].strip()[:64]
    elif request and request.client:
        ip = str(request.client.host)[:64]
    else:
        ip = None
    ua = request.headers.get("user-agent") if request else None
    return ip, (ua[:250] if ua else None)
