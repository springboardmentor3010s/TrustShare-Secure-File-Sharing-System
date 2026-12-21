import boto3
from botocore.config import Config as BotoConfig

from app.core.config import get_settings
from app.core.exceptions import StorageConfigurationError


def create_s3_client():
    """Create a TLS-enforced boto3 S3 client from validated server-side credentials."""
    settings = get_settings()
    if not settings.AWS_S3_BUCKET_NAME:
        raise StorageConfigurationError("AWS_S3_BUCKET_NAME is not configured.")
    if not settings.AWS_ACCESS_KEY_ID or not settings.AWS_SECRET_ACCESS_KEY:
        raise StorageConfigurationError(
            "AWS S3 credentials (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY) are not configured."
        )

    endpoint_url = settings.AWS_S3_ENDPOINT_URL.strip()
    use_ssl = not endpoint_url.lower().startswith("http://")

    boto_cfg = BotoConfig(
        region_name=settings.AWS_REGION,
        signature_version="s3v4",
        retries={"max_attempts": 3, "mode": "standard"},
    )
    kwargs = {
        "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
        "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
        "region_name": settings.AWS_REGION,
        "use_ssl": use_ssl,
        "config": boto_cfg,
    }
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url

    return boto3.client("s3", **kwargs)
