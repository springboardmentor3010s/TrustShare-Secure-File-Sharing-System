
import os
import boto3
from dotenv import load_dotenv

load_dotenv()

s3 = boto3.client(
    "s3",
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    region_name=os.getenv("AWS_REGION")
)

bucket = os.getenv("AWS_S3_BUCKET")

try:
    # Upload test file
    s3.put_object(
        Bucket=bucket,
        Key="test/connection.txt",
        Body=b"TrustShare AWS S3 connection successful!"
    )

    print("SUCCESS: File uploaded to AWS S3")

    # Download test file
    response = s3.get_object(
        Bucket=bucket,
        Key="test/connection.txt"
    )

    print("Downloaded:", response["Body"].read().decode())

    # Delete test file
    s3.delete_object(
        Bucket=bucket,
        Key="test/connection.txt"
    )

    print("SUCCESS: Test file deleted")

except Exception as e:
    print("ERROR:", e)
