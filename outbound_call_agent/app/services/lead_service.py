"""
Service for managing leads in database (Async version with enhanced error handling)
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from app.database.models.leads import Lead
from datetime import datetime
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)


class LeadService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_lead(self, call_sid: str) -> Lead:
        """Create a new lead record with error handling"""
        try:
            print(f"\n{'='*80}")
            print(f"🆕 CREATING NEW LEAD")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")

            # Check if lead already exists
            existing_lead = await self.get_lead_by_call_sid(call_sid)
            if existing_lead:
                print(f"⚠️ Lead already exists for call {call_sid}, returning existing")
                print(f"   Lead ID: {existing_lead.id}")
                print(f"{'='*80}\n")
                return existing_lead

            lead = Lead(call_sid=call_sid)
            self.db.add(lead)
            await self.db.commit()
            await self.db.refresh(lead)

            print(f"✅ LEAD CREATED SUCCESSFULLY")
            print(f"   Lead ID: {lead.id}")
            print(f"   Call SID: {call_sid}")
            print(f"   Created at: {lead.created_at}")
            print(f"{'='*80}\n")

            logger.info(f"Created lead record for call {call_sid}")
            return lead

        except IntegrityError as e:
            await self.db.rollback()
            print(f"⚠️ Integrity error (lead may already exist): {e}")
            # Try to fetch existing lead
            existing_lead = await self.get_lead_by_call_sid(call_sid)
            if existing_lead:
                return existing_lead
            raise

        except SQLAlchemyError as e:
            await self.db.rollback()
            print(f"❌ Database error creating lead: {e}")
            logger.error(f"Database error creating lead for {call_sid}: {e}")
            raise

        except Exception as e:
            await self.db.rollback()
            print(f"❌ Unexpected error creating lead: {e}")
            logger.error(f"Unexpected error creating lead for {call_sid}: {e}")
            raise

    async def get_lead_by_call_sid(self, call_sid: str) -> Optional[Lead]:
        """Get lead by call SID with error handling"""
        try:
            result = await self.db.execute(
                select(Lead).where(Lead.call_sid == call_sid)
            )
            lead = result.scalars().first()
            
            if lead:
                print(f"✅ Found lead for call {call_sid} (ID: {lead.id})")
            else:
                print(f"⚠️ No lead found for call {call_sid}")
            
            return lead

        except SQLAlchemyError as e:
            print(f"❌ Database error fetching lead: {e}")
            logger.error(f"Database error fetching lead for {call_sid}: {e}")
            return None

        except Exception as e:
            print(f"❌ Error in finalize_lead: {e}")
            logger.error(f"Error finalizing lead for {call_sid}: {e}")
            raise

    def _calculate_eligibility(self, lead: Lead) -> str:
        """
        Calculate eligibility status based on collected data.

        Based on ECO4 scheme requirements from prompt:
        - Must have benefits (Universal Credit, Pension Credit, etc.)
        - Must have boiler older than 10 years
        - Property type matters (house/flat)
        - Insulation status considered

        Returns: 'eligible', 'not_eligible', or 'pending' (not enough info)
        """
        has_benefits = lead.has_benefits
        boiler_age = lead.boiler_age_over_10

        # If we don't have critical info yet, status is pending
        if has_benefits is None or boiler_age is None:
            return 'pending'

        # Core eligibility: benefits + old boiler
        # If either is False, they're not eligible
        if has_benefits is False:
            return 'not_eligible'

        if boiler_age is False:
            return 'not_eligible'

        # Both are True - likely eligible
        if has_benefits is True and boiler_age is True:
            # Additional checks can be added here for property type, etc.
            # For now, if they have benefits and old boiler, they're eligible
            return 'eligible'

        # Default to pending if we reach here
        return 'pending'

    async def get_all_leads(self, limit: int = 100) -> list:
        """Get all leads with pagination"""
        try:
            result = await self.db.execute(
                select(Lead).order_by(Lead.created_at.desc()).limit(limit)
            )
            leads = result.scalars().all()
            print(f"✅ Retrieved {len(leads)} leads")
            return leads

        except SQLAlchemyError as e:
            print(f"❌ Database error fetching all leads: {e}")
            logger.error(f"Database error fetching all leads: {e}")
            return []

        except Exception as e:
            print(f"❌ Unexpected error fetching all leads: {e}")
            logger.error(f"Unexpected error fetching all leads: {e}")
            return []

    async def get_leads_by_outcome(self, outcome: str) -> list:
        """Get leads filtered by outcome"""
        try:
            result = await self.db.execute(
                select(Lead).where(Lead.call_outcome == outcome)
            )
            leads = result.scalars().all()
            print(f"✅ Retrieved {len(leads)} leads with outcome '{outcome}'")
            return leads

        except SQLAlchemyError as e:
            print(f"❌ Database error fetching leads by outcome: {e}")
            logger.error(f"Database error fetching leads by outcome {outcome}: {e}")
            return []

        except Exception as e:
            print(f"❌ Unexpected error fetching leads by outcome: {e}")
            logger.error(f"Unexpected error fetching leads by outcome {outcome}: {e}")
            return []

    async def get_eligible_leads(self) -> list:
        """Get all eligible leads"""
        try:
            result = await self.db.execute(
                select(Lead).where(Lead.eligibility_status == 'eligible')
            )
            leads = result.scalars().all()
            print(f"✅ Retrieved {len(leads)} eligible leads")
            return leads

        except SQLAlchemyError as e:
            print(f"❌ Database error fetching eligible leads: {e}")
            logger.error(f"Database error fetching eligible leads: {e}")
            return []

        except Exception as e:
            print(f"❌ Unexpected error fetching eligible leads: {e}")
            logger.error(f"Unexpected error fetching eligible leads: {e}")
            return []

    async def update_lead(self, call_sid: str, data: Dict[str, Any]) -> Optional[Lead]:
        """Update lead with new information and robust error handling"""
        try:
            print(f"\n{'='*80}")
            print(f"📝 UPDATING LEAD")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")
            print(f"   Data to update: {list(data.keys())}")

            lead = await self.get_lead_by_call_sid(call_sid)

            if not lead:
                print(f"⚠️ Lead not found for call {call_sid}, creating new one")
                lead = await self.create_lead(call_sid)

            # Update only fields that exist and have values
            updated_fields = []
            for key, value in data.items():
                if hasattr(lead, key) and value is not None:
                    setattr(lead, key, value)
                    updated_fields.append(f"{key}={value}")

            if updated_fields:
                lead.updated_at = datetime.utcnow()
                await self.db.commit()
                await self.db.refresh(lead)

                print(f"✅ LEAD UPDATED SUCCESSFULLY")
                print(f"   Lead ID: {lead.id}")
                print(f"   Call SID: {call_sid}")
                print(f"   Updated fields:")
                for field in updated_fields:
                    print(f"      - {field}")
                print(f"{'='*80}\n")

                logger.info(f"Updated lead {call_sid}: {updated_fields}")
            else:
                print(f"⚠️ No valid fields to update for lead {call_sid}")
                print(f"{'='*80}\n")

            return lead

        except SQLAlchemyError as e:
            await self.db.rollback()
            print(f"❌ Database error updating lead: {e}")
            logger.error(f"Database error updating lead for {call_sid}: {e}")
            raise

        except Exception as e:
            await self.db.rollback()
            print(f"❌ Unexpected error updating lead: {e}")
            logger.error(f"Unexpected error updating lead for {call_sid}: {e}")
            raise

    async def save_customer_info(
        self,
        call_sid: str,
        full_name: str = None,
        phone: str = None,
        address: str = None,
        postcode: str = None,
        email: str = None
    ) -> Optional[Lead]:
        """Save customer contact information"""
        try:
            print(f"\n{'='*80}")
            print(f"💾 SAVING CUSTOMER INFO")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")

            data = {
                k: v for k, v in {
                    'full_name': full_name,
                    'phone': phone,
                    'address': address,
                    'postcode': postcode,
                    'email': email
                }.items() if v is not None and v != ""
            }

            if not data:
                print(f"⚠️ No customer info provided to save for {call_sid}")
                print(f"{'='*80}\n")
                return await self.get_lead_by_call_sid(call_sid)

            print(f"   Fields: {list(data.keys())}")
            print(f"{'='*80}\n")

            return await self.update_lead(call_sid, data)

        except Exception as e:
            print(f"❌ Error in save_customer_info: {e}")
            logger.error(f"Error saving customer info for {call_sid}: {e}")
            raise

    async def save_eligibility_data(
        self,
        call_sid: str,
        has_benefits: bool = None,
        boiler_age_over_10: bool = None,
        has_insulation: bool = None,
        property_type: str = None,
        property_subtype: str = None,
        homeowner_status: str = None,
        landlord_type: str = None
    ) -> Optional[Lead]:
        """Save eligibility information and update eligibility status in real-time"""
        try:
            print(f"\n{'='*80}")
            print(f"✅ SAVING ELIGIBILITY DATA")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")

            data = {
                k: v for k, v in {
                    'has_benefits': has_benefits,
                    'boiler_age_over_10': boiler_age_over_10,
                    'has_insulation': has_insulation,
                    'property_type': property_type,
                    'property_subtype': property_subtype,
                    'homeowner_status': homeowner_status,
                    'landlord_type': landlord_type
                }.items() if v is not None
            }

            if not data:
                print(f"⚠️ No eligibility data provided to save for {call_sid}")
                print(f"{'='*80}\n")
                return await self.get_lead_by_call_sid(call_sid)

            print(f"   Fields: {list(data.keys())}")

            # First update the lead with new eligibility data
            lead = await self.update_lead(call_sid, data)

            if not lead:
                print(f"❌ Failed to update lead for {call_sid}")
                return None

            # Now calculate eligibility status based on the updated lead
            eligibility = self._calculate_eligibility(lead)

            # Update eligibility status if it changed
            if lead.eligibility_status != eligibility:
                lead.eligibility_status = eligibility
                lead.updated_at = datetime.utcnow()
                await self.db.commit()
                await self.db.refresh(lead)

                print(f"\n{'='*80}")
                print(f"🎯 ELIGIBILITY STATUS CALCULATED")
                print(f"{'='*80}")
                print(f"   Call SID: {call_sid}")
                print(f"   Lead ID: {lead.id}")
                print(f"   Status: {eligibility}")
                print(f"{'='*80}\n")

            return lead

        except Exception as e:
            print(f"❌ Error in save_eligibility_data: {e}")
            logger.error(f"Error saving eligibility for {call_sid}: {e}")
            raise

    async def save_survey_info(
        self,
        call_sid: str,
        wants_survey: bool = None,
        preferred_date: str = None,
        consent_given: bool = None
    ) -> Optional[Lead]:
        """Save survey booking information"""
        try:
            print(f"\n{'='*80}")
            print(f"📅 SAVING SURVEY INFO")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")

            data = {
                k: v for k, v in {
                    'wants_survey': wants_survey,
                    'preferred_date': preferred_date,
                    'consent_given': consent_given
                }.items() if v is not None
            }

            if not data:
                print(f"⚠️ No survey info provided to save for {call_sid}")
                print(f"{'='*80}\n")
                return await self.get_lead_by_call_sid(call_sid)

            print(f"   Wants Survey: {wants_survey}")
            print(f"   Preferred Date: {preferred_date}")
            print(f"   Consent Given: {consent_given}")
            print(f"{'='*80}\n")

            return await self.update_lead(call_sid, data)

        except Exception as e:
            print(f"❌ Error in save_survey_info: {e}")
            logger.error(f"Error saving survey info for {call_sid}: {e}")
            raise

    async def update_call_status(
        self,
        call_sid: str,
        status: str,
        reason: str = None
    ) -> Optional[Lead]:
        """
        Update call status with comprehensive logging.

        Status options:
        - initiated: Call has been initiated
        - ringing: Phone is ringing
        - answered: Customer picked up
        - in_progress: Call in progress (streaming)
        - completed: Call completed successfully
        - failed: Call failed (network/system error)
        - no_answer: Customer didn't pick up
        - busy: Customer's line was busy
        - declined: Customer declined/hung up
        """
        try:
            print(f"\n{'='*80}")
            print(f"📞 UPDATING CALL STATUS")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")
            print(f"   Status: {status}")
            print(f"   Reason: {reason if reason else 'N/A'}")

            data = {
                'call_status': status,
                'call_status_reason': reason,
                'call_status_updated_at': datetime.utcnow()
            }

            result = await self.update_lead(call_sid, data)

            if result:
                print(f"✅ CALL STATUS UPDATED")
                print(f"   Lead ID: {result.id}")
                print(f"   New status: {status}")
                print(f"{'='*80}\n")
                logger.info(f"Call status updated for {call_sid}: {status} - {reason}")

            return result

        except Exception as e:
            print(f"❌ Error in update_call_status: {e}")
            logger.error(f"Error updating call status for {call_sid}: {e}")
            raise

    async def finalize_lead(
        self,
        call_sid: str,
        call_outcome: str,
        call_duration: int = None
    ) -> Optional[Lead]:
        """Finalize lead with call outcome"""
        try:
            print(f"\n{'='*80}")
            print(f"🏁 FINALIZING LEAD")
            print(f"{'='*80}")
            print(f"   Call SID: {call_sid}")
            print(f"   Outcome: {call_outcome}")
            print(f"   Duration: {call_duration}s")

            data = {
                'call_outcome': call_outcome,
                'call_duration': call_duration
            }

            result = await self.update_lead(call_sid, data)

            if result:
                print(f"✅ LEAD FINALIZED SUCCESSFULLY")
                print(f"   Lead ID: {result.id}")
                print(f"   Call SID: {call_sid}")
                print(f"   Final outcome: {call_outcome}")
                print(f"{'='*80}\n")

            return result

        except Exception as e:
            print