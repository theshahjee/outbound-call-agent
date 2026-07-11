"""
Vapi function tools for call handling and lead management
These functions are compatible with Vapi's function calling format
"""

# Vapi uses a slightly different format than OpenAI but supports similar function calling
# Vapi functions follow OpenAPI 3.0 specification for tool definitions

VAPI_END_CALL_FUNCTION = {
    "name": "end_call",
    "description": "Ends the active call immediately. Use this when the user clearly wants to end the conversation, says goodbye, expresses disinterest, or the call flow is complete.",
    "parameters": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "description": "Brief reason for ending the call (e.g., 'user_declined', 'call_completed', 'user_goodbye', 'not_interested', 'not_eligible')"
            }
        },
        "required": ["reason"]
    }
}

VAPI_SAVE_CUSTOMER_INFO_FUNCTION = {
    "name": "save_customer_info",
    "description": "Save customer contact information collected during the call. Use this immediately when customer provides their name, address, postcode, phone, or email. Call this function after each piece of information is collected.",
    "parameters": {
        "type": "object",
        "properties": {
            "full_name": {
                "type": "string",
                "description": "Customer's full name"
            },
            "phone": {
                "type": "string",
                "description": "Customer's phone number"
            },
            "address": {
                "type": "string",
                "description": "Customer's full address"
            },
            "postcode": {
                "type": "string",
                "description": "Customer's postcode"
            },
            "email": {
                "type": "string",
                "description": "Customer's email address (optional)"
            }
        },
        "required": []
    }
}

VAPI_SAVE_ELIGIBILITY_FUNCTION = {
    "name": "save_eligibility",
    "description": "Save eligibility information collected from the customer. Use this immediately after asking each eligibility question and receiving an answer. You can call this function multiple times to update different fields.",
    "parameters": {
        "type": "object",
        "properties": {
            "has_benefits": {
                "type": "boolean",
                "description": "Whether customer receives benefits like Universal Credit or Pension Credit"
            },
            "boiler_age_over_10": {
                "type": "boolean",
                "description": "Whether customer's boiler is older than 10 years"
            },
            "has_insulation": {
                "type": "boolean",
                "description": "Whether customer has loft or cavity wall insulation"
            },
            "property_type": {
                "type": "string",
                "enum": ["house", "flat"],
                "description": "Type of property"
            },
            "property_subtype": {
                "type": "string",
                "enum": ["detached", "semi-detached", "terraced", "apartment"],
                "description": "Subtype of property (for houses: detached/semi/terraced)"
            },
            "homeowner_status": {
                "type": "string",
                "enum": ["owner", "renter"],
                "description": "Whether customer is homeowner or renter"
            },
            "landlord_type": {
                "type": "string",
                "enum": ["private", "council"],
                "description": "If renter, type of landlord"
            }
        },
        "required": []
    }
}

VAPI_SAVE_SURVEY_INFO_FUNCTION = {
    "name": "save_survey_info",
    "description": "Save survey booking information when customer agrees to a survey or provides survey preferences.",
    "parameters": {
        "type": "object",
        "properties": {
            "wants_survey": {
                "type": "boolean",
                "description": "Whether customer wants to book a survey"
            },
            "preferred_date": {
                "type": "string",
                "description": "Customer's preferred date/time for survey"
            },
            "consent_given": {
                "type": "boolean",
                "description": "Whether customer gave consent to store data and be contacted"
            }
        },
        "required": []
    }
}

# List of all Vapi functions
VAPI_FUNCTIONS = [
    VAPI_END_CALL_FUNCTION,
    VAPI_SAVE_CUSTOMER_INFO_FUNCTION,
    VAPI_SAVE_ELIGIBILITY_FUNCTION,
    VAPI_SAVE_SURVEY_INFO_FUNCTION
]

# Server configuration for Vapi to call our webhook
def get_vapi_server_config(server_url: str):
    """
    Get Vapi server configuration for function calling webhook.

    Args:
        server_url: Base URL of your server (e.g., https://yourdomain.com)

    Returns:
        dict: Vapi server configuration
    """
    return {
        "url": f"{server_url}/vapi/function-call",
        "timeoutSeconds": 20,
        "secret": None  # Optional: add a secret for webhook verification
    }