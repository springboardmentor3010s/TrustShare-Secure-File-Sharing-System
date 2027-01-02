
import os
import boto3
import logging

from dotenv import load_dotenv
from botocore.exceptions import ClientError, BotoCoreError

load_dotenv()

logger = logging.getLogger(__name__)

# AWS Configuration
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
AWS_BUCKET = os.getenv("AWS_S3_BUCKET")

if not AWS_BUCKET:
    raise RuntimeError("AWS_S3_BUCKET is missing in .env")

# AWS S3 Client
s3_client = boto3.client(
    "s3",
    region_name=AWS_REGION
)


class StorageError(Exception):
    """Raised when an S3 storage operation fails."""
    pass


def upload_encrypted_file(object_key: str, encrypted_contents: bytes):
    """Upload AES-encrypted file contents to private S3 storage."""

    try:
        s3_client.put_object(
            Bucket=AWS_BUCKET,
            Key=object_key,
            Body=encrypted_contents,
            ContentType="application/octet-stream",
            ServerSideEncryption="AES256"
        )

        logger.info("Encrypted file uploaded: %s", object_key)
        return object_key

    except (ClientError, BotoCoreError) as exc:
        logger.exception("S3 upload failed")
        raise StorageError("Could not upload encrypted file") from exc


def download_encrypted_file(object_key: str) -> bytes:
    """Download encrypted file contents from S3."""

    try:
        response = s3_client.get_object(
            Bucket=AWS_BUCKET,
            Key=object_key
        )

        return response["Body"].read()

    except (ClientError, BotoCoreError) as exc:
        logger.exception("S3 download failed")
        raise StorageError("Could not download encrypted file") from exc


def delete_encrypted_file(object_key: str):
    """Delete an encrypted file from S3."""

    try:
        s3_client.delete_object(
            Bucket=AWS_BUCKET,
            Key=object_key
        )

        logger.info("Encrypted file deleted: %s", object_key)

    except (ClientError, BotoCoreError) as exc:
        logger.exception("S3 deletion failed")
        raise StorageError("Could not delete encrypted file") from exc


def encrypted_file_exists(object_key: str) -> bool:
    """Check whether an encrypted file exists in S3."""

    try:
        s3_client.head_object(
            Bucket=AWS_BUCKET,
            Key=object_key
        )
        return True

    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code")

        if error_code in ("404", "NoSuchKey", "NotFound"):
            return False

        logger.exception("S3 availability check failed")
        raise StorageError("Could not check file availability") from exc

    except BotoCoreError as exc:
        logger.exception("S3 availability check failed")
        raise StorageError("Could not check file availability") from exc
