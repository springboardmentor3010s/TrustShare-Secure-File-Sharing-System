
import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from jose import jwt
from passlib.context import CryptContext
from dotenv import load_dotenv
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ADMIN_BOOTSTRAP_TOKEN = os.getenv("ADMIN_BOOTSTRAP_TOKEN")

if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing from .env")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
MFA_ENCRYPTION_KEY = os.getenv("MFA_ENCRYPTION_KEY")


class MFAEncryptionConfigurationError(RuntimeError):
    pass

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    data: dict,
    expires_delta: timedelta | None = None
):
    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    to_encode.update({"exp": expire})

    return jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, timestamp: float | None = None) -> str:
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).timestamp()
    counter = int(timestamp // 30)
    padded_secret = secret.upper() + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded_secret)
    digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def matching_totp_counter(
    secret: str,
    code: str,
    timestamp: float | None = None,
) -> int | None:
    if not code.isdigit() or len(code) != 6:
        return None
    now = timestamp
    if now is None:
        now = datetime.now(timezone.utc).timestamp()
    counter = int(now // 30)
    for candidate in (counter - 1, counter, counter + 1):
        if hmac.compare_digest(totp_code(secret, candidate * 30), code):
            return candidate
    return None


def verify_totp(secret: str, code: str, timestamp: float | None = None) -> bool:
    return matching_totp_counter(secret, code, timestamp) is not None


def encrypt_mfa_secret(secret: str) -> bytes:
    key = _mfa_encryption_key()
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(
        nonce,
        secret.encode("ascii"),
        b"trustshare:user-mfa:v1",
    )
    return nonce + ciphertext


def decrypt_mfa_secret(encrypted_secret: bytes) -> str:
    key = _mfa_encryption_key()
    nonce, ciphertext = encrypted_secret[:12], encrypted_secret[12:]
    return AESGCM(key).decrypt(
        nonce,
        ciphertext,
        b"trustshare:user-mfa:v1",
    ).decode("ascii")


def _mfa_encryption_key() -> bytes:
    if not MFA_ENCRYPTION_KEY or len(MFA_ENCRYPTION_KEY) < 32:
        raise MFAEncryptionConfigurationError(
            "MFA_ENCRYPTION_KEY must be configured with at least 32 characters"
        )
    return hashlib.sha256(
        b"trustshare:mfa-encryption:v1:"
        + MFA_ENCRYPTION_KEY.encode("utf-8")
    ).digest()
