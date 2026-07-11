import boto3
import base64
import logging
import struct
from typing import AsyncIterator
from app.core.config import AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION
import asyncio
from functools import partial

logger = logging.getLogger(__name__)

# Mulaw encoding (ITU-T G.711)
_MULAW_BIAS = 0x84
_MULAW_CLIP = 32635

def _linear_to_mulaw(sample):
    """Convert a 16-bit signed linear PCM sample to 8-bit mulaw"""
    # Get the sign and magnitude
    sign = (sample >> 8) & 0x80
    if sign != 0:
        sample = -sample
    if sample > _MULAW_CLIP:
        sample = _MULAW_CLIP

    # Add bias
    sample = sample + _MULAW_BIAS

    # Find the segment number
    seg = 0
    if sample >= 256:
        sample_shifted = sample >> 8
        seg = 1
        while sample_shifted > 1:
            seg += 1
            sample_shifted >>= 1

    # Combine sign, segment, and quantization
    quant = (sample >> (seg + 3)) & 0x0F
    mulaw = ~(sign | (seg << 4) | quant)

    return mulaw & 0xFF


class PollyService:
    """
    Service for converting text to speech using Amazon Polly.
    Streams audio in real-time for low-latency voice synthesis.
    """

    def __init__(self, access_key: str = None, secret_key: str = None, region: str = None):
        self.access_key = access_key or AWS_ACCESS_KEY_ID
        self.secret_key = secret_key or AWS_SECRET_ACCESS_KEY
        self.region = region or AWS_REGION
        self.polly_client = None

        # Instantiated as a module-level singleton, but AWS Polly is only one of
        # several voice providers. If AWS isn't configured, warn now and build
        # the client lazily on first use (see _get_client).
        if self.access_key and self.secret_key:
            self.polly_client = boto3.client(
                'polly',
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
                region_name=self.region
            )
        else:
            logger.warning(
                "AWS Polly is not configured "
                "(set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY). "
                "Voice synthesis via Polly will be unavailable."
            )

    def _get_client(self):
        if self.polly_client is None:
            raise ValueError(
                "AWS Polly is not configured. Set AWS_ACCESS_KEY_ID and "
                "AWS_SECRET_ACCESS_KEY, or select a different VOICE_PROVIDER."
            )
        return self.polly_client

    async def text_to_speech_stream(
        self,
        text: str,
        voice_id: str = "Joanna",
        output_format: str = "pcm"
    ) -> AsyncIterator[bytes]:
        """
        Convert text to speech and stream audio chunks.

        Args:
            text: The text to convert to speech
            voice_id: Voice ID to use (e.g., "Joanna", "Matthew", "Amy")
            output_format: Audio format (pcm for Twilio compatibility)

        Yields:
            Audio chunks as bytes
        """
        self._get_client()  # fail fast with a clear message if not configured
        try:
            # Run the Polly synthesize_speech call in a thread pool
            loop = asyncio.get_event_loop()

            # Configure synthesis parameters
            synth_params = {
                'Text': text,
                'TextType': 'text',  # Use plain text, not SSML
                'OutputFormat': output_format,
                'VoiceId': voice_id,
                'SampleRate': '8000',  # 8kHz for Twilio
                'Engine': 'neural'  # Use neural engine for better quality
            }

            # Try neural engine first, fallback to standard if not available
            try:
                response = await loop.run_in_executor(
                    None,
                    partial(self.polly_client.synthesize_speech, **synth_params)
                )
            except Exception as neural_error:
                if 'not supported in this region' in str(neural_error) or 'not supported' in str(neural_error).lower():
                    logger.info(f"Neural engine not available, falling back to standard engine")
                    # Fallback to standard engine
                    synth_params['Engine'] = 'standard'
                    response = await loop.run_in_executor(
                        None,
                        partial(self.polly_client.synthesize_speech, **synth_params)
                    )
                else:
                    raise

            # Stream the audio in chunks
            audio_stream = response.get('AudioStream')
            if audio_stream:
                chunk_size = 1024
                while True:
                    chunk = await loop.run_in_executor(None, audio_stream.read, chunk_size)
                    if not chunk:
                        break
                    yield chunk

        except Exception as e:
            logger.error(f"Error in Polly text-to-speech: {str(e)}")
            raise

    async def text_to_speech_base64(
        self,
        text: str,
        voice_id: str = "Joanna",
        output_format: str = "pcm"
    ) -> AsyncIterator[str]:
        """
        Convert text to speech and yield base64-encoded audio chunks.
        This is compatible with Twilio's media stream format.

        Args:
            text: The text to convert to speech
            voice_id: Voice ID to use
            output_format: Audio format (pcm for Twilio compatibility)

        Yields:
            Base64-encoded audio chunks in mulaw format
        """
        chunk_count = 0
        total_pcm_bytes = 0
        total_mulaw_bytes = 0

        async for chunk in self.text_to_speech_stream(text, voice_id, output_format):
            # Convert PCM to mulaw for Twilio
            # Polly outputs 16-bit PCM at 8kHz, Twilio expects 8-bit mulaw
            try:
                # Convert 16-bit PCM to mulaw (8-bit)
                # Unpack 16-bit samples (little-endian signed short)
                num_samples = len(chunk) // 2
                pcm_samples = struct.unpack(f'<{num_samples}h', chunk)

                # Convert each sample to mulaw
                mulaw_bytes = bytes([_linear_to_mulaw(sample) for sample in pcm_samples])

                chunk_count += 1
                total_pcm_bytes += len(chunk)
                total_mulaw_bytes += len(mulaw_bytes)

                if chunk_count == 1:
                    logger.info(f"🎙️ Polly TTS: First chunk - PCM: {len(chunk)}B → mulaw: {len(mulaw_bytes)}B")

                yield base64.b64encode(mulaw_bytes).decode('utf-8')
            except Exception as e:
                logger.error(f"❌ Error converting PCM to mulaw: {e}")
                import traceback
                logger.error(traceback.format_exc())
                # Fallback: send raw PCM if conversion fails
                yield base64.b64encode(chunk).decode('utf-8')

        if chunk_count > 0:
            logger.info(f"✅ Polly TTS complete: {chunk_count} chunks, {total_pcm_bytes}B PCM → {total_mulaw_bytes}B mulaw")

    async def get_available_voices(self):
        """
        Get list of available voices from Amazon Polly.
        Useful for voice selection.
        """
        try:
            client = self._get_client()
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                client.describe_voices
            )
            return response.get('Voices', [])
        except Exception as e:
            logger.error(f"Error getting available voices: {str(e)}")
            return []


# Create a singleton instance
polly_service = PollyService()
