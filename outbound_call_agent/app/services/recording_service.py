"""
app/services/recording_service.py
Service for downloading Twilio call recordings and uploading to S3
"""
import asyncio
import logging
from pathlib import Path
from typing import Optional
import aiohttp
import tempfile
import os
from app.core.config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN
from app.services.s3_service import get_s3_service

logger = logging.getLogger(__name__)


class RecordingService:
    """Service for handling call recordings"""

    def __init__(self):
        """Initialize recording service"""
        self.twilio_account_sid = TWILIO_ACCOUNT_SID
        self.twilio_auth_token = TWILIO_AUTH_TOKEN

    async def download_and_upload_recording(
        self,
        recording_sid: str,
        call_sid: str,
        format: str = "wav"
    ) -> bool:
        """
        Download a Twilio recording and directly upload to S3 without saving locally

        Args:
            recording_sid: Twilio recording SID
            call_sid: Associated call SID
            format: Recording format (wav, mp3, etc.)

        Returns:
            True if successful, False otherwise
        """
        temp_file = None
        try:
            # Construct Twilio recording URL
            recording_url = (
                f"https://api.twilio.com/2010-04-01/Accounts/"
                f"{self.twilio_account_sid}/Recordings/{recording_sid}.{format}"
            )

            logger.info(f"Downloading recording {recording_sid} in {format} format")
            print(f"📼 Downloading recording from Twilio...")

            # Download with authentication
            auth = aiohttp.BasicAuth(self.twilio_account_sid, self.twilio_auth_token)

            async with aiohttp.ClientSession(auth=auth) as session:
                async with session.get(recording_url) as response:
                    if response.status == 200:
                        content = await response.read()

                        # Construct the expected filename that matches database S3 key
                        expected_filename = f"recording_{call_sid}_{recording_sid}.{format}"

                        # Create temporary file
                        temp_file = tempfile.NamedTemporaryFile(
                            mode='wb',
                            suffix=f'.{format}',
                            delete=False
                        )
                        temp_file.write(content)
                        temp_file.close()

                        logger.info(f"Recording downloaded to temporary file")
                        print(f"✅ Recording downloaded ({len(content)} bytes)")

                        # Upload to S3 with the correct S3 key
                        s3_service = get_s3_service()
                        s3_key = f"recordings/{call_sid}/{expected_filename}"
                        success = s3_service.upload_file(
                            temp_file.name,
                            s3_key=s3_key,
                            content_type=f'audio/{format}'
                        )

                        # Clean up temp file
                        os.unlink(temp_file.name)

                        if success:
                            logger.info(f"Recording uploaded to S3 successfully")
                            print(f"☁️ Recording uploaded to S3")
                            return True
                        else:
                            logger.error(f"Failed to upload recording to S3")
                            print(f"❌ Failed to upload recording to S3")
                            return False
                    else:
                        logger.error(f"Failed to download recording: HTTP {response.status}")
                        print(f"❌ Failed to download recording: HTTP {response.status}")
                        return False

        except Exception as e:
            logger.error(f"Error processing recording {recording_sid}: {e}")
            print(f"❌ Error processing recording: {e}")
            return False
        finally:
            # Ensure temp file is cleaned up
            if temp_file and os.path.exists(temp_file.name):
                try:
                    os.unlink(temp_file.name)
                except:
                    pass

    async def process_recording(
        self,
        recording_sid: str,
        call_sid: str,
        format: str = "wav",
        upload_to_s3: bool = True
    ) -> bool:
        """
        Download recording and upload directly to S3 (no local storage)

        Args:
            recording_sid: Twilio recording SID
            call_sid: Associated call SID
            format: Recording format
            upload_to_s3: Whether to upload to S3 (always True now)

        Returns:
            True if successful, False otherwise
        """
        return await self.download_and_upload_recording(recording_sid, call_sid, format)



# Singleton instance
_recording_service_instance: Optional[RecordingService] = None


def get_recording_service() -> RecordingService:
    """Get or create recording service singleton"""
    global _recording_service_instance

    if _recording_service_instance is None:
        _recording_service_instance = RecordingService()

    return _recording_service_instance
