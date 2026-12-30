"""AES-256-GCM envelope encryption; interchangeable private local/S3 storage."""
import base64, json, os, secrets, pathlib, threading
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = pathlib.Path(os.getenv("DATA_DIR", str(ROOT))).resolve()
DATA.mkdir(parents=True, exist_ok=True)
UPLOAD = DATA / "uploads"
UPLOAD.mkdir(exist_ok=True)
KEYRING = DATA / "keyring.json"
_lock = threading.RLock()

def b64(data):
    return base64.urlsafe_b64encode(data).decode("ascii")

def unb64(data):
    return base64.urlsafe_b64decode(data)

def _save(ring):
    temp = KEYRING.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as file:
        json.dump(ring, file)
    os.chmod(temp, 0o600)
    os.replace(temp, KEYRING)

def ring():
    with _lock:
        if not KEYRING.exists():
            _save({"active": "1", "keys": {"1": b64(AESGCM.generate_key(bit_length=256))}})
        return json.loads(KEYRING.read_text(encoding="utf-8"))

def wrap_key(key, r=None):
    r = r or ring()
    version = r["active"]
    nonce = secrets.token_bytes(12)
    return version + ":" + b64(nonce + AESGCM(unb64(r["keys"][version])).encrypt(nonce, key, b"TrustShare/key/v1"))

def unwrap_key(wrapped):
    version, encoded = wrapped.split(":", 1)
    data = unb64(encoded)
    return AESGCM(unb64(ring()["keys"][version])).decrypt(data[:12], data[12:], b"TrustShare/key/v1")

def encrypt_bytes(plain):
    key = AESGCM.generate_key(bit_length=256)
    nonce = secrets.token_bytes(12)
    return b"TSG1" + nonce + AESGCM(key).encrypt(nonce, plain, b"TrustShare/file/v1"), wrap_key(key)

def decrypt_bytes(data, wrapped):
    if data[:4] != b"TSG1":
        raise ValueError("Invalid encrypted file")
    return AESGCM(unwrap_key(wrapped)).decrypt(data[4:16], data[16:], b"TrustShare/file/v1")

def rotate_master_key():
    with _lock:
        r = ring()
        v = str(int(r["active"]) + 1)
        r["keys"][v] = b64(AESGCM.generate_key(bit_length=256))
        r["active"] = v
        _save(r)
        return r

def _client():
    import boto3
    return boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None, region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"))

def backend():
    return "s3" if os.getenv("S3_BUCKET") else "local"

def put(name, ciphertext):
    if backend() == "s3":
        _client().put_object(Bucket=os.environ["S3_BUCKET"], Key="trustshare/" + name, Body=ciphertext, ContentType="application/octet-stream")
    else:
        (UPLOAD / name).write_bytes(ciphertext)

def get(name):
    if backend() == "s3":
        response = _client().get_object(Bucket=os.environ["S3_BUCKET"], Key="trustshare/" + name)
        return response["Body"].read()
    return (UPLOAD / name).read_bytes()

def remove(name):
    if backend() == "s3":
        _client().delete_object(Bucket=os.environ["S3_BUCKET"], Key="trustshare/" + name)
    else:
        (UPLOAD / name).unlink(missing_ok=True)
