"""Milestone 2: AES-256 encryption, key management and cloud storage (AWS S3).

If S3_BUCKET is not set, encrypted files go to a local "uploads" folder instead,
so you can test the encryption without an AWS account.
"""
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

S3_BUCKET = os.getenv("S3_BUCKET")   # set this to use AWS S3
UPLOAD_DIR = "uploads"               # local fallback folder
os.makedirs(UPLOAD_DIR, exist_ok=True)

if S3_BUCKET:
    import boto3
    s3 = boto3.client("s3")          # AWS keys and region come from environment variables


# ---------------- Encryption (AES-256) ----------------
def encrypt(data: bytes):
    """Encrypt with a brand-new 256-bit key. Returns (key, encrypted_bytes)."""
    key = AESGCM.generate_key(bit_length=256)   # unique key for every file
    nonce = os.urandom(12)                      # unique value for every encryption
    encrypted = nonce + AESGCM(key).encrypt(nonce, data, None)
    return key.hex(), encrypted


def decrypt(key_hex: str, encrypted: bytes) -> bytes:
    """Decrypt in memory. Raises an error if the file was changed or the key is wrong."""
    nonce, ciphertext = encrypted[:12], encrypted[12:]
    return AESGCM(bytes.fromhex(key_hex)).decrypt(nonce, ciphertext, None)


# ---------------- Key management ----------------
# Every file has its own key. Before a file key is saved in the database it is
# locked ("wrapped") with one MASTER key, so the database alone cannot open any file.
# The master key comes from the MASTER_KEY setting, or from the master.key file
# (created automatically the first time). BACK UP master.key: without it, files cannot be opened.
MASTER_KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "master.key")


def _load_master_key() -> bytes:
    if os.getenv("MASTER_KEY"):
        return bytes.fromhex(os.getenv("MASTER_KEY"))
    if os.path.exists(MASTER_KEY_FILE):
        with open(MASTER_KEY_FILE) as f:
            return bytes.fromhex(f.read().strip())
    key = AESGCM.generate_key(bit_length=256)
    with open(MASTER_KEY_FILE, "w") as f:
        f.write(key.hex())
    return key


MASTER_KEY = _load_master_key()


def wrap_key(file_key_hex: str) -> str:
    """Lock a file key with the master key (this is what is saved in the database)."""
    nonce = os.urandom(12)
    locked = AESGCM(MASTER_KEY).encrypt(nonce, bytes.fromhex(file_key_hex), None)
    return (nonce + locked).hex()


def unwrap_key(stored: str) -> str:
    """Unlock a file key. Keys saved before this step (64 characters) are returned as they are."""
    if len(stored) == 64:
        return stored
    raw = bytes.fromhex(stored)
    return AESGCM(MASTER_KEY).decrypt(raw[:12], raw[12:], None).hex()


# ---------------- Storage (S3 or local folder) ----------------
def save_blob(name: str, data: bytes):
    if S3_BUCKET:
        s3.put_object(Bucket=S3_BUCKET, Key=name, Body=data,
                      ServerSideEncryption="AES256")   # S3 encrypts it again at rest
    else:
        with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
            f.write(data)


def load_blob(name: str) -> bytes:
    if S3_BUCKET:
        return s3.get_object(Bucket=S3_BUCKET, Key=name)["Body"].read()
    with open(os.path.join(UPLOAD_DIR, name), "rb") as f:
        return f.read()


def delete_blob(name: str):
    if S3_BUCKET:
        s3.delete_object(Bucket=S3_BUCKET, Key=name)
    elif os.path.exists(os.path.join(UPLOAD_DIR, name)):
        os.remove(os.path.join(UPLOAD_DIR, name))


# ---------------- Storage status (shown to the admin) ----------------
def storage_status() -> dict:
    """Checks that the storage really works by writing, reading and deleting a tiny test object."""
    if not S3_BUCKET:
        return {"backend": "Local folder", "ok": True, "detail": UPLOAD_DIR}
    try:
        save_blob("_trustshare_check", b"ok")
        assert load_blob("_trustshare_check") == b"ok"
        delete_blob("_trustshare_check")
        return {"backend": "AWS S3", "ok": True, "detail": S3_BUCKET}
    except Exception as e:
        return {"backend": "AWS S3", "ok": False, "detail": str(e)[:150]}
