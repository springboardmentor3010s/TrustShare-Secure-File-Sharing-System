import os
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"

print("ENV PATH:", env_path)
print("FILE EXISTS:", env_path.exists())

load_dotenv(env_path, override=True)


print("AWS_ACCESS_KEY_ID =", "LOADED" if os.getenv("AWS_ACCESS_KEY_ID") else "MISSING")

print("AWS_SECRET_ACCESS_KEY =", "LOADED" if os.getenv("AWS_SECRET_ACCESS_KEY") else "MISSING")

print("AWS REGION:", os.getenv("AWS_REGION"))

print("AWS DEFAULT REGION:", os.getenv("AWS_DEFAULT_REGION"))

print("BUCKET:", os.getenv("AWS_STORAGE_BUCKET_NAME"))

