"""
API routes for call recordings and transcript management
Provides comprehensive call tracking information including recordings, transcripts, and metadata
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from typing import List, Optional
from datetime import datetime
from app.database.models.base import get_db
from app.database.models.leads import Lead
from app.database.models.contacts import Contact
from app.services.s3_service import get_s3_service

router = APIRouter(prefix="/recordings", tags=["Recordings"])


@router.get("/", response_model=dict)
async def get_all_recordings(
    limit: int = Query(100, description="Maximum number of recordings to return"),
    offset: int = Query(0, description="Number of recordings to skip"),
    call_outcome: Optional[str] = Query(None, description="Filter by call outcome"),
    call_status: Optional[str] = Query(None, description="Filter by call status (initiated/answered/in_progress/completed/declined/failed)"),
    has_recording: Optional[bool] = Query(None, description="Filter by recording presence"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all call recordings with comprehensive information including:
    - Call metadata (SID, customer info, duration, outcome, status)
    - Recording URLs (presigned S3 URLs for WAV files)
    - Transcript URLs and text
    - Call attempts and history
    - Decline reasons if applicable
    - Call status tracking (initiated, answered, in_progress, completed, declined, failed)
    """
    try:
        # Build query with left join to contacts
        from sqlalchemy.orm import aliased
        query = select(Lead, Contact).outerjoin(
            Contact, Lead.phone == Contact.phone_number
        ).order_by(desc(Lead.created_at))

        # Apply filters
        if call_outcome:
            query = query.where(Lead.call_outcome == call_outcome)

        if call_status:
            query = query.where(Lead.call_status == call_status)

        if has_recording is not None:
            if has_recording:
                query = query.where(Lead.recording_url.isnot(None))
            else:
                query = query.where(Lead.recording_url.is_(None))

        # Apply pagination
        query = query.limit(limit).offset(offset)

        # Execute query
        result = await db.execute(query)
        results = result.all()

        # Get S3 service for generating presigned URLs
        s3_service = get_s3_service()

        # Build response with presigned URLs
        recordings = []
        for lead, contact in results:
            # Use contact data as fallback when lead data is empty
            full_name = lead.full_name or (contact.full_name if contact else None)
            phone = lead.phone or (contact.phone_number if contact else None)
            address = lead.address or (contact.address if contact else None)
            postcode = lead.postcode or (contact.postal_code if contact else None)
            email = lead.email or (contact.email if contact else None)

            recording_data = {
                "id": lead.id,
                "call_sid": lead.call_sid,
                "recording_sid": lead.recording_sid,

                # Customer Information
                "customer": {
                    "full_name": full_name,
                    "phone": phone,
                    "address": address,
                    "postcode": postcode,
                    "email": email
                },

                # Call Metadata
                "call": {
                    "outcome": lead.call_outcome,
                    "decline_reason": lead.decline_reason,
                    "duration_seconds": lead.call_duration,
                    "attempts": lead.call_attempts,
                    "last_attempt": lead.last_call_attempt.isoformat() if lead.last_call_attempt else None,
                    "created_at": lead.created_at.isoformat() if lead.created_at else None,
                    "updated_at": lead.updated_at.isoformat() if lead.updated_at else None,
                    # Call Status Tracking
                    "status": lead.call_status,
                    "status_reason": lead.call_status_reason,
                    "status_updated_at": lead.call_status_updated_at.isoformat() if lead.call_status_updated_at else None,
                    # Enhanced failure information for frontend
                    "is_failed": lead.call_status == "failed",
                    "failure_reason": lead.call_status_reason if lead.call_status == "failed" else None
                },

                # Eligibility Information
                "eligibility": {
                    "status": lead.eligibility_status,
                    "has_benefits": lead.has_benefits,
                    "boiler_age_over_10": lead.boiler_age_over_10,
                    "has_insulation": lead.has_insulation,
                    "property_type": lead.property_type,
                    "property_subtype": lead.property_subtype,
                    "homeowner_status": lead.homeowner_status,
                    "landlord_type": lead.landlord_type
                },

                # Survey Information
                "survey": {
                    "wants_survey": lead.wants_survey,
                    "preferred_date": lead.preferred_date,
                    "consent_given": lead.consent_given
                },

                # Recording and Transcript
                "recording": {
                    "has_recording": lead.recording_url is not None,
                    "recording_url": None,  # Will be set with presigned URL
                    "s3_key": lead.recording_url  # Original S3 key
                },
                "transcript": {
                    "has_transcript": lead.transcript_url is not None,
                    "transcript_url": None,  # Will be set with presigned URL
                    "transcript_text": lead.transcript_text,
                    "s3_key": lead.transcript_url  # Original S3 key
                }
            }

            # Generate presigned URLs for recording (valid for 1 hour)
            if lead.recording_url:
                try:
                    # Explicitly set audio/wav content type for browser playback
                    presigned_url = s3_service.get_file_url(
                        lead.recording_url,
                        expiration=3600,
                        content_type='audio/wav'
                    )
                    if presigned_url:
                        recording_data["recording"]["recording_url"] = presigned_url
                        print(f"✅ Generated presigned URL for recording {lead.id}: {presigned_url[:80]}...")
                    else:
                        print(f"❌ Failed to generate presigned URL for recording {lead.id}")
                except Exception as e:
                    print(f"⚠️ Failed to generate presigned URL for recording {lead.id}: {e}")
                    import traceback
                    traceback.print_exc()

            # Generate presigned URLs for transcript
            if lead.transcript_url:
                try:
                    presigned_url = s3_service.get_file_url(lead.transcript_url, expiration=3600)
                    recording_data["transcript"]["transcript_url"] = presigned_url
                except Exception as e:
                    print(f"⚠️ Failed to generate presigned URL for transcript: {e}")

            recordings.append(recording_data)

        # Get total count
        count_query = select(Lead)
        if call_outcome:
            count_query = count_query.where(Lead.call_outcome == call_outcome)
        if call_status:
            count_query = count_query.where(Lead.call_status == call_status)
        if has_recording is not None:
            if has_recording:
                count_query = count_query.where(Lead.recording_url.isnot(None))
            else:
                count_query = count_query.where(Lead.recording_url.is_(None))

        total_result = await db.execute(count_query)
        total_count = len(total_result.scalars().all())

        return {
            "total": total_count,
            "limit": limit,
            "offset": offset,
            "count": len(recordings),
            "recordings": recordings
        }

    except Exception as e:
        print(f"❌ Error in get_all_recordings: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/{call_sid}", response_model=dict)
async def get_recording_by_call_sid(
    call_sid: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get detailed recording information for a specific call including:
    - Full call metadata
    - Presigned recording URL (WAV file)
    - Full transcript text and URL
    - All customer and eligibility information
    - Call history and attempts
    """
    try:
        # Get lead by call SID with contact join
        result = await db.execute(
            select(Lead, Contact).outerjoin(
                Contact, Lead.phone == Contact.phone_number
            ).where(Lead.call_sid == call_sid)
        )
        row = result.first()

        if not row:
            raise HTTPException(status_code=404, detail=f"Recording not found for call_sid: {call_sid}")

        lead, contact = row

        # Use contact data as fallback when lead data is empty
        full_name = lead.full_name or (contact.full_name if contact else None)
        phone = lead.phone or (contact.phone_number if contact else None)
        address = lead.address or (contact.address if contact else None)
        postcode = lead.postcode or (contact.postal_code if contact else None)
        email = lead.email or (contact.email if contact else None)

        # Get S3 service for generating presigned URLs
        s3_service = get_s3_service()

        # Build detailed response
        recording_data = {
            "id": lead.id,
            "call_sid": lead.call_sid,
            "recording_sid": lead.recording_sid,

            # Customer Information
            "customer": {
                "full_name": full_name,
                "phone": phone,
                "address": address,
                "postcode": postcode,
                "email": email
            },

            # Call Metadata
            "call": {
                "outcome": lead.call_outcome,
                "decline_reason": lead.decline_reason,
                "duration_seconds": lead.call_duration,
                "duration_formatted": f"{lead.call_duration // 60}m {lead.call_duration % 60}s" if lead.call_duration else None,
                "attempts": lead.call_attempts,
                "last_attempt": lead.last_call_attempt.isoformat() if lead.last_call_attempt else None,
                "created_at": lead.created_at.isoformat() if lead.created_at else None,
                "updated_at": lead.updated_at.isoformat() if lead.updated_at else None,
                # Call Status Tracking
                "status": lead.call_status,
                "status_reason": lead.call_status_reason,
                "status_updated_at": lead.call_status_updated_at.isoformat() if lead.call_status_updated_at else None,
                # Enhanced failure information for frontend
                "is_failed": lead.call_status == "failed",
                "failure_reason": lead.call_status_reason if lead.call_status == "failed" else None
            },

            # Eligibility Information
            "eligibility": {
                "status": lead.eligibility_status,
                "has_benefits": lead.has_benefits,
                "boiler_age_over_10": lead.boiler_age_over_10,
                "has_insulation": lead.has_insulation,
                "property_type": lead.property_type,
                "property_subtype": lead.property_subtype,
                "homeowner_status": lead.homeowner_status,
                "landlord_type": lead.landlord_type
            },

            # Survey Information
            "survey": {
                "wants_survey": lead.wants_survey,
                "preferred_date": lead.preferred_date,
                "consent_given": lead.consent_given
            },

            # Recording
            "recording": {
                "has_recording": lead.recording_url is not None,
                "recording_url": None,
                "s3_key": lead.recording_url,
                "format": "wav"
            },

            # Transcript
            "transcript": {
                "has_transcript": lead.transcript_url is not None,
                "transcript_url": None,
                "transcript_text": lead.transcript_text,
                "s3_key": lead.transcript_url
            }
        }

        # Generate presigned URL for recording (valid for 1 hour)
        if lead.recording_url:
            try:
                # Explicitly set audio/wav content type for browser playback
                presigned_url = s3_service.get_file_url(
                    lead.recording_url,
                    expiration=3600,
                    content_type='audio/wav'
                )
                if presigned_url:
                    recording_data["recording"]["recording_url"] = presigned_url
                    print(f"✅ Generated presigned URL for single recording {lead.id}")
                else:
                    print(f"❌ Failed to generate presigned URL for recording {lead.id}")
            except Exception as e:
                print(f"⚠️ Failed to generate presigned URL for recording {lead.id}: {e}")
                import traceback
                traceback.print_exc()

        # Generate presigned URL for transcript
        if lead.transcript_url:
            try:
                presigned_url = s3_service.get_file_url(lead.transcript_url, expiration=3600)
                recording_data["transcript"]["transcript_url"] = presigned_url
            except Exception as e:
                print(f"⚠️ Failed to generate presigned URL for transcript: {e}")

        return recording_data

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error in get_recording_by_call_sid: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/stats/summary", response_model=dict)
async def get_recordings_stats(db: AsyncSession = Depends(get_db)):
    """
    Get summary statistics about call recordings including:
    - Total calls
    - Calls with recordings
    - Calls with transcripts
    - Breakdown by outcome
    - Average call duration
    """
    try:
        # Get all leads
        result = await db.execute(select(Lead))
        all_leads = result.scalars().all()

        total_calls = len(all_leads)
        calls_with_recordings = sum(1 for lead in all_leads if lead.recording_url)
        calls_with_transcripts = sum(1 for lead in all_leads if lead.transcript_url)

        # Outcome breakdown
        outcomes = {}
        for lead in all_leads:
            outcome = lead.call_outcome or 'unknown'
            outcomes[outcome] = outcomes.get(outcome, 0) + 1

        # Call status breakdown
        call_statuses = {}
        for lead in all_leads:
            status = lead.call_status or 'unknown'
            call_statuses[status] = call_statuses.get(status, 0) + 1

        # Decline reasons (for declined calls)
        decline_reasons = {}
        for lead in all_leads:
            if lead.call_outcome == 'declined' and lead.decline_reason:
                reason = lead.decline_reason
                decline_reasons[reason] = decline_reasons.get(reason, 0) + 1

        # Average call duration
        durations = [lead.call_duration for lead in all_leads if lead.call_duration]
        avg_duration = sum(durations) / len(durations) if durations else 0

        # Call attempts
        total_attempts = sum(lead.call_attempts or 1 for lead in all_leads)

        return {
            "total_calls": total_calls,
            "calls_with_recordings": calls_with_recordings,
            "calls_with_transcripts": calls_with_transcripts,
            "recording_coverage": f"{(calls_with_recordings / total_calls * 100):.1f}%" if total_calls > 0 else "0%",
            "transcript_coverage": f"{(calls_with_transcripts / total_calls * 100):.1f}%" if total_calls > 0 else "0%",
            "outcomes": outcomes,
            "call_statuses": call_statuses,
            "decline_reasons": decline_reasons,
            "average_duration_seconds": round(avg_duration, 2),
            "average_duration_formatted": f"{int(avg_duration // 60)}m {int(avg_duration % 60)}s" if avg_duration > 0 else "0s",
            "total_call_attempts": total_attempts
        }

    except Exception as e:
        print(f"❌ Error in get_recordings_stats: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/test/presigned-url/{call_sid}", response_model=dict)
async def test_presigned_url(call_sid: str, db: AsyncSession = Depends(get_db)):
    """
    Test endpoint to verify presigned URL generation for a specific recording.
    Returns detailed information about the URL generation process.
    """
    try:
        # Get lead by call SID
        result = await db.execute(
            select(Lead).where(Lead.call_sid == call_sid)
        )
        lead = result.scalars().first()

        if not lead:
            raise HTTPException(status_code=404, detail=f"Recording not found for call_sid: {call_sid}")

        if not lead.recording_url:
            return {
                "status": "no_recording",
                "message": "No recording URL found in database for this call",
                "call_sid": call_sid,
                "recording_sid": lead.recording_sid,
                "s3_key": None
            }

        # Get S3 service
        s3_service = get_s3_service()

        # Generate presigned URL
        try:
            presigned_url = s3_service.get_file_url(
                lead.recording_url,
                expiration=3600,
                content_type='audio/wav'
            )

            if presigned_url:
                return {
                    "status": "success",
                    "message": "Presigned URL generated successfully",
                    "call_sid": call_sid,
                    "recording_sid": lead.recording_sid,
                    "s3_key": lead.recording_url,
                    "presigned_url": presigned_url,
                    "url_length": len(presigned_url),
                    "expires_in_seconds": 3600,
                    "content_type": "audio/wav",
                    "test_instructions": "Copy the presigned_url and paste it in a new browser tab to test if the audio file is accessible"
                }
            else:
                return {
                    "status": "error",
                    "message": "Failed to generate presigned URL (returned None)",
                    "call_sid": call_sid,
                    "s3_key": lead.recording_url
                }

        except Exception as url_error:
            import traceback
            return {
                "status": "error",
                "message": f"Exception while generating presigned URL: {str(url_error)}",
                "call_sid": call_sid,
                "s3_key": lead.recording_url,
                "traceback": traceback.format_exc()
            }

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"Unexpected error: {str(e)}",
            "traceback": traceback.format_exc()
        }


@router.get("/proxy/{call_sid}")
async def proxy_recording(call_sid: str, db: AsyncSession = Depends(get_db)):
    """
    Proxy recording through backend to bypass CORS issues
    """
    from fastapi.responses import Response
    import aiohttp

    try:
        # Get lead by call SID
        result = await db.execute(
            select(Lead).where(Lead.call_sid == call_sid)
        )
        lead = result.scalars().first()

        if not lead or not lead.recording_url:
            raise HTTPException(status_code=404, detail="Recording not found")

        # Get S3 service and generate presigned URL
        s3_service = get_s3_service()
        presigned_url = s3_service.get_file_url(lead.recording_url, expiration=3600)

        if not presigned_url:
            raise HTTPException(status_code=500, detail="Failed to generate S3 URL")

        print(f"🔗 Fetching from S3: {presigned_url[:100]}...")

        # Fetch from S3
        async with aiohttp.ClientSession() as session:
            async with session.get(presigned_url) as response:
                if response.status != 200:
                    print(f"❌ S3 fetch failed: {response.status}")
                    raise HTTPException(status_code=response.status, detail="Failed to fetch from S3")

                content = await response.read()
                print(f"✅ Fetched {len(content)} bytes from S3")

                # Return audio with proper headers
                return Response(
                    content=content,
                    media_type="audio/wav",
                    headers={
                        "Accept-Ranges": "bytes",
                        "Content-Length": str(len(content)),
                        "Cache-Control": "public, max-age=3600"
                    }
                )

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Proxy error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
