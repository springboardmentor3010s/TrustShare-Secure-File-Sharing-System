import os
import base64
from pathlib import Path

from dotenv import load_dotenv
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag


# Load the root TrustShare .env file
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_FILE)


def get_encryption_key() -> bytes:
    """Load and validate the AES-256 encryption key."""
    encoded_key = os.getenv("FILE_ENCRYPTION_KEY")

    if not encoded_key:
        raise RuntimeError(
            "FILE_ENCRYPTION_KEY is missing from the root .env file"
        )

    try:
        key = base64.b64decode(encoded_key, validate=True)
    except Exception as exc:
        raise RuntimeError(
            "Invalid FILE_ENCRYPTION_KEY encoding"
        ) from exc

    if len(key) != 32:
        raise RuntimeError(
            "AES-256 requires a 32-byte encryption key"
        )

    return key


def encrypt_file(file_data: bytes) -> bytes:
    """Encrypt file bytes using AES-256-GCM.

    Stored format: 12-byte nonce + ciphertext + 16-byte authentication tag.
    """
    if not isinstance(file_data, bytes):
        raise TypeError("file_data must be bytes")

    key = get_encryption_key()
    aesgcm = AESGCM(key)

    nonce = os.urandom(12)
    encrypted_data = aesgcm.encrypt(nonce, file_data, None)

    return nonce + encrypted_data


def decrypt_file(encrypted_data: bytes) -> bytes:
    """Decrypt bytes previously produced by encrypt_file()."""
    if not isinstance(encrypted_data, bytes):
        raise TypeError("encrypted_data must be bytes")

    # 12-byte nonce plus the minimum 16-byte GCM authentication tag.
    if len(encrypted_data) < 28:
        raise ValueError("Encrypted file is too short or corrupted")

    key = get_encryption_key()
    nonce = encrypted_data[:12]
    ciphertext_and_tag = encrypted_data[12:]

    try:
        return AESGCM(key).decrypt(nonce, ciphertext_and_tag, None)
    except InvalidTag as exc:
        raise ValueError(
            "File authentication failed; the key may be incorrect or data corrupted"
        ) from exc
