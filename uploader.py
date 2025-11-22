import boto3
import botocore
from conf.config import setup_logger

logger = setup_logger()

# Use boto3 default credential resolution (env, shared credentials file, IAM role, etc.)
s3_client = boto3.client('s3')


def bucket_exists(bucket_name: str) -> bool:
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        return True
    except botocore.exceptions.ClientError as error:
        # If the bucket does not exist or access is denied, head_bucket will raise
        try:
            error_code = int(error.response['Error'].get('Code', 0))
        except Exception:
            error_code = 0
        if error_code == 404:
            return False
        logger.error(f"Error checking bucket existence: {error}")
        return False


def upload_fileobj(bucket_name: str, key: str, fileobj) -> bool:
    """Upload a file-like object to S3.

    Args:
        bucket_name: target S3 bucket
        key: object key (filename in bucket)
        fileobj: file-like object opened in binary mode

    Returns:
        True on success, False otherwise
    """
    try:
        # Ensure pointer is at start
        try:
            fileobj.seek(0)
        except Exception:
            pass

        s3_client.upload_fileobj(fileobj, bucket_name, key)
        logger.info(f"{key} uploaded successfully to {bucket_name}")
        return True
    except botocore.exceptions.ClientError as error:
        logger.error(f"AWS error while uploading {key}: {error}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading {key}: {e}")
        return False
