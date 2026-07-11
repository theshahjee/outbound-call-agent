from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
from app.core.config import (
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    PHONE_NUMBER_FROM,
    WEBHOOK_URL,
    RECORDING_CALLBACK_URL,
    STATUS_CALLBACK_URL
)
from app.core.call_state import save_call_sid, get_call_sid, clear_call_sid
import asyncio
import logging
from typing import Optional, Dict

# Configure logging
logger = logging.getLogger(__name__)

# Initialize Twilio client with error handling
def get_twilio_client():
    """Get or create Twilio client with proper error handling"""
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        error_msg = "Twilio credentials not configured. Please check your .env file."
        logger.error(f"❌ {error_msg}")
        logger.error(f"   TWILIO_ACCOUNT_SID: {'SET' if TWILIO_ACCOUNT_SID else 'NOT SET'}")
        logger.error(f"   TWILIO_AUTH_TOKEN: {'SET' if TWILIO_AUTH_TOKEN else 'NOT SET'}")
        raise ValueError(error_msg)

    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        logger.info(f"✅ Twilio client initialized with account: {TWILIO_ACCOUNT_SID[:15]}...")
        return client
    except Exception as e:
        logger.error(f"❌ Failed to initialize Twilio client: {e}")
        raise

# Initialize client at module level, but with better error handling
try:
    client = get_twilio_client()
except Exception as e:
    logger.warning(f"⚠️ Twilio client initialization deferred due to: {e}")
    client = None


async def make_outbound_call(
    phone_number: str,
    webhook_url: str = None,
    record: bool = False,
    recording_channels: str = 'dual'
) -> str:
    """
    Trigger outbound Twilio call that connects to OpenAI realtime stream.

    Args:
        phone_number: The phone number to call
        webhook_url: Optional webhook URL (defaults to WEBHOOK_URL from config)
        record: Whether to record the call (default: False)
        recording_channels: 'mono' or 'dual' for separate channels (default: 'dual')

    Returns:
        Call SID

    Raises:
        Exception if call fails to initiate
    """
    # Validate inputs
    if not phone_number:
        logger.error("❌ Phone number is required")
        raise ValueError("Phone number is required")

    # Use provided webhook_url, or fall back to environment variable
    ws_url = webhook_url or WEBHOOK_URL

    if not ws_url:
        logger.error("❌ No webhook URL configured")
        raise ValueError("No webhook URL provided. Set WEBHOOK_URL in .env or pass webhook_url parameter")

    # Validate webhook URL format
    if not ws_url.startswith('wss://') and not ws_url.startswith('ws://'):
        logger.warning(f"⚠️  Webhook URL should start with wss:// or ws://: {ws_url}")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""

    logger.info(f"📞 Initiating outbound call")
    logger.info(f"   From: {PHONE_NUMBER_FROM}")
    logger.info(f"   To: {phone_number}")
    logger.info(f"   Webhook: {ws_url}")

    print(f"🔗 Using webhook URL: {ws_url}")
    print(f"📞 Calling: {phone_number}")
    print(f"📱 From: {PHONE_NUMBER_FROM}")

    try:
        # Ensure client is initialized
        global client
        if client is None:
            client = get_twilio_client()

        # Build call parameters
        call_params = {
            'from_': PHONE_NUMBER_FROM,
            'to': phone_number,
            'twiml': twiml.strip(),
            'timeout': 60  # Timeout after 60 seconds if not answered
        }

        # Add status callback if configured
        if STATUS_CALLBACK_URL:
            call_params['status_callback'] = STATUS_CALLBACK_URL
            call_params['status_callback_event'] = ['initiated', 'ringing', 'answered', 'completed']
            call_params['status_callback_method'] = 'POST'
            logger.info(f"📊 Status callback enabled: {STATUS_CALLBACK_URL}")
        else:
            logger.warning("⚠️ STATUS_CALLBACK_URL not configured - call status updates will not be received")

        # Add recording parameters if enabled
        if record:
            call_params['record'] = True
            call_params['recording_channels'] = recording_channels
            call_params['recording_status_callback_event'] = ['completed']

            # Add recording callback URL if configured
            if RECORDING_CALLBACK_URL:
                call_params['recording_status_callback'] = RECORDING_CALLBACK_URL
                logger.info(f"📹 Call recording enabled ({recording_channels} channel)")
                logger.info(f"   Callback URL: {RECORDING_CALLBACK_URL}")
            else:
                logger.warning("⚠️ Recording enabled but no callback URL configured")
                logger.info(f"📹 Call recording enabled ({recording_channels} channel)")

        # Run Twilio call in thread pool since it's blocking
        loop = asyncio.get_event_loop()
        call = await loop.run_in_executor(
            None,
            lambda: client.calls.create(**call_params)
        )

        save_call_sid(call.sid)

        logger.info(f"✅ Call initiated successfully")
        logger.info(f"   SID: {call.sid}")
        logger.info(f"   Status: {call.status}")
        logger.info(f"   Direction: {call.direction}")

        print(f"✅ Call initiated successfully")
        print(f"   SID: {call.sid}")
        print(f"   From: {PHONE_NUMBER_FROM}")
        print(f"   To: {phone_number}")
        print(f"   Status: {call.status}")

        return call.sid

    except TwilioRestException as e:
        logger.error(f"❌ Twilio API error: {e.msg}")
        logger.error(f"   Error code: {e.code}")
        logger.error(f"   Status: {e.status}")
        logger.error(f"   More info: {e.more_info if hasattr(e, 'more_info') else 'N/A'}")

        print(f"❌ Twilio API error: {e.msg}")
        print(f"   Error code: {e.code}")
        print(f"   Status: {e.status}")

        # Provide more helpful error messages
        if e.code == 21201:
            raise Exception(f"Invalid 'To' phone number: {phone_number}")
        elif e.code == 21212:
            raise Exception(f"Invalid 'From' phone number: {PHONE_NUMBER_FROM}")
        elif e.code == 21608:
            raise Exception(f"Twilio account not authorized to call this number")
        else:
            raise Exception(f"Twilio error ({e.code}): {e.msg}")

    except ValueError as e:
        logger.error(f"❌ Validation error: {e}")
        raise

    except Exception as e:
        logger.error(f"❌ Unexpected error making call: {e}", exc_info=True)
        print(f"❌ Unexpected error making call: {e}")
        raise


async def end_twilio_call(call_sid: str = None) -> bool:
    """
    End a Twilio call gracefully.

    Args:
        call_sid: Optional specific call SID to end. If None, uses current active call.

    Returns:
        True if call was ended successfully, False otherwise
    """
    if not call_sid:
        call_sid = get_call_sid()

    if not call_sid:
        print("⚠️ end_twilio_call: no call_sid available")
        return False

    print(f"☎️ Attempting to end Twilio call: {call_sid}")

    try:
        # Ensure client is initialized
        global client
        if client is None:
            client = get_twilio_client()

        # Run Twilio call update in thread pool
        loop = asyncio.get_event_loop()
        call = await loop.run_in_executor(
            None,
            lambda: client.calls(call_sid).update(status="completed")
        )

        print(f"✅ Twilio call ended successfully")
        print(f"   SID: {call.sid}")
        print(f"   Final status: {call.status}")

        return True

    except TwilioRestException as e:
        # Call might already be ended
        if e.code == 20404:
            print(f"⚠️ Call {call_sid} not found (may already be ended)")
        else:
            print(f"❌ Twilio error ending call: {e.msg} (code: {e.code})")
        return False

    except Exception as e:
        print(f"❌ Unexpected error ending call {call_sid}: {e}")
        return False

    finally:
        clear_call_sid()


async def get_call_status(call_sid: str) -> dict:
    """
    Fetch the current status of a Twilio call.

    Args:
        call_sid: The call SID to check

    Returns:
        Dictionary with call status information
    """
    try:
        # Ensure client is initialized
        global client
        if client is None:
            client = get_twilio_client()

        loop = asyncio.get_event_loop()
        call = await loop.run_in_executor(
            None,
            lambda: client.calls(call_sid).fetch()
        )

        return {
            "sid": call.sid,
            "status": call.status,
            "from_number": call.from_formatted if hasattr(call, 'from_formatted') else str(call.from_),
            "to_number": call.to_formatted if hasattr(call, 'to_formatted') else str(call.to),
            "duration": call.duration,
            "start_time": call.start_time.isoformat() if call.start_time else None,
            "end_time": call.end_time.isoformat() if call.end_time else None,
            "price": call.price,
            "direction": call.direction
        }

    except TwilioRestException as e:
        print(f"❌ Error fetching call status: {e.msg}")
        return {"error": e.msg, "code": e.code}
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return {"error": str(e)}


async def validate_phone_number(phone_number: str) -> bool:
    """
    Validate a phone number using Twilio Lookup API.

    Args:
        phone_number: Phone number to validate

    Returns:
        True if valid, False otherwise
    """
    try:
        # Ensure client is initialized
        global client
        if client is None:
            client = get_twilio_client()

        loop = asyncio.get_event_loop()
        number = await loop.run_in_executor(
            None,
            lambda: client.lookups.v1.phone_numbers(phone_number).fetch()
        )

        print(f"✅ Phone number validated: {number.phone_number}")
        return True

    except TwilioRestException:
        print(f"❌ Invalid phone number: {phone_number}")
        return False
    except Exception as e:
        print(f"⚠️ Error validating phone number: {e}")
        return False


# ---------------------------- SYNC WRAPPER (Used by Celery) ---------------------------- #
def make_outbound_call_sync(
    phone_number: str,
    webhook_url: str = None,
    record: bool = False,
    recording_channels: str = 'dual'
) -> str:
    """
    Synchronous wrapper for make_outbound_call - for use in Celery tasks.

    Args:
        phone_number: The phone number to call
        webhook_url: Optional webhook URL (defaults to WEBHOOK_URL from config)
        record: Whether to record the call (default: False)
        recording_channels: 'mono' or 'dual' for separate channels (default: 'dual')

    Returns:
        Call SID

    Raises:
        Exception if call fails to initiate
    """
    # Validate inputs
    if not phone_number:
        logger.error("❌ Phone number is required")
        raise ValueError("Phone number is required")

    # Use provided webhook_url, or fall back to environment variable
    ws_url = webhook_url or WEBHOOK_URL

    if not ws_url:
        logger.error("❌ No webhook URL configured")
        raise ValueError("No webhook URL provided. Set WEBHOOK_URL in .env or pass webhook_url parameter")

    # Validate webhook URL format
    if not ws_url.startswith('wss://') and not ws_url.startswith('ws://'):
        logger.warning(f"⚠️  Webhook URL should start with wss:// or ws://: {ws_url}")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""

    logger.info(f"📞 Initiating outbound call (sync)")
    logger.info(f"   From: {PHONE_NUMBER_FROM}")
    logger.info(f"   To: {phone_number}")
    logger.info(f"   Webhook: {ws_url}")

    print(f"🔗 Using webhook URL: {ws_url}")
    print(f"📞 Calling: {phone_number}")
    print(f"📱 From: {PHONE_NUMBER_FROM}")

    try:
        # Ensure client is initialized
        global client
        if client is None:
            client = get_twilio_client()

        # Build call parameters
        call_params = {
            'from_': PHONE_NUMBER_FROM,
            'to': phone_number,
            'twiml': twiml.strip(),
            'timeout': 60  # Timeout after 60 seconds if not answered
        }

        # Add status callback if configured
        if STATUS_CALLBACK_URL:
            call_params['status_callback'] = STATUS_CALLBACK_URL
            call_params['status_callback_event'] = ['initiated', 'ringing', 'answered', 'completed']
            call_params['status_callback_method'] = 'POST'
            logger.info(f"📊 Status callback enabled: {STATUS_CALLBACK_URL}")
        else:
            logger.warning("⚠️ STATUS_CALLBACK_URL not configured - call status updates will not be received")

        # Add recording parameters if enabled
        if record:
            call_params['record'] = True
            call_params['recording_channels'] = recording_channels
            call_params['recording_status_callback_event'] = ['completed']

            # Add recording callback URL if configured
            if RECORDING_CALLBACK_URL:
                call_params['recording_status_callback'] = RECORDING_CALLBACK_URL
                logger.info(f"📹 Call recording enabled ({recording_channels} channel)")
                logger.info(f"   Callback URL: {RECORDING_CALLBACK_URL}")
            else:
                logger.warning("⚠️ Recording enabled but no callback URL configured")
                logger.info(f"📹 Call recording enabled ({recording_channels} channel)")

        # Direct synchronous call (no async/await)
        call = client.calls.create(**call_params)

        save_call_sid(call.sid)

        logger.info(f"✅ Call initiated successfully (sync)")
        logger.info(f"   SID: {call.sid}")
        logger.info(f"   Status: {call.status}")
        logger.info(f"   Direction: {call.direction}")

        print(f"✅ [SYNC] Call initiated successfully")
        print(f"   SID: {call.sid}")
        print(f"   From: {PHONE_NUMBER_FROM}")
        print(f"   To: {phone_number}")
        print(f"   Status: {call.status}")

        return call.sid

    except TwilioRestException as e:
        logger.error(f"❌ Twilio API error: {e.msg}")
        logger.error(f"   Error code: {e.code}")
        logger.error(f"   Status: {e.status}")

        print(f"❌ Twilio API error: {e.msg}")
        print(f"   Error code: {e.code}")
        print(f"   Status: {e.status}")

        # Provide more helpful error messages
        if e.code == 21201:
            raise Exception(f"Invalid 'To' phone number: {phone_number}")
        elif e.code == 21212:
            raise Exception(f"Invalid 'From' phone number: {PHONE_NUMBER_FROM}")
        elif e.code == 21608:
            raise Exception(f"Twilio account not authorized to call this number")
        else:
            raise Exception(f"Twilio error ({e.code}): {e.msg}")

    except ValueError as e:
        logger.error(f"❌ Validation error: {e}")
        raise

    except Exception as e:
        logger.error(f"❌ Unexpected error making call: {e}", exc_info=True)
        print(f"❌ Unexpected error making call: {e}")
        raise