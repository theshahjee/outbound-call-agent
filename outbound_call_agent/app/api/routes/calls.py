from fastapi import APIRouter, WebSocket, HTTPException, WebSocketDisconnect, Form, Depends
from sqlalchemy.orm import Session
from app.services.twilio_service import make_outbound_call
from app.services.openai_realtime import start_openai_stream
from app.services.lead_service import LeadService
from app.services.recording_service import get_recording_service
from app.core.prompt import build_customer_prompt
from app.core.call_state import save_call_metadata, get_call_metadata, clear_call_metadata
from app.database.models.base import get_db, init_db
from datetime import datetime, timedelta
import asyncio
import json
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
import traceback

router = APIRouter(prefix="/calls", tags=["Calls"])

# Temporary storage with TTL cleanup
customer_data = {}
METADATA_TTL = timedelta(hours=1)


async def cleanup_expired_metadata():
    """Background task to clean up expired metadata."""
    while True:
        await asyncio.sleep(300)  # Run every 5 minutes
        now = datetime.now()
        expired = [
            sid for sid, data in customer_data.items()
            if now - data.get("created_at", now) > METADATA_TTL
        ]
        for sid in expired:
            customer_data.pop(sid, None)
            print(f"🗑️ Cleaned up expired metadata for {sid}")


@router.on_event("startup")
async def start_cleanup_task():
    """Start background cleanup task and initialize database."""
    await init_db()  # Initialize database tables
    asyncio.create_task(cleanup_expired_metadata())


@router.post("/start")
async def start_call(
        customer_name: str,
        phone: str,
        address: str,
        boiler_age: str = None,
        benefits: str = None,
        insulation: str = None,
        property_type: str = None,
        homeowner_status: str = None,
        db: AsyncSession = Depends(get_db)
):
    """Start a realtime AI outbound call with customer context."""
    sid = None  # Initialize sid to track it in error handling
    try:
        # Build customer prompt
        prompt = build_customer_prompt(
            customer_name=customer_name,
            phone=phone,
            address=address,
            boiler_age=boiler_age,
            benefits=benefits,
            insulation=insulation,
            property_type=property_type,
            homeowner_status=homeowner_status
        )

        print("📜 Initiating call with customer prompt")

        # Make outbound call with recording enabled
        sid = await make_outbound_call(phone, record=True, recording_channels='dual')

        # Create lead and log initial status
        lead_service = LeadService(db)
        await lead_service.create_lead(sid)
        await lead_service.update_call_status(
            sid,
            status='initiated',
            reason=f'Outbound call initiated to {phone} for {customer_name}'
        )

        # Store metadata for websocket retrieval
        customer_data[sid] = {
            "prompt": prompt,
            "customer_name": customer_name,
            "phone": phone,
            "address": address,
            "created_at": datetime.now(),
            "status": "initiated"
        }

        # Save to call state
        save_call_metadata(sid, customer_name, phone, address)
        print(f"📊 Saved metadata for call {sid}")

        return {
            "status": "success",
            "message": "Call initiated",
            "sid": sid,
            "phone": phone,
            "customer_name": customer_name
        }

    except Exception as e:
        print(f"❌ Error starting call: {e}")
        traceback.print_exc()

        # If we have a call SID but the call failed, update the database with the failure reason
        # This can happen if the call was initiated but failed during setup/database updates
        if sid:
            try:
                lead_service = LeadService(db)
                await lead_service.update_call_status(
                    sid,
                    status='failed',
                    reason=f"Call initiation failed: {str(e)}"
                )
                print(f"✅ Updated lead {sid} with failure reason")
            except Exception as db_error:
                print(f"⚠️ Failed to update database with error: {db_error}")

        raise HTTPException(status_code=500, detail=f"Failed to start call: {str(e)}")


@router.websocket("/media-stream")
async def media_stream(ws: WebSocket):
    """
    Handle Twilio <Stream> websocket connection.
    
    CRITICAL: This endpoint MUST accept WebSocket connections properly
    for Twilio to successfully establish the stream.
    """
    print(f"📞 Incoming WebSocket connection from {ws.client.host if ws.client else 'unknown'}")
    print(f"   Headers: {ws.headers}")
    print(f"   Query params: {ws.query_params}")
    
    # CRITICAL: Accept the WebSocket connection IMMEDIATELY
    # Do NOT do any processing before accepting
    try:
        await ws.accept()
        print("✅ WebSocket connection accepted")
    except Exception as e:
        print(f"❌ Failed to accept WebSocket: {e}")
        traceback.print_exc()
        return

    CallSid = None
    first_message = None
    
    # Try to get CallSid from query params first
    CallSid = ws.query_params.get("CallSid")
    
    if CallSid:
        print(f"✅ Got CallSid from query params: {CallSid}")
    else:
        # Wait for the 'start' event from Twilio
        print("⏳ No CallSid in query params, waiting for 'start' event...")
        try:
            # Keep waiting for messages until we get the 'start' event (with 10s timeout)
            start_time = asyncio.get_event_loop().time()
            timeout = 10.0

            while asyncio.get_event_loop().time() - start_time < timeout:
                try:
                    msg = await asyncio.wait_for(
                        ws.receive_text(),
                        timeout=timeout - (asyncio.get_event_loop().time() - start_time)
                    )

                    # Try to parse as JSON
                    try:
                        data = json.loads(msg)
                        event_type = data.get("event") if isinstance(data, dict) else None

                        print(f"📨 Received message: {event_type or msg[:50]}")

                        if event_type == "start":
                            CallSid = data["start"]["callSid"]
                            stream_sid = data["start"].get("streamSid")
                            first_message = msg
                            print(f"✅ Got CallSid from start event: {CallSid}")
                            print(f"   Stream SID: {stream_sid}")
                            break
                        else:
                            print(f"⏳ Received '{event_type or msg[:30]}', waiting for 'start' event...")

                    except (json.JSONDecodeError, TypeError, KeyError) as e:
                        print(f"⏳ Received non-JSON or invalid message: {msg[:50]}, continuing...")
                        continue

                except asyncio.TimeoutError:
                    print("❌ Timeout waiting for start event")
                    break

        except WebSocketDisconnect:
            print("🔌 WebSocket disconnected before receiving CallSid")
            return
        except Exception as e:
            print(f"❌ Error receiving messages: {e}")
            traceback.print_exc()
            try:
                await ws.close(code=1011, reason="Error receiving CallSid")
            except:
                pass
            return

    if not CallSid:
        print("❌ Could not determine CallSid after all attempts")
        try:
            await ws.close(code=1008, reason="Missing CallSid")
        except:
            pass
        return

    # Retrieve customer data
    call_data = customer_data.get(CallSid)

    if not call_data:
        print(f"⚠️ No metadata found for call {CallSid}")
        print(f"   Available CallSids: {list(customer_data.keys())}")
        customer_prompt = ""
        customer_name = "Unknown"
    else:
        customer_prompt = call_data.get("prompt", "")
        customer_name = call_data.get("customer_name", "Unknown")
        call_data["status"] = "connected"
        print(f"✅ Retrieved customer data for {customer_name} (SID: {CallSid})")

    # Update call status to answered/in_progress in database
    try:
        from app.database.models.base import get_async_session
        async for db in get_async_session():
            lead_service = LeadService(db)
            await lead_service.update_call_status(
                CallSid,
                status='answered',
                reason=f'Customer answered - WebSocket stream connected for {customer_name}'
            )
            break
    except Exception as e:
        print(f"⚠️ Could not update call status in DB: {e}")

    # Start OpenAI streaming
    try:
        print(f"🚀 Starting OpenAI stream for call {CallSid}")

        # Update to in_progress status
        try:
            async for db in get_async_session():
                lead_service = LeadService(db)
                await lead_service.update_call_status(
                    CallSid,
                    status='in_progress',
                    reason='OpenAI stream started - conversation in progress'
                )
                break
        except Exception as e:
            print(f"⚠️ Could not update call status to in_progress: {e}")

        await start_openai_stream(
            twilio_ws=ws,
            call_sid=CallSid,
            customer_prompt=customer_prompt,
            customer_name=customer_name,
            first_message=first_message
        )
        print(f"✅ OpenAI stream completed for call {CallSid}")
        
    except WebSocketDisconnect:
        print(f"🔌 WebSocket disconnected for call {CallSid}")
        # Update database with disconnection reason
        try:
            async for db in get_async_session():
                lead_service = LeadService(db)
                await lead_service.update_call_status(
                    CallSid,
                    status='failed',
                    reason='WebSocket disconnected during call'
                )
                break
        except Exception as db_error:
            print(f"⚠️ Could not update call status after WebSocket disconnect: {db_error}")
    except Exception as e:
        print(f"❌ Error in media stream for {CallSid}: {e}")
        traceback.print_exc()
        # Update database with error reason
        try:
            async for db in get_async_session():
                lead_service = LeadService(db)
                await lead_service.update_call_status(
                    CallSid,
                    status='failed',
                    reason=f'Media stream error: {str(e)}'
                )
                break
        except Exception as db_error:
            print(f"⚠️ Could not update call status after media stream error: {db_error}")
    finally:
        # Cleanup
        if CallSid in customer_data:
            customer_data[CallSid]["status"] = "completed"
            print(f"✅ Call {CallSid} completed and marked for cleanup")
        clear_call_metadata()
        
        # Ensure WebSocket is closed
        try:
            if not ws.client_state.DISCONNECTED:
                await ws.close()
        except:
            pass


@router.get("/status/{call_sid}")
async def get_call_status(call_sid: str):
    """Get the current status of a call."""
    call_data = customer_data.get(call_sid)

    if not call_data:
        raise HTTPException(status_code=404, detail="Call not found")

    return {
        "sid": call_sid,
        "status": call_data.get("status", "unknown"),
        "customer_name": call_data.get("customer_name"),
        "phone": call_data.get("phone"),
        "created_at": call_data.get("created_at").isoformat()
    }


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "active_calls": len([d for d in customer_data.values() if d.get("status") == "connected"]),
        "total_tracked": len(customer_data)
    }


# Test endpoint to verify WebSocket is working
@router.get("/test-websocket")
async def test_websocket():
    """Test endpoint to verify WebSocket route is accessible."""
    return {
        "status": "ok",
        "websocket_url": "/calls/media-stream",
        "message": "WebSocket endpoint is configured. Test with a WebSocket client."
    }


@router.post("/status-callback")
async def status_callback(
    CallSid: str = Form(...),
    CallStatus: str = Form(...),
    From: str = Form(None),
    To: str = Form(None),
    CallDuration: str = Form(None),
    ErrorCode: str = Form(None),
    ErrorMessage: str = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Twilio callback endpoint for call status updates.
    Receives status updates: initiated, ringing, answered, in-progress, completed, etc.
    Also captures error codes and messages for failed calls.
    """
    try:
        print(f"📞 Call status callback received for call {CallSid}")
        print(f"   Status: {CallStatus}")
        print(f"   From: {From}")
        print(f"   To: {To}")
        print(f"   Duration: {CallDuration}")
        if ErrorCode or ErrorMessage:
            print(f"   Error Code: {ErrorCode}")
            print(f"   Error Message: {ErrorMessage}")

        lead_service = LeadService(db)

        # Map Twilio status to our status system
        status_mapping = {
            'initiated': ('initiated', 'Call has been initiated'),
            'queued': ('initiated', 'Call is queued'),
            'ringing': ('ringing', 'Phone is ringing'),
            'in-progress': ('in_progress', 'Call in progress'),
            'answered': ('answered', 'Customer answered the call'),
            'completed': ('completed', 'Call completed'),
            'busy': ('busy', 'Customer line was busy'),
            'no-answer': ('no_answer', 'Customer did not answer'),
            'failed': ('failed', 'Call failed'),
            'canceled': ('failed', 'Call was canceled')
        }

        status, reason = status_mapping.get(CallStatus, (CallStatus, f'Status: {CallStatus}'))

        # Build detailed reason with phone number and error information
        reason_parts = [reason]

        # Add phone number (To = the number being called)
        if To:
            reason_parts.append(f"Number: {To}")

        # If there's an error code or message, include it in the reason
        if ErrorCode or ErrorMessage:
            error_details = []
            if ErrorCode:
                error_details.append(f"Error {ErrorCode}")
            if ErrorMessage:
                error_details.append(ErrorMessage)
            reason_parts.append(': '.join(error_details))

        # Combine all reason parts
        reason = ' - '.join(reason_parts)

        # Update call status in database
        await lead_service.update_call_status(CallSid, status=status, reason=reason)

        # Also update the phone number in the lead if not already set
        if To:
            await lead_service.update_lead(CallSid, {'phone': To})

        # If call is completed, also update duration if available
        if CallStatus == 'completed' and CallDuration:
            await lead_service.update_lead(CallSid, {
                'call_duration': int(CallDuration)
            })

        print(f"✅ Call status updated in database: {status}")

        return {
            "status": "success",
            "message": f"Status updated to {status}",
            "call_sid": CallSid
        }

    except Exception as e:
        print(f"❌ Error in status callback: {e}")
        traceback.print_exc()
        return {
            "status": "error",
            "message": str(e),
            "call_sid": CallSid if 'CallSid' in locals() else "unknown"
        }


@router.post("/recording-callback")
async def recording_callback(
    CallSid: str = Form(...),
    RecordingSid: str = Form(...),
    RecordingUrl: str = Form(...),
    RecordingStatus: str = Form(...),
    RecordingDuration: str = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Twilio callback endpoint for when a call recording is ready.
    This will download the recording, upload it to S3, and save the URL to the database.
    """
    try:
        print(f"📼 Recording callback received for call {CallSid}")
        print(f"   Recording SID: {RecordingSid}")
        print(f"   Recording Status: {RecordingStatus}")
        print(f"   Recording Duration: {RecordingDuration}s")
        print(f"   Recording URL: {RecordingUrl}")

        if RecordingStatus == "completed":
            # Get recording service
            recording_service = get_recording_service()

            # Process the recording (download and upload to S3)
            # Twilio recordings are typically in WAV format
            success = await recording_service.process_recording(
                RecordingSid,
                CallSid,
                format="wav",
                upload_to_s3=True
            )

            if success:
                # Save recording info to database
                lead_service = LeadService(db)

                # Construct S3 key
                s3_key = f"recordings/{CallSid}/recording_{CallSid}_{RecordingSid}.wav"

                # Update lead with recording information
                await lead_service.update_lead(CallSid, {
                    "recording_sid": RecordingSid,
                    "recording_url": s3_key,
                    "call_duration": int(RecordingDuration) if RecordingDuration else None
                })

                print(f"✅ Recording processed and saved to database for call {CallSid}")
                return {
                    "status": "success",
                    "message": "Recording processed and uploaded to S3",
                    "call_sid": CallSid,
                    "recording_sid": RecordingSid,
                    "s3_key": s3_key
                }
            else:
                print(f"⚠️ Failed to process recording for call {CallSid}")
                return {
                    "status": "error",
                    "message": "Failed to process recording",
                    "call_sid": CallSid
                }
        else:
            print(f"⚠️ Recording not completed yet: {RecordingStatus}")
            return {
                "status": "pending",
                "message": f"Recording status: {RecordingStatus}",
                "call_sid": CallSid
            }

    except Exception as e:
        print(f"❌ Error in recording callback: {e}")
        traceback.print_exc()
        return {
            "status": "error",
            "message": str(e),
            "call_sid": CallSid if 'CallSid' in locals() else "unknown"
        }