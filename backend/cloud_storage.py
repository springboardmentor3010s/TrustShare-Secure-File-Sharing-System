
import os
from pathlib import Path

import boto3
from dotenv import load_dotenv
from botocore.config import Config

# Load environment variables from the project root
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_FILE)

ACCESS_KEY = os.getenv("TIGRIS_ACCESS_KEY_ID")
SECRET_KEY = os.getenv("TIGRIS_SECRET_ACCESS_KEY")
BUCKET_NAME = os.getenv("TIGRIS_BUCKET_NAME")
ENDPOINT_URL = os.getenv(
    "TIGRIS_ENDPOINT_URL",
    "https://t3.storage.dev"
)

if not all([ACCESS_KEY, SECRET_KEY, BUCKET_NAME]):
    raise RuntimeError("Tigris credentials are missing from .env")

# Create the S3-compatible Tigris client
s3_client = boto3.client(
    "s3",
    endpoint_url=ENDPOINT_URL,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    region_name="auto",
    config=Config(signature_version="s3v4")
)


def upload_to_cloud(storage_key: str, file_data: bytes):
    """Upload encrypted file bytes to Tigris."""
    s3_client.put_object(
        Bucket=BUCKET_NAME,
        Key=storage_key,
        Body=file_data
    )


def download_from_cloud(storage_key: str):
    """Retrieve encrypted file bytes from Tigris."""
    response = s3_client.get_object(
        Bucket=BUCKET_NAME,
        Key=storage_key
    )
    return response["Body"].read()


def delete_from_cloud(storage_key: str):
    """Delete an object from Tigris."""
    s3_client.delete_object(
        Bucket=BUCKET_NAME,
        Key=storage_key
    )
