"""
Vapi API routes for call management and function calling webhooks
Handles Vapi phone calls, webhooks, and function execution
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Body
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.vapi_service import vapi_service
from app.services.lead_service import LeadService
from app.database.models.base import get_db
from app.constants.vapi_functions import VAPI_FUNCTIONS
from app.core.vapi_config import VAPI_SYSTEM_PROMPT, get_vapi_assistant_config
from app.core.prompt import build_customer_prompt
from typing import Dict, Any
import logging
import json

router = APIRouter(prefix="/vapi", tags=["Vapi"])
logger = logging.getLogger(__name__)


@router.post("/start-call")
async def start_vapi_call(
    customer_name: str,
    phone: str,
    address: str = None,
    boiler_age: str = None,
    benefits: str = None,
    insulation: str = None,
    property_type: str = None,
    homeowner_status: str = None,
    db: AsyncSession = Depends(get_db)
):
    """
    Start an outbound call using Vapi with customer context.

    This endpoint initiates a phone call using Vapi's AI assistant.
    The assistant will use ElevenLabs voice and GPT-4 for conversation.
    """
    try:
        if not vapi_service:
            raise HTTPException(
                status_code=503,
                detail="Vapi service not configured. Please set VAPI_API_KEY in environment variables."
            )

        logger.info(f"📞 Starting Vapi call for {customer_name} at {phone}")

        # Build customer context prompt
        customer_context = build_customer_prompt(
            customer_name=customer_name,
            phone=phone,
            address=address or "Not provided",
            boiler_age=boiler_age,
            benefits=benefits,
            insulation=insulation,
            property_type=property_type,
            homeowner_status=homeowner_status
        )

        # Combine system prompt with customer context
        full_prompt = f"{VAPI_SYSTEM_PROMPT}\n\n{customer_context}"

        # Create metadata for this call
        metadata = {
            "customer_name": customer_name,
            "phone": phone,
            "address": address,
            "boiler_age": boiler_age,
            "benefits": benefits,
            "insulation": insulation,
            "property_type": property_type,
            "homeowner_status": homeowner_status
        }

        # Initiate the call through Vapi
        call_data = await vapi_service.make_phone_call(
            phone_number=phone,
            customer_name=customer_name,
            metadata=metadata
        )

        if not call_data:
            raise HTTPException(
                status_code=500,
                detail="Failed to initiate call with Vapi"
            )

        call_id = call_data.get("id")

        # Create lead record in database
        lead_service = LeadService(db)
        await lead_service.create_lead(call_id)
        await lead_service.update_call_status(
            call_id,
            status='initiated',
            reason=f'Vapi outbound call initiated to {phone} for {customer_name}'
        )

        # Save customer info if provided
        if customer_name or phone or address:
            await lead_service.save_customer_info(
                call_id,
                full_name=customer_name,
                phone=phone,
                address=address
            )

        logger.info(f"✅ Vapi call initiated successfully: {call_id}")

        return {
            "status": "success",
            "message": "Call initiated via Vapi",
            "call_id": call_id,
            "phone": phone,
            "customer_name": customer_name,
            "vapi_data": call_data
        }

    except Exception as e:
        logger.error(f"❌ Error starting Vapi call: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start call: {str(e)}")


@router.post("/function-call")
async def handle_function_call(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Webhook endpoint for Vapi function calling.

    Vapi will POST to this endpoint when the assistant needs to execute a function.
    This handles all database operations for lead management.

    Expected payload from Vapi:
    {
        "message": {
            "type": "function-call",
            "functionCall": {
                "name": "function_name",
                "parameters": {...}
            },
            "call": {
                "id": "call_id",
                ...
            }
        }
    }
    """
    try:
        # Parse the incoming webhook payload
        payload = await request.json()
        logger.info(f"📥 Received Vapi function call webhook")
        logger.debug(f"Payload: {json.dumps(payload, indent=2)}")

        # Extract function call details
        message = payload.get("message", {})
        function_call = message.get("functionCall", {})
        call_info = message.get("call", {})

        function_name = function_call.get("name")
        parameters = function_call.get("parameters", {})
        call_id = call_info.get("id")

        if not function_name or not call_id:
            logger.error("❌ Missing function_name or call_id in webhook payload")
            return {
                "error": "Missing required fields",
                "result": {"status": "error", "message": "Invalid webhook payload"}
            }

        logger.info(f"🔧 Executing function: {function_name} for call {call_id}")
        logger.info(f"   Parameters: {parameters}")

        # Initialize lead service
        lead_service = LeadService(db)

        # Ensure lead exists
        lead = await lead_service.get_lead_by_call_sid(call_id)
        if not lead:
            logger.warning(f"⚠️ Lead not found for call {call_id}, creating new one")
            await lead_service.create_lead(call_id)

        # Execute the appropriate function
        result = {"status": "success"}

        if function_name == "save_customer_info":
            # Save customer contact information
            await lead_service.save_customer_info(
                call_id,
                full_name=parameters.get("full_name"),
                phone=parameters.get("phone"),
                address=parameters.get("address"),
                postcode=parameters.get("postcode"),
                email=parameters.get("email")
            )
            result["message"] = "Customer information saved successfully"
            logger.info(f"💾 Saved customer info for {call_id}")

        elif function_name == "save_eligibility":
            # Save eligibility information
            await lead_service.save_eligibility_data(
                call_id,
                has_benefits=parameters.get("has_benefits"),
                boiler_age_over_10=parameters.get("boiler_age_over_10"),
                has_insulation=parameters.get("has_insulation"),
                property_type=parameters.get("property_type"),
                property_subtype=parameters.get("property_subtype"),
                homeowner_status=parameters.get("homeowner_status"),
                landlord_type=parameters.get("landlord_type")
            )
            result["message"] = "Eligibility information saved successfully"
            logger.info(f"✅ Saved eligibility data for {call_id}")

        elif function_name == "save_survey_info":
            # Save survey booking information
            await lead_service.save_survey_info(
                call_id,
                wants_survey=parameters.get("wants_survey"),
                preferred_date=parameters.get("preferred_date"),
                consent_given=parameters.get("consent_given")
            )
            result["message"] = "Survey information saved successfully"
            logger.info(f"📅 Saved survey info for {call_id}")

        elif function_name == "end_call":
            # Handle call ending
            reason = parameters.get("reason", "unknown")
            logger.info(f"☎️ Ending call {call_id}. Reason: {reason}")

            # Update call status based on reason
            status_map = {
                'completed': 'completed',
                'call_completed': 'completed',
                'user_declined': 'declined',
                'not_interested': 'declined',
                'not_eligible': 'completed',
                'user_goodbye': 'completed'
            }
            call_status = status_map.get(reason, 'completed')

            await lead_service.update_call_status(
                call_id,
                status=call_status,
                reason=f'Call ended - {reason}'
            )

            # Finalize the lead
            await lead_service.finalize_lead(call_id, reason)

            result["status"] = "call_ending"
            result["reason"] = reason
            result["message"] = "Call will end after goodbye message"

            # Note: Vapi will handle actually ending the call
            # We just need to return success

        else:
            logger.error(f"❌ Unknown function: {function_name}")
            result = {
                "status": "error",
                "message": f"Unknown function: {function_name}"
            }

        logger.info(f"✅ Function {function_name} executed successfully")

        # Return result in Vapi's expected format
        return {
            "result": result
        }

    except Exception as e:
        logger.error(f"❌ Error handling Vapi function call: {e}", exc_info=True)
        return {
            "error": str(e),
            "result": {
                "status": "error",
                "message": f"Function execution failed: {str(e)}"
            }
        }


@router.post("/webhook")
async def vapi_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    General webhook endpoint for Vapi events.

    Handles various Vapi webhook events like:
    - call-started
    - call-ended
    - transcript
    - etc.
    """
    try:
        payload = await request.json()
        event_type = payload.get("message", {}).get("type")

        logger.info(f"📨 Received Vapi webhook: {event_type}")
        logger.debug(f"Payload: {json.dumps(payload, indent=2)}")

        message = payload.get("message", {})
        call_info = message.get("call", {})
        call_id = call_info.get("id")

        if not call_id:
            return {"status": "ok", "message": "No call ID in webhook"}

        lead_service = LeadService(db)

        # Handle different event types
        if event_type == "status-update":
            status = message.get("status")
            logger.info(f"📞 Call status update: {call_id} -> {status}")

            status_map = {
                "queued": "initiated",
                "ringing": "ringing",
                "in-progress": "in_progress",
                "forwarding": "in_progress",
                "ended": "completed"
            }

            mapped_status = status_map.get(status, status)
            await lead_service.update_call_status(
                call_id,
                status=mapped_status,
                reason=f"Vapi status: {status}"
            )

        elif event_type == "transcript":
            # Log transcript if needed
            transcript_text = message.get("transcript", {}).get("text", "")
            role = message.get("transcript", {}).get("role", "")
            logger.info(f"💬 Transcript [{role}]: {transcript_text[:100]}")

        elif event_type == "end-of-call-report":
            # Process end of call report
            logger.info(f"📊 End of call report received for {call_id}")

            # Extract useful metrics
            duration = message.get("duration")
            cost = message.get("cost")

            if duration:
                await lead_service.update_lead(call_id, {
                    "call_duration": int(duration)
                })

        return {"status": "ok", "message": f"Processed {event_type}"}

    except Exception as e:
        logger.error(f"❌ Error processing Vapi webhook: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


@router.get("/call/{call_id}")
async def get_vapi_call(call_id: str):
    """Get details of a Vapi call"""
    try:
        if not vapi_service:
            raise HTTPException(status_code=503, detail="Vapi service not configured")

        call_data = await vapi_service.get_call(call_id)

        if not call_data:
            raise HTTPException(status_code=404, detail="Call not found")

        return {
            "status": "success",
            "call": call_data
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Vapi call: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/assistant")
async def get_assistant_info():
    """Get information about the configured Vapi assistant"""
    try:
        if not vapi_service:
            raise HTTPException(status_code=503, detail="Vapi service not configured")

        from app.core.config import VAPI_ASSISTANT_ID

        if not VAPI_ASSISTANT_ID:
            return {
                "status": "not_configured",
                "message": "No assistant ID configured"
            }

        assistant_data = await vapi_service.get_assistant(VAPI_ASSISTANT_ID)

        if not assistant_data:
            raise HTTPException(status_code=404, detail="Assistant not found")

        return {
            "status": "success",
            "assistant": assistant_data
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting assistant info: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/functions")
async def get_available_functions():
    """Get list of available functions for the Vapi assistant"""
    return {
        "status": "success",
        "functions": VAPI_FUNCTIONS,
        "count": len(VAPI_FUNCTIONS)
    }


@router.get("/health")
async def vapi_health_check():
    """Health check for Vapi integration"""
    from app.core.config import VAPI_API_KEY, VAPI_ASSISTANT_ID

    return {
        "status": "healthy" if vapi_service else "not_configured",
        "vapi_configured": bool(VAPI_API_KEY),
        "assistant_id": VAPI_ASSISTANT_ID,
        "functions_count": len(VAPI_FUNCTIONS)
    }
