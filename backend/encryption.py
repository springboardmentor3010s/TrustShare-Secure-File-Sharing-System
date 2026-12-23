
import os
import base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Load existing and new encryption keys
KEYS = {}

for version, env_name in {
    1: "AES_SECRET_KEY",
    2: "AES_SECRET_KEY_V2"
}.items():
    secret = os.getenv(env_name)

    if secret:
        key = bytes.fromhex(secret)

        if len(key) != 32:
            raise ValueError(
                f"AES key version {version} must be 32 bytes"
            )

        KEYS[version] = key

if 1 not in KEYS:
    raise RuntimeError("AES_SECRET_KEY is not configured")

CURRENT_KEY_VERSION = int(
    os.getenv("AES_CURRENT_KEY_VERSION", "1")
)

if CURRENT_KEY_VERSION not in KEYS:
    raise RuntimeError("Current AES key version is not configured")


def encrypt_file(file_data: bytes):
    version = CURRENT_KEY_VERSION
    aes = AESGCM(KEYS[version])
    nonce = os.urandom(12)

    encrypted_data = aes.encrypt(nonce, file_data, None)

    return {
        "encrypted_data": encrypted_data,
        "nonce": base64.b64encode(nonce).decode("utf-8"),
        "key_version": version
    }


def decrypt_file(
    encrypted_data: bytes,
    nonce: str,
    key_version: int = 1
):
    if key_version not in KEYS:
        raise ValueError("Encryption key version unavailable")

    aes = AESGCM(KEYS[key_version])
    nonce_bytes = base64.b64decode(nonce, validate=True)

    if len(nonce_bytes) != 12:
        raise ValueError("Invalid encryption nonce")

    return aes.decrypt(nonce_bytes, encrypted_data, None)
