import conf.config as config
from conf.config import setup_logger
import boto3
import botocore.exceptions
import os


logger = setup_logger()

s3_client = boto3.client('s3')
s3_resource = boto3.resource('s3')

bucket_name=os.getenv('BUCKET_NAME', config.BUCKET_NAME)
file_dir = os.getenv('FILE_DIR', config.FILE_DIR)
files = [f for f in os.listdir(file_dir) if os.path.isfile(os.path.join(file_dir, f))]
logger.info(f"Files to upload: {files}")

def bucket_exists(bucket_name):
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        return True
    except botocore.exceptions.ClientError as error:
        error_code = int(error.response['Error']['Code'])
        if error_code == 404:
            return False
        else:
            logger.error(f"Error checking bucket existence: {error}")
            return False
        

def upload_files(bucket_name, file_dir, files):
    for file in files:
        try:
            full_path = os.path.join(file_dir, file)
            logger.info(f"Uploading {file}...")
            with open(full_path, 'rb') as data:
                s3_resource.Bucket(bucket_name).put_object(Key=file, Body=data)
            logger.info(f"{file} uploaded successfully ✅")

        except FileNotFoundError as error:
                logger.error(f"{file} not found: {error}")
        except botocore.exceptions.ClientError as error:
                logger.error(f"AWS error while uploading {file}: {error}")
        except Exception as error:
                logger.error(f"Unexpected error with {file}: {error}")


if bucket_exists(bucket_name):
    upload_files(bucket_name, file_dir, files)
else:
    logger.error(f"Bucket '{bucket_name}' does not exist ❌")