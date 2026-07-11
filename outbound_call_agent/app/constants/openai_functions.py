"""
OpenAI function tools for call handling and lead management
"""

CALL_END_TOOL = {
    "type": "function",
    "name": "end_call",
    "description": "Ends the active Twilio call immediately. Use this when the user clearly wants to end the conversation, says goodbye, expresses disinterest, or the call flow is complete.",
    "parameters": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "description": "Brief reason for ending the call (e.g., 'user_declined', 'call_completed', 'user_goodbye')"
            }
        },
        "required": ["reason"]
    }
}

SAVE_CUSTOMER_INFO_TOOL = {
    "type": "function",
    "name": "save_customer_info",
    "description": "Save customer contact information collected during the call. Use this when customer provides their name, address, postcode, phone, or email.",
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

SAVE_ELIGIBILITY_TOOL = {
    "type": "function",
    "name": "save_eligibility",
    "description": "Save eligibility information collected from the customer. Use this after asking eligibility questions.",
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

SAVE_SURVEY_INFO_TOOL = {
    "type": "function",
    "name": "save_survey_info",
    "description": "Save survey booking information when customer agrees to a survey.",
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
                "description": "Whether customer gave consent to store data"
            }
        },
        "required": []
    }
}

# List of all tools to register with OpenAI
ALL_TOOLS = [
    CALL_END_TOOL,
    SAVE_CUSTOMER_INFO_TOOL,
    SAVE_ELIGIBILITY_TOOL,
    SAVE_SURVEY_INFO_TOOL
]