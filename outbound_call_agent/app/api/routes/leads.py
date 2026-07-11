"""
API routes for lead management
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database.models.base import get_db
from app.services.lead_service import LeadService

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get("/", response_model=List[dict])
async def get_all_leads(
    limit: int = 100,
    outcome: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Get all leads with optional filtering."""
    try:
        print(f"\n{'='*80}")
        print(f"📋 GET ALL LEADS REQUEST")
        print(f"{'='*80}")
        print(f"   Limit: {limit}")
        print(f"   Outcome filter: {outcome if outcome else 'None'}")

        lead_service = LeadService(db)

        if outcome:
            leads = await lead_service.get_leads_by_outcome(outcome)
        else:
            leads = await lead_service.get_all_leads(limit)

        print(f"   Found {len(leads)} leads")
        print(f"{'='*80}\n")

        return [
            {
                "id": lead.id,
                "call_sid": lead.call_sid,
                "full_name": lead.full_name,
                "phone": lead.phone,
                "address": lead.address,
                "postcode": lead.postcode,
                "email": lead.email,
                # Eligibility fields
                "eligibility_status": lead.eligibility_status,
                "has_benefits": lead.has_benefits,
                "boiler_age_over_10": lead.boiler_age_over_10,
                "has_insulation": lead.has_insulation,
                "property_type": lead.property_type,
                "property_subtype": lead.property_subtype,
                "homeowner_status": lead.homeowner_status,
                "landlord_type": lead.landlord_type,
                # Survey fields
                "wants_survey": lead.wants_survey,
                "preferred_date": lead.preferred_date,
                "consent_given": lead.consent_given,
                # Call metadata
                "call_outcome": lead.call_outcome,
                "decline_reason": lead.decline_reason,
                "call_duration": lead.call_duration,
                # Call status tracking (NEW)
                "call_status": lead.call_status,
                "call_status_reason": lead.call_status_reason,
                "call_status_updated_at": lead.call_status_updated_at.isoformat() if lead.call_status_updated_at else None,
                # Recording and Transcript
                "recording_url": lead.recording_url,
                "recording_sid": lead.recording_sid,
                "transcript_url": lead.transcript_url,
                "created_at": lead.created_at.isoformat() if lead.created_at else None,
                "updated_at": lead.updated_at.isoformat() if lead.updated_at else None
            }
            for lead in leads
        ]

    except Exception as e:
        print(f"❌ Error in get_all_leads endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/eligible", response_model=dict)
async def get_eligible_leads(db: AsyncSession = Depends(get_db)):
    """Get all eligible leads."""
    try:
        lead_service = LeadService(db)
        leads = await lead_service.get_eligible_leads()

        return {
            "count": len(leads),
            "leads": [
                {
                    "id": lead.id,
                    "call_sid": lead.call_sid,
                    "full_name": lead.full_name,
                    "phone": lead.phone,
                    "address": lead.address,
                    "postcode": lead.postcode,
                    "email": lead.email,
                    # Eligibility fields
                    "eligibility_status": lead.eligibility_status,
                    "has_benefits": lead.has_benefits,
                    "boiler_age_over_10": lead.boiler_age_over_10,
                    "has_insulation": lead.has_insulation,
                    "property_type": lead.property_type,
                    "property_subtype": lead.property_subtype,
                    "homeowner_status": lead.homeowner_status,
                    "landlord_type": lead.landlord_type,
                    # Survey fields
                    "wants_survey": lead.wants_survey,
                    "preferred_date": lead.preferred_date,
                    "consent_given": lead.consent_given,
                    # Metadata
                    "call_outcome": lead.call_outcome,
                    "decline_reason": lead.decline_reason,
                    "call_duration": lead.call_duration,
                    # Recording and Transcript
                    "recording_url": lead.recording_url,
                    "recording_sid": lead.recording_sid,
                    "transcript_url": lead.transcript_url,
                    "created_at": lead.created_at.isoformat() if lead.created_at else None,
                    "updated_at": lead.updated_at.isoformat() if lead.updated_at else None
                }
                for lead in leads
            ]
        }

    except Exception as e:
        print(f"❌ Error in get_eligible_leads endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/{call_sid}", response_model=dict)
async def get_lead_by_call_sid(call_sid: str, db: AsyncSession = Depends(get_db)):
    """Get detailed lead information by call SID."""
    try:
        lead_service = LeadService(db)
        lead = await lead_service.get_lead_by_call_sid(call_sid)

        if not lead:
            raise HTTPException(status_code=404, detail=f"Lead not found for call_sid: {call_sid}")
        
        return {
            "id": lead.id,
            "call_sid": lead.call_sid,
            "full_name": lead.full_name,
            "phone": lead.phone,
            "address": lead.address,
            "postcode": lead.postcode,
            "email": lead.email,
            "has_benefits": lead.has_benefits,
            "boiler_age_over_10": lead.boiler_age_over_10,
            "has_insulation": lead.has_insulation,
            "property_type": lead.property_type,
            "property_subtype": lead.property_subtype,
            "homeowner_status": lead.homeowner_status,
            "landlord_type": lead.landlord_type,
            "wants_survey": lead.wants_survey,
            "preferred_date": lead.preferred_date,
            "consent_given": lead.consent_given,
            "eligibility_status": lead.eligibility_status,
            "call_outcome": lead.call_outcome,
            "decline_reason": lead.decline_reason,
            "call_duration": lead.call_duration,
            "recording_url": lead.recording_url,
            "recording_sid": lead.recording_sid,
            "transcript_url": lead.transcript_url,
            "created_at": lead.created_at.isoformat() if lead.created_at else None,
            "updated_at": lead.updated_at.isoformat() if lead.updated_at else None
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error in get_lead_by_call_sid endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/stats/summary", response_model=dict)
async def get_lead_stats(db: AsyncSession = Depends(get_db)):
    """Get summary statistics of all leads."""
    try:
        lead_service = LeadService(db)
        all_leads = await lead_service.get_all_leads(limit=10000)
        eligible_leads = await lead_service.get_eligible_leads()

        # Calculate statistics
        total_leads = len(all_leads)
        total_eligible = len(eligible_leads)
        
        # Count by outcome
        outcomes = {}
        for lead in all_leads:
            outcome = lead.call_outcome or 'unknown'
            outcomes[outcome] = outcomes.get(outcome, 0) + 1

        # Count by eligibility
        eligibility_counts = {
            'eligible': 0,
            'not_eligible': 0,
            'pending': 0,
            'unknown': 0
        }
        for lead in all_leads:
            status = lead.eligibility_status or 'unknown'
            if status not in eligibility_counts:
                eligibility_counts[status] = 0
            eligibility_counts[status] += 1

        # Count wanting survey
        wants_survey_count = sum(1 for lead in all_leads if lead.wants_survey)

        # Count decline reasons
        decline_reasons = {}
        for lead in all_leads:
            if lead.decline_reason:
                reason = lead.decline_reason
                decline_reasons[reason] = decline_reasons.get(reason, 0) + 1

        return {
            "total_leads": total_leads,
            "eligible_leads": total_eligible,
            "wants_survey": wants_survey_count,
            "outcomes": outcomes,
            "eligibility_breakdown": eligibility_counts,
            "decline_reasons": decline_reasons
        }

    except Exception as e:
        print(f"❌ Error in get_lead_stats endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.delete("/{call_sid}")
async def delete_lead(call_sid: str, db: AsyncSession = Depends(get_db)):
    """Delete a lead by call SID (admin only)."""
    try:
        lead_service = LeadService(db)
        lead = await lead_service.get_lead_by_call_sid(call_sid)

        if not lead:
            raise HTTPException(status_code=404, detail=f"Lead not found for call_sid: {call_sid}")

        await db.delete(lead)
        await db.commit()

        return {
            "message": f"Lead {call_sid} deleted successfully",
            "deleted_lead_id": lead.id
        }

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        print(f"❌ Error in delete_lead endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")