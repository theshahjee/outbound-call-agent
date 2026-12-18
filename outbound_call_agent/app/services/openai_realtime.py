import json
import base64
import asyncio
import logging
import websockets
from fastapi import WebSocket, WebSocketDisconnect
from app.core.config import (
    OPENAI_API_KEY, TEMPERATURE, VOICE,
    VOICE_PROVIDER, POLLY_VOICE_ID
)
from app.core.prompt import SYSTEM_PROMPT
from app.constants.openai_functions import ALL_TOOLS
from app.services.twilio_service import end_twilio_call
from app.services.lead_service import LeadService
from app.services.elevenlabs_service import elevenlabs_service
from app.services.polly_service import polly_service
from app.utils.transcript_logger import TranscriptLogger
from app.database.models.base import get_db

from app.core.call_state import update_call_status, get_call_duration

logger = logging.getLogger(__name__)

LOG_EVENT_TYPES = ['error', 'response.content.done', 'rate_limits.updated',
                   'response.done', 'response.function_call_arguments.done']


class StreamState:
    def __init__(self, call_sid: str):
        self.call_sid = call_sid
        self.stream_sid = None
        self.last_assistant_item = None
        self.response_start_timestamp = None
        self.latest_media_timestamp = 0
        self.call_ended = False
        self.current_response_text = ""
        self.error_count = 0
        self.max_errors = 10  # Increased tolerance for errors
        self.openai_connected = False
        self.session_initialized = False


async def initialize_session(ws, customer_prompt: str = ""):
    """Initialize OpenAI Realtime session with tools and custom instructions."""
    full_instructions = SYSTEM_PROMPT
    if customer_prompt:
        full_instructions += f"\n\n{customer_prompt}"

    # Configure modalities based on voice provider
    if VOICE_PROVIDER == 'openai':
        # Use OpenAI for both input and output
        modalities = ["text", "audio"]
        output_audio_format = "g711_ulaw"
        print("🎤 Using OpenAI voice for output")
    else:
        # Use text-only for output (we'll convert text to speech with external TTS)
        # Audio input still works via Whisper transcription
        modalities = ["text"]
        output_audio_format = None  # We'll use external TTS provider
        if VOICE_PROVIDER == 'polly':
            print(f"🎤 Using Amazon Polly for voice output (Voice: {POLLY_VOICE_ID})")
        elif VOICE_PROVIDER == 'elevenlabs':
            print("🎤 Using ElevenLabs for voice output")

    session_config = {
        "modalities": modalities,
        "instructions": full_instructions,
        "input_audio_format": "g711_ulaw",
        "input_audio_transcription": {
            "model": "whisper-1"
        },
        "turn_detection": {
            "type": "server_vad",
            "threshold": 0.5,
            "prefix_padding_ms": 300,
            "silence_duration_ms": 500
        },
        "tools": ALL_TOOLS,
        "tool_choice": "auto",
        "temperature": TEMPERATURE
    }

    # Add output audio settings only if using OpenAI voice
    if VOICE_PROVIDER == 'openai':
        session_config["voice"] = VOICE
        session_config["output_audio_format"] = output_audio_format

    session_update = {
        "type": "session.update",
        "session": session_config
    }
    print("📤 Sending session update with all tools (including lead saving)")
    await ws.send(json.dumps(session_update))

    # Wait for session.created or session.updated confirmation
    print("⏳ Waiting for OpenAI session confirmation...")
    try:
        timeout = 10  # 10 seconds timeout
        start_time = asyncio.get_event_loop().time()

        async for message in ws:
            if asyncio.get_event_loop().time() - start_time > timeout:
                print("⚠️ Timeout waiting for session confirmation")
                break

            try:
                response = json.loads(message)
                event_type = response.get("type")

                if event_type in ["session.created", "session.updated"]:
                    print(f"✅ OpenAI session confirmed: {event_type}")
                    return True
                elif event_type == "error":
                    error_msg = response.get("error", {})
                    print(f"❌ Session initialization error: {error_msg}")
                    return False
            except json.JSONDecodeError:
                continue

    except Exception as e:
        print(f"❌ Error waiting for session confirmation: {e}")
        return False

    return True


async def start_openai_stream(
        twilio_ws: WebSocket,
        call_sid: str,
        customer_prompt: str = "",
        customer_name: str = "Unknown",
        first_message: str = None
):
    """Start OpenAI Realtime stream with Twilio WebSocket."""

    # Initialize state, transcript logger
    state = StreamState(call_sid)
    transcript = TranscriptLogger(call_sid, customer_name)
    transcript.log_event("call_started", f"Initiated call to {customer_name}")

    # Create database session and lead service
    db = None
    lead_service = None
    
    try:
        async for db_session in get_db():
            db = db_session
            break

        if not db:
            raise Exception("Failed to create database session")

        lead_service = LeadService(db)

        # Create initial lead record
        try:
            await lead_service.create_lead(call_sid)
            print(f"✅ Initial lead record created for {call_sid}")
        except Exception as e:
            print(f"❌ Failed to create initial lead: {e}")
            # Continue anyway, we'll try to create it later if needed

        update_call_status("streaming")

        # Process first message if provided
        if first_message:
            try:
                data = json.loads(first_message)
                if data.get("event") == "start":
                    state.stream_sid = data["start"]["streamSid"]
                    print(f"📞 Twilio stream started: {state.stream_sid}")
                    transcript.log_event("stream_connected", f"Stream SID: {state.stream_sid}")
            except Exception as e:
                print(f"⚠️ Error processing first message: {e}")

        async with websockets.connect(
                "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview-2024-12-17",
                additional_headers={
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                    "OpenAI-Beta": "realtime=v1"
                },
                ping_interval=30,
                ping_timeout=60,
                close_timeout=10
        ) as openai_ws:

            print("🔗 OpenAI WebSocket connected, initializing session...")
            state.openai_connected = True

            session_ok = await initialize_session(openai_ws, customer_prompt)

            if not session_ok:
                print("❌ Failed to initialize OpenAI session")
                transcript.log_event("openai_error", "Session initialization failed")
                await twilio_ws.close(code=1011, reason="OpenAI session failed")
                return

            state.session_initialized = True
            print("✅ Session initialized successfully, ready to handle audio")
            transcript.log_event("openai_connected", "Connected to OpenAI Realtime API")

            async def handle_speech_started():
                """Handle user speech interruption."""
                if state.last_assistant_item and state.response_start_timestamp is not None:
                    elapsed = state.latest_media_timestamp - state.response_start_timestamp

                    if state.current_response_text:
                        transcript.log_assistant(f"{state.current_response_text} [interrupted]")
                        state.current_response_text = ""

                    truncate_event = {
                        "type": "conversation.item.truncate",
                        "item_id": state.last_assistant_item,
                        "content_index": 0,
                        "audio_end_ms": max(0, elapsed),
                    }
                    print(f"🛑 Truncating AI response at {elapsed} ms")
                    transcript.log_event("interruption", f"User interrupted at {elapsed}ms")

                    await openai_ws.send(json.dumps(truncate_event))

                    if state.stream_sid:
                        await twilio_ws.send_json({
                            "event": "clear",
                            "streamSid": state.stream_sid,
                        })

                    state.last_assistant_item = None
                    state.response_start_timestamp = None

            async def handle_function_call(call_id: str, func_name: str, args_str: str):
                """Handle function calls from OpenAI."""
                print(f"🔧 Function call: {func_name} | Call ID: {call_id}")
                transcript.log_event("function_call", f"{func_name}({args_str})")

                try:
                    args = json.loads(args_str)
                    output = {"status": "success"}

                    if func_name == "save_customer_info":
                        # Save customer contact information
                        try:
                            await lead_service.save_customer_info(
                                call_sid,
                                full_name=args.get("full_name"),
                                phone=args.get("phone"),
                                address=args.get("address"),
                                postcode=args.get("postcode"),
                                email=args.get("email")
                            )
                            print(f"💾 Saved customer info: {args}")
                            output["message"] = "Customer information saved successfully"
                        except Exception as e:
                            print(f"❌ Error saving customer info: {e}")
                            output = {"status": "error", "message": f"Failed to save: {str(e)}"}

                    elif func_name == "save_eligibility":
                        # Save eligibility information
                        try:
                            await lead_service.save_eligibility_data(
                                call_sid,
                                has_benefits=args.get("has_benefits"),
                                boiler_age_over_10=args.get("boiler_age_over_10"),
                                has_insulation=args.get("has_insulation"),
                                property_type=args.get("property_type"),
                                property_subtype=args.get("property_subtype"),
                                homeowner_status=args.get("homeowner_status"),
                                landlord_type=args.get("landlord_type")
                            )
                            print(f"💾 Saved eligibility data: {args}")
                            output["message"] = "Eligibility information saved successfully"
                        except Exception as e:
                            print(f"❌ Error saving eligibility: {e}")
                            output = {"status": "error", "message": f"Failed to save: {str(e)}"}

                    elif func_name == "save_survey_info":
                        # Save survey booking information
                        try:
                            await lead_service.save_survey_info(
                                call_sid,
                                wants_survey=args.get("wants_survey"),
                                preferred_date=args.get("preferred_date"),
                                consent_given=args.get("consent_given")
                            )
                            print(f"💾 Saved survey info: {args}")
                            output["message"] = "Survey information saved successfully"
                        except Exception as e:
                            print(f"❌ Error saving survey info: {e}")
                            output = {"status": "error", "message": f"Failed to save: {str(e)}"}

                    elif func_name == "end_call":
                        reason = args.get("reason", "unknown")
                        print(f"☎️ Ending call. Reason: {reason}")
                        transcript.log_event("call_ending", f"Reason: {reason}")

                        output = {
                            "status": "call_ending",
                            "reason": reason,
                            "message": "Call will end after goodbye message"
                        }

                        # Send function output back to OpenAI
                        await openai_ws.send(json.dumps({
                            "type": "conversation.item.create",
                            "item": {
                                "type": "function_call_output",
                                "call_id": call_id,
                                "output": json.dumps(output)
                            }
                        }))

                        # Trigger response generation (for goodbye message)
                        await openai_ws.send(json.dumps({"type": "response.create"}))

                        # Mark call as ended
                        state.call_ended = True
                        update_call_status("ending")

                        # Update call status based on reason
                        try:
                            status_map = {
                                'completed': 'completed',
                                'declined': 'declined',
                                'error': 'failed',
                                'not_interested': 'declined',
                                'not_eligible': 'completed'
                            }
                            call_status = status_map.get(reason, 'completed')
                            await lead_service.update_call_status(
                                call_sid,
                                status=call_status,
                                reason=f'Call ended - {reason}'
                            )
                        except Exception as e:
                            print(f"⚠️ Could not update call status: {e}")

                        # Wait briefly for goodbye message
                        await asyncio.sleep(6)

                        # Finalize lead in database
                        try:
                            duration = get_call_duration()
                            await lead_service.finalize_lead(call_sid, reason, duration)
                            print(f"✅ Lead finalized with outcome: {reason}")
                        except Exception as e:
                            print(f"❌ Error finalizing lead: {e}")

                        # End Twilio call
                        await end_twilio_call()
                        
                        try:
                            await twilio_ws.close()
                        except:
                            pass
                        
                        return True  # Signal to break

                    # Send function output for non-end_call functions
                    if func_name != "end_call":
                        await openai_ws.send(json.dumps({
                            "type": "conversation.item.create",
                            "item": {
                                "type": "function_call_output",
                                "call_id": call_id,
                                "output": json.dumps(output)
                            }
                        }))

                        # Trigger response to continue conversation
                        await openai_ws.send(json.dumps({"type": "response.create"}))

                except json.JSONDecodeError as e:
                    print(f"❌ Invalid JSON in function arguments: {e}")
                    transcript.log_event("error", f"Function {func_name} JSON error: {str(e)}")

                    # Send error output
                    await openai_ws.send(json.dumps({
                        "type": "conversation.item.create",
                        "item": {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": json.dumps({"status": "error", "message": "Invalid arguments format"})
                        }
                    }))

                except Exception as e:
                    print(f"❌ Error handling function {func_name}: {e}")
                    transcript.log_event("error", f"Function {func_name} error: {str(e)}")

                    # Send error output
                    await openai_ws.send(json.dumps({
                        "type": "conversation.item.create",
                        "item": {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": json.dumps({"status": "error", "message": str(e)})
                        }
                    }))

                return False

            async def recv_twilio():
                """Receive audio from Twilio and forward to OpenAI."""
                try:
                    async for msg in twilio_ws.iter_text():
                        if state.call_ended:
                            break

                        try:
                            data = json.loads(msg)
                            event = data.get("event")

                            if event == "start" and not state.stream_sid:
                                state.stream_sid = data["start"]["streamSid"]
                                print(f"📞 Twilio stream started: {state.stream_sid}")
                                transcript.log_event("stream_started", f"Stream SID: {state.stream_sid}")

                            elif event == "media":
                                # Wait for session to be fully initialized
                                if not state.session_initialized:
                                    # Buffer first few packets silently
                                    continue

                                # Check OpenAI WebSocket state more safely
                                try:
                                    if not openai_ws.open:
                                        print("⚠️ OpenAI WebSocket not open, skipping media")
                                        continue
                                except AttributeError:
                                    # Fallback if .open doesn't exist
                                    if openai_ws.state.name != "OPEN":
                                        print("⚠️ OpenAI WebSocket not open, skipping media")
                                        continue

                                state.latest_media_timestamp += 20
                                try:
                                    await openai_ws.send(json.dumps({
                                        "type": "input_audio_buffer.append",
                                        "audio": data["media"]["payload"]
                                    }))
                                except Exception as send_error:
                                    print(f"⚠️ Error sending audio to OpenAI: {send_error}")
                                    state.error_count += 1

                            elif event == "stop":
                                print("📴 Twilio stream stopped")
                                transcript.log_event("stream_stopped", "Twilio stream ended")
                                break

                        except json.JSONDecodeError as e:
                            print(f"⚠️ Invalid JSON from Twilio: {e}")
                            # Don't count JSON errors against max_errors for now
                        except Exception as e:
                            print(f"❌ Error processing Twilio message: {e}")
                            state.error_count += 1

                        if state.error_count >= state.max_errors:
                            print(f"❌ Too many errors ({state.error_count}), closing connection")
                            break

                except WebSocketDisconnect:
                    print("🔌 Twilio WebSocket disconnected")
                    transcript.log_event("twilio_disconnected", "WebSocket connection lost")
                except Exception as e:
                    print(f"❌ Fatal error in recv_twilio: {e}")
                    transcript.log_event("error", f"recv_twilio error: {str(e)}")
                finally:
                    try:
                        if openai_ws.open:
                            await openai_ws.close()
                    except:
                        pass

            async def send_twilio():
                """Receive responses from OpenAI and forward to Twilio."""
                call_outcome = "completed"

                try:
                    async for resp in openai_ws:
                        if state.call_ended:
                            break

                        try:
                            response = json.loads(resp)
                            rtype = response.get("type")

                            if rtype in LOG_EVENT_TYPES:
                                print(f"📨 {rtype}")

                            # Handle audio deltas (OpenAI voice mode)
                            if VOICE_PROVIDER == 'openai' and rtype == "response.audio.delta" and response.get("delta"):
                                if state.response_start_timestamp is None:
                                    state.response_start_timestamp = state.latest_media_timestamp
                                if response.get("item_id"):
                                    state.last_assistant_item = response["item_id"]

                                audio_payload = base64.b64encode(
                                    base64.b64decode(response["delta"])
                                ).decode("utf-8")

                                await twilio_ws.send_json({
                                    "event": "media",
                                    "streamSid": state.stream_sid,
                                    "media": {"payload": audio_payload}
                                })

                            # Handle audio transcription (input from user)
                            elif rtype == "conversation.item.input_audio_transcription.completed":
                                user_text = response.get("transcript", "")
                                if user_text:
                                    transcript.log_user(user_text)

                            # Handle assistant text responses
                            elif rtype == "response.audio_transcript.delta":
                                delta_text = response.get("delta", "")
                                state.current_response_text += delta_text

                            elif rtype == "response.audio_transcript.done":
                                if state.current_response_text:
                                    transcript.log_assistant(state.current_response_text)
                                    state.current_response_text = ""

                            # Handle text output for external TTS providers (Polly and ElevenLabs)
                            elif VOICE_PROVIDER in ['polly', 'elevenlabs'] and rtype == "response.text.delta":
                                delta_text = response.get("delta", "")
                                state.current_response_text += delta_text

                            elif VOICE_PROVIDER in ['polly', 'elevenlabs'] and rtype == "response.text.done":
                                if state.current_response_text:
                                    # Log the text
                                    transcript.log_assistant(state.current_response_text)

                                    # Convert to speech using selected provider
                                    try:
                                        if VOICE_PROVIDER == 'polly':
                                            print(f"🎙️ Converting to Amazon Polly speech: {state.current_response_text[:50]}...")
                                            logger.info(f"Converting text to Polly speech: {len(state.current_response_text)} chars")
                                        else:
                                            print(f"🎙️ Converting to ElevenLabs speech: {state.current_response_text[:50]}...")
                                            logger.info(f"Converting text to ElevenLabs speech: {len(state.current_response_text)} chars")

                                        if state.response_start_timestamp is None:
                                            state.response_start_timestamp = state.latest_media_timestamp
                                        if response.get("item_id"):
                                            state.last_assistant_item = response["item_id"]

                                        # Stream audio from TTS provider
                                        if VOICE_PROVIDER == 'polly':
                                            chunk_count = 0
                                            async for audio_chunk in polly_service.text_to_speech_base64(
                                                state.current_response_text,
                                                voice_id=POLLY_VOICE_ID
                                            ):
                                                await twilio_ws.send_json({
                                                    "event": "media",
                                                    "streamSid": state.stream_sid,
                                                    "media": {"payload": audio_chunk}
                                                })
                                                chunk_count += 1
                                                # Small delay to prevent overwhelming Twilio
                                                if chunk_count % 10 == 0:
                                                    await asyncio.sleep(0.001)  # 1ms delay every 10 chunks
                                            logger.info(f"✅ Sent {chunk_count} audio chunks to Twilio")
                                            print(f"✅ Amazon Polly audio sent to Twilio ({chunk_count} chunks)")
                                        else:  # elevenlabs
                                            async for audio_chunk in elevenlabs_service.text_to_speech_base64(
                                                state.current_response_text
                                            ):
                                                await twilio_ws.send_json({
                                                    "event": "media",
                                                    "streamSid": state.stream_sid,
                                                    "media": {"payload": audio_chunk}
                                                })
                                            print("✅ ElevenLabs audio sent to Twilio")
                                    except Exception as e:
                                        provider_name = "Amazon Polly" if VOICE_PROVIDER == 'polly' else "ElevenLabs"
                                        print(f"❌ Error with {provider_name} TTS: {e}")
                                        transcript.log_event(f"{VOICE_PROVIDER}_error", str(e))

                                    state.current_response_text = ""

                            # Handle user interruption
                            elif rtype == "input_audio_buffer.speech_started":
                                print("🗣️ User started speaking (interruption detected)")
                                await handle_speech_started()

                            # Handle function call completion
                            elif rtype == "response.function_call_arguments.done":
                                call_id = response.get("call_id")
                                func_name = response.get("name")
                                args_str = response.get("arguments", "{}")

                                should_break = await handle_function_call(call_id, func_name, args_str)
                                if should_break:
                                    break

                            # Track response completion
                            elif rtype == "response.done":
                                state.response_start_timestamp = None

                            # Handle errors
                            elif rtype == "error":
                                error_msg = response.get("error", {})
                                print(f"❌ OpenAI Error: {error_msg}")
                                transcript.log_event("openai_error", str(error_msg))
                                state.error_count += 1

                                if state.error_count >= state.max_errors:
                                    call_outcome = "error"
                                    break

                        except json.JSONDecodeError as e:
                            print(f"⚠️ Invalid JSON from OpenAI: {e}")
                            state.error_count += 1
                        except Exception as e:
                            print(f"❌ Error processing OpenAI message: {e}")
                            transcript.log_event("error", f"Processing error: {str(e)}")
                            state.error_count += 1

                except Exception as e:
                    print(f"❌ Fatal error in send_twilio: {e}")
                    transcript.log_event("error", f"send_twilio fatal: {str(e)}")
                    call_outcome = "error"
                finally:
                    # Ensure call cleanup
                    if not state.call_ended:
                        print("⚠️ Call ended unexpectedly, cleaning up...")
                        transcript.log_event("unexpected_end", "Call ended without explicit end_call")
                        try:
                            await end_twilio_call()
                        except Exception as e:
                            print(f"❌ Error ending call: {e}")

                    # Finalize transcript and lead
                    try:
                        duration = get_call_duration()
                        transcript.finalize(duration, call_outcome)
                        
                        if lead_service:
                            await lead_service.finalize_lead(call_sid, call_outcome, duration)
                            print(f"✅ Lead finalized with outcome: {call_outcome}")
                    except Exception as e:
                        print(f"❌ Error during finalization: {e}")
                    
                    update_call_status(call_outcome)

            # Run both tasks concurrently
            await asyncio.gather(recv_twilio(), send_twilio())

    except websockets.exceptions.WebSocketException as e:
        print(f"❌ WebSocket error: {e}")
        transcript.log_event("error", f"WebSocket error: {str(e)}")
        transcript.finalize(outcome="connection_error")

        if lead_service:
            try:
                await lead_service.finalize_lead(call_sid, "connection_error")
                # Update call status with detailed reason
                await lead_service.update_call_status(
                    call_sid,
                    "failed",
                    reason=f"WebSocket connection error: {str(e)}"
                )
            except Exception as finalize_error:
                print(f"❌ Error finalizing lead after WebSocket error: {finalize_error}")

        update_call_status("failed")
        
    except Exception as e:
        print(f"❌ Fatal error in start_openai_stream: {e}")
        transcript.log_event("error", f"Fatal error: {str(e)}")
        transcript.finalize(outcome="error")

        if lead_service:
            try:
                await lead_service.finalize_lead(call_sid, "error")
                # Update call status with detailed reason
                await lead_service.update_call_status(
                    call_sid,
                    "failed",
                    reason=f"System error: {str(e)}"
                )
            except Exception as finalize_error:
                print(f"❌ Error finalizing lead after fatal error: {finalize_error}")

        update_call_status("failed")
        
    finally:
        # Ensure cleanup
        if not state.call_ended:
            try:
                await end_twilio_call()
            except Exception as e:
                print(f"❌ Error in final cleanup: {e}")

        # Close database session
        if db:
            try:
                await db.close()
                print("✅ Database session closed")
            except Exception as e:
                print(f"❌ Error closing database: {e}")