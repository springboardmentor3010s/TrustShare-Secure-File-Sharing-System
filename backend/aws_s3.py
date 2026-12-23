
import os
import boto3
from dotenv import load_dotenv

load_dotenv()

s3_client = boto3.client(
    "s3",
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    region_name=os.getenv("AWS_DEFAULT_REGION")
)

BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME")


def test_s3_connection():
    try:
        s3_client.head_bucket(Bucket=BUCKET_NAME)
        print("AWS S3 Connected Successfully!")
        return True
    except Exception as e:
        print("AWS S3 Connection Failed:", e)
        return False


def upload_to_s3(file_data, stored_name):
    try:
        s3_client.put_object(
            Bucket=BUCKET_NAME,
            Key=stored_name,
            Body=file_data,
            ContentType="application/octet-stream",
            ServerSideEncryption="AES256"
        )

        print("File uploaded to AWS S3 successfully!")
        return True

    except Exception as e:
        print("S3 Upload Error:", e)
        return False


def download_from_s3(stored_name):
    try:
        response = s3_client.get_object(
            Bucket=BUCKET_NAME,
            Key=stored_name
        )
        return response["Body"].read()

    except Exception as e:
        print("S3 Download Error:", e)
        return None


def delete_from_s3(stored_name):
    try:
        s3_client.delete_object(
            Bucket=BUCKET_NAME,
            Key=stored_name
        )
        print("File deleted from S3 successfully!")
        return True

    except Exception as e:
        print("S3 Delete Error:", e)
        return False
