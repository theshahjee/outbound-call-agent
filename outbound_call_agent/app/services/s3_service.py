"""
app/services/s3_service.py
AWS S3 service for uploading call recordings and transcripts
"""
import boto3
from botocore.exceptions import ClientError
from pathlib import Path
from typing import Optional
import logging
from app.core.config import (
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_REGION,
    BUCKET_NAME
)

logger = logging.getLogger(__name__)


class S3Service:
    """Service for uploading files to AWS S3"""

    def __init__(self):
        """Initialize S3 client with credentials from environment"""
        if not all([AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, BUCKET_NAME]):
            raise ValueError(
                "AWS configuration missing. Please set AWS_ACCESS_KEY_ID, "
                "AWS_SECRET_ACCESS_KEY, AWS_REGION, and BUCKET_NAME in .env"
            )

        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )
        self.bucket_name = BUCKET_NAME
        logger.info(f"S3 Service initialized with bucket: {self.bucket_name}")

    def upload_file(
        self,
        file_path: str,
        s3_key: Optional[str] = None,
        content_type: Optional[str] = None
    ) -> bool:
        """
        Upload a file to S3

        Args:
            file_path: Local path to the file to upload
            s3_key: S3 object key (path). If None, uses filename
            content_type: MIME type of the file

        Returns:
            True if upload was successful, False otherwise
        """
        try:
            file_path_obj = Path(file_path)

            if not file_path_obj.exists():
                logger.error(f"File not found: {file_path}")
                return False

            # Use filename as S3 key if not provided
            if s3_key is None:
                s3_key = file_path_obj.name

            # Prepare extra args
            extra_args = {}
            if content_type:
                extra_args['ContentType'] = content_type

            # Upload file
            logger.info(f"Uploading {file_path} to s3://{self.bucket_name}/{s3_key}")

            if extra_args:
                self.s3_client.upload_file(
                    str(file_path_obj),
                    self.bucket_name,
                    s3_key,
                    ExtraArgs=extra_args
                )
            else:
                self.s3_client.upload_file(
                    str(file_path_obj),
                    self.bucket_name,
                    s3_key
                )

            logger.info(f"Successfully uploaded to S3: {s3_key}")
            print(f"✅ Uploaded to S3: s3://{self.bucket_name}/{s3_key}")
            return True

        except ClientError as e:
            logger.error(f"AWS S3 error uploading {file_path}: {e}")
            print(f"❌ S3 upload failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error uploading {file_path}: {e}")
            print(f"❌ Upload error: {e}")
            return False

    def upload_transcript(
        self,
        transcript_path: str,
        call_sid: str
    ) -> bool:
        """
        Upload a transcript file to S3 in the transcripts/ folder

        Args:
            transcript_path: Local path to transcript file
            call_sid: Call SID for organizing files

        Returns:
            True if upload was successful
        """
        file_name = Path(transcript_path).name
        s3_key = f"transcripts/{call_sid}/{file_name}"

        return self.upload_file(
            transcript_path,
            s3_key=s3_key,
            content_type='text/plain'
        )

    def upload_recording(
        self,
        recording_path: str,
        call_sid: str,
        recording_format: str = 'wav'
    ) -> bool:
        """
        Upload a call recording to S3 in the recordings/ folder

        Args:
            recording_path: Local path to recording file
            call_sid: Call SID for organizing files
            recording_format: Audio format (wav, mp3, etc.)

        Returns:
            True if upload was successful
        """
        file_name = Path(recording_path).name
        s3_key = f"recordings/{call_sid}/{file_name}"

        # Set content type based on format
        content_type_map = {
            'wav': 'audio/wav',
            'mp3': 'audio/mpeg',
            'ogg': 'audio/ogg',
            'webm': 'audio/webm'
        }
        content_type = content_type_map.get(recording_format.lower(), 'audio/wav')

        return self.upload_file(
            recording_path,
            s3_key=s3_key,
            content_type=content_type
        )

    def get_file_url(self, s3_key: str, expiration: int = 3600, content_type: str = None) -> Optional[str]:
        """
        Generate a presigned URL for accessing a file in S3 with proper headers for browser playback

        Args:
            s3_key: S3 object key
            expiration: URL expiration time in seconds (default: 1 hour)
            content_type: Optional content type to set in response headers

        Returns:
            Presigned URL or None if error
        """
        try:
            # Build params for presigned URL
            params = {
                'Bucket': self.bucket_name,
                'Key': s3_key
            }

            # Determine content type from file extension if not provided
            if content_type is None:
                if s3_key.endswith('.wav'):
                    content_type = 'audio/wav'
                elif s3_key.endswith('.mp3'):
                    content_type = 'audio/mpeg'
                elif s3_key.endswith('.txt'):
                    content_type = 'text/plain'
                else:
                    content_type = 'application/octet-stream'

            # Generate presigned URL without response headers
            # This avoids issues with certain browsers and audio players
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params=params,
                ExpiresIn=expiration
            )
            logger.info(f"Generated presigned URL for {s3_key} (expecting content-type: {content_type})")
            return url
        except ClientError as e:
            logger.error(f"Error generating presigned URL: {e}")
            return None


# Singleton instance
_s3_service_instance: Optional[S3Service] = None


def get_s3_service() -> S3Service:
    """Get or create S3 service singleton instance"""
    global _s3_service_instance

    if _s3_service_instance is None:
        _s3_service_instance = S3Service()

    return _s3_service_instance
