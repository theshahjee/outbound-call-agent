import aiohttp
import base64
import logging
from typing import AsyncIterator
from app.core.config import ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID

logger = logging.getLogger(__name__)


class ElevenLabsService:
    """
    Service for converting text to speech using ElevenLabs API.
    Streams audio in real-time for low-latency voice synthesis.
    """

    BASE_URL = "https://api.elevenlabs.io/v1"

    def __init__(self, api_key: str = None, voice_id: str = None):
        self.api_key = api_key or ELEVENLABS_API_KEY
        self.voice_id = voice_id or ELEVENLABS_VOICE_ID

        # Don't fail at construction time — the service is instantiated as a
        # module-level singleton, but ElevenLabs is only one of several voice
        # providers. If it isn't configured, warn now and fail only if it's
        # actually used (see _ensure_configured).
        if not self.api_key or not self.voice_id:
            logger.warning(
                "ElevenLabs is not fully configured "
                "(set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID). "
                "Voice synthesis via ElevenLabs will be unavailable."
            )

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.voice_id)

    def _ensure_configured(self):
        if not self.is_configured:
            raise ValueError(
                "ElevenLabs is not configured. Set ELEVENLABS_API_KEY and "
                "ELEVENLABS_VOICE_ID, or select a different VOICE_PROVIDER."
            )

    async def text_to_speech_stream(
        self,
        text: str,
        output_format: str = "ulaw_8000"
    ) -> AsyncIterator[bytes]:
        """
        Convert text to speech and stream audio chunks.

        Args:
            text: The text to convert to speech
            output_format: Audio format (ulaw_8000 for Twilio compatibility)

        Yields:
            Audio chunks as bytes
        """
        self._ensure_configured()
        url = f"{self.BASE_URL}/text-to-speech/{self.voice_id}/stream"

        headers = {
            "Accept": "audio/mpeg",
            "xi-api-key": self.api_key,
            "Content-Type": "application/json"
        }

        # Voice settings optimized for Vapi integration
        data = {
            "text": text,
            "model_id": "eleven_turbo_v2_5",  # Fastest model for real-time (from Vapi config)
            "output_format": output_format,
            "voice_settings": {
                "stability": 0.5,              # From Vapi config
                "similarity_boost": 0.75,       # From Vapi config
                "style": 0.0,
                "use_speaker_boost": True
            },
            "optimize_streaming_latency": 4,  # Maximum latency optimization for real-time
            "apply_text_normalization": "auto"
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=data) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"ElevenLabs API error: {response.status} - {error_text}")
                        raise Exception(f"ElevenLabs API error: {response.status}")

                    # Stream the audio chunks
                    async for chunk in response.content.iter_chunked(1024):
                        if chunk:
                            yield chunk

        except Exception as e:
            logger.error(f"Error in ElevenLabs text-to-speech: {str(e)}")
            raise

    async def text_to_speech_base64(
        self,
        text: str,
        output_format: str = "ulaw_8000"
    ) -> AsyncIterator[str]:
        """
        Convert text to speech and yield base64-encoded audio chunks.
        This is compatible with Twilio's media stream format.

        Args:
            text: The text to convert to speech
            output_format: Audio format (ulaw_8000 for Twilio compatibility)

        Yields:
            Base64-encoded audio chunks
        """
        async for chunk in self.text_to_speech_stream(text, output_format):
            yield base64.b64encode(chunk).decode('utf-8')

    async def get_available_voices(self):
        """
        Get list of available voices from ElevenLabs.
        Useful for voice selection.
        """
        url = f"{self.BASE_URL}/voices"

        headers = {
            "xi-api-key": self.api_key
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get('voices', [])
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to get voices: {response.status} - {error_text}")
                        return []
        except Exception as e:
            logger.error(f"Error getting available voices: {str(e)}")
            return []


# Create a singleton instance
elevenlabs_service = ElevenLabsService()
