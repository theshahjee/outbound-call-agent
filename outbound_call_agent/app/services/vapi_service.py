"""
Vapi Service for managing AI phone calls with Vapi API
Handles call initiation, assistant management, and webhook integration
"""
import aiohttp
import logging
from typing import Optional, Dict, Any, List
from app.core.config import VAPI_API_KEY, VAPI_ASSISTANT_ID, VAPI_PHONE_NUMBER_ID, DOMAIN
from app.core.vapi_config import get_vapi_assistant_config
from app.constants.vapi_functions import VAPI_FUNCTIONS, get_vapi_server_config

logger = logging.getLogger(__name__)


class VapiService:
    """Service for interacting with Vapi API"""

    BASE_URL = "https://api.vapi.ai"

    def __init__(self, api_key: str = None):
        self.api_key = api_key or VAPI_API_KEY
        if not self.api_key:
            raise ValueError("Vapi API key is required")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    async def create_assistant(
        self,
        name: str = "Acme Energy",
        system_prompt: str = None,
        functions: List[Dict] = None
    ) -> Optional[Dict]:
        """
        Create a new Vapi assistant with custom configuration.

        Args:
            name: Assistant name
            system_prompt: Custom system prompt
            functions: List of function definitions

        Returns:
            dict: Created assistant data including ID
        """
        try:
            # Get base configuration
            config = get_vapi_assistant_config(system_prompt)
            config["name"] = name

            # Add functions if provided
            if functions:
                config["model"]["functions"] = functions

            # Add server URL for function calling
            if DOMAIN:
                server_config = get_vapi_server_config(DOMAIN)
                config["serverUrl"] = server_config["url"]

            url = f"{self.BASE_URL}/assistant"

            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=self.headers, json=config) as response:
                    if response.status in [200, 201]:
                        data = await response.json()
                        logger.info(f"Created Vapi assistant: {data.get('id')}")
                        print(f"✅ Created Vapi assistant: {data.get('id')}")
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to create assistant: {response.status} - {error_text}")
                        print(f"❌ Failed to create assistant: {response.status} - {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error creating Vapi assistant: {e}")
            print(f"❌ Error creating Vapi assistant: {e}")
            return None

    async def update_assistant(
        self,
        assistant_id: str,
        system_prompt: str = None,
        functions: List[Dict] = None
    ) -> Optional[Dict]:
        """
        Update an existing Vapi assistant.

        Args:
            assistant_id: ID of assistant to update
            system_prompt: Custom system prompt
            functions: List of function definitions

        Returns:
            dict: Updated assistant data
        """
        try:
            config = {}

            if system_prompt:
                config["model"] = {
                    "messages": [
                        {
                            "role": "system",
                            "content": system_prompt
                        }
                    ]
                }

            if functions:
                if "model" not in config:
                    config["model"] = {}
                config["model"]["functions"] = functions

            # Add server URL for function calling
            if DOMAIN:
                server_config = get_vapi_server_config(DOMAIN)
                config["serverUrl"] = server_config["url"]

            url = f"{self.BASE_URL}/assistant/{assistant_id}"

            async with aiohttp.ClientSession() as session:
                async with session.patch(url, headers=self.headers, json=config) as response:
                    if response.status == 200:
                        data = await response.json()
                        logger.info(f"Updated Vapi assistant: {assistant_id}")
                        print(f"✅ Updated Vapi assistant: {assistant_id}")
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to update assistant: {response.status} - {error_text}")
                        print(f"❌ Failed to update assistant: {response.status} - {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error updating Vapi assistant: {e}")
            print(f"❌ Error updating Vapi assistant: {e}")
            return None

    async def get_assistant(self, assistant_id: str) -> Optional[Dict]:
        """
        Get assistant details by ID.

        Args:
            assistant_id: Assistant ID

        Returns:
            dict: Assistant data
        """
        try:
            url = f"{self.BASE_URL}/assistant/{assistant_id}"

            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to get assistant: {response.status} - {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error getting Vapi assistant: {e}")
            return None

    async def make_phone_call(
        self,
        phone_number: str,
        assistant_id: str = None,
        customer_name: str = "Unknown",
        metadata: Dict[str, Any] = None
    ) -> Optional[Dict]:
        """
        Initiate an outbound phone call using Vapi.

        Args:
            phone_number: Customer phone number to call
            assistant_id: Vapi assistant ID to use (defaults to configured ID)
            customer_name: Customer name for logging
            metadata: Additional metadata to attach to the call

        Returns:
            dict: Call data including call ID
        """
        try:
            assistant_id = assistant_id or VAPI_ASSISTANT_ID
            if not assistant_id:
                raise ValueError("Assistant ID is required")

            # Prepare call payload
            payload = {
                "assistantId": assistant_id,
                "customer": {
                    "number": phone_number
                }
            }

            # Add phone number if configured
            if VAPI_PHONE_NUMBER_ID:
                payload["phoneNumberId"] = VAPI_PHONE_NUMBER_ID

            # Add metadata if provided
            if metadata:
                payload["metadata"] = metadata

            url = f"{self.BASE_URL}/call/phone"

            logger.info(f"Initiating Vapi call to {phone_number} for {customer_name}")
            print(f"📞 Initiating Vapi call to {phone_number} for {customer_name}")
            print(f"   Assistant ID: {assistant_id}")
            print(f"   Metadata: {metadata}")

            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=self.headers, json=payload) as response:
                    if response.status in [200, 201]:
                        data = await response.json()
                        call_id = data.get("id")
                        logger.info(f"Vapi call initiated successfully: {call_id}")
                        print(f"✅ Vapi call initiated: {call_id}")
                        print(f"   Phone: {phone_number}")
                        print(f"   Status: {data.get('status')}")
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to initiate call: {response.status} - {error_text}")
                        print(f"❌ Failed to initiate Vapi call: {response.status}")
                        print(f"   Error: {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error making Vapi call to {phone_number}: {e}")
            print(f"❌ Error making Vapi call: {e}")
            return None

    async def get_call(self, call_id: str) -> Optional[Dict]:
        """
        Get call details by ID.

        Args:
            call_id: Vapi call ID

        Returns:
            dict: Call data including status, transcript, etc.
        """
        try:
            url = f"{self.BASE_URL}/call/{call_id}"

            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to get call: {response.status} - {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error getting Vapi call: {e}")
            return None

    async def list_calls(self, limit: int = 100) -> List[Dict]:
        """
        List recent calls.

        Args:
            limit: Maximum number of calls to return

        Returns:
            list: List of call data
        """
        try:
            url = f"{self.BASE_URL}/call"
            params = {"limit": limit}

            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to list calls: {response.status} - {error_text}")
                        return []

        except Exception as e:
            logger.error(f"Error listing Vapi calls: {e}")
            return []

    async def end_call(self, call_id: str) -> bool:
        """
        End an active call.

        Args:
            call_id: Vapi call ID

        Returns:
            bool: True if successful
        """
        try:
            url = f"{self.BASE_URL}/call/{call_id}"

            async with aiohttp.ClientSession() as session:
                async with session.delete(url, headers=self.headers) as response:
                    if response.status == 200:
                        logger.info(f"Ended Vapi call: {call_id}")
                        print(f"✅ Ended Vapi call: {call_id}")
                        return True
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to end call: {response.status} - {error_text}")
                        return False

        except Exception as e:
            logger.error(f"Error ending Vapi call: {e}")
            return False


# Create singleton instance
vapi_service = VapiService() if VAPI_API_KEY else None

if vapi_service:
    logger.info("✅ Vapi service initialized")
else:
    logger.warning("⚠️ Vapi service not initialized (missing API key)")