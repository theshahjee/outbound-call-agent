"""
Database models for call leads
"""
from sqlalchemy import Column, String, DateTime, Boolean, Text, Integer
from datetime import datetime
from app.database.models.base import Base

class Lead(Base):
    __tablename__ = "leads"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    call_sid = Column(String(50), unique=True, index=True)
    
    # Customer Information
    full_name = Column(String(100))
    phone = Column(String(20))
    address = Column(Text)
    postcode = Column(String(20))
    email = Column(String(100), nullable=True)
    
    # Eligibility Information
    has_benefits = Column(Boolean, nullable=True)
    boiler_age_over_10 = Column(Boolean, nullable=True)
    has_insulation = Column(Boolean, nullable=True)
    property_type = Column(String(50), nullable=True)  # house/flat
    property_subtype = Column(String(50), nullable=True)  # detached/semi/terraced
    homeowner_status = Column(String(50), nullable=True)  # owner/renter
    landlord_type = Column(String(50), nullable=True)  # private/council
    
    # Survey Information
    wants_survey = Column(Boolean, default=False)
    preferred_date = Column(String(100), nullable=True)
    consent_given = Column(Boolean, default=False)
    
    # Call Metadata
    call_outcome = Column(String(50))  # completed/declined/error
    decline_reason = Column(Text, nullable=True)  # Reason why call was declined
    call_duration = Column(Integer, nullable=True)  # in seconds
    eligibility_status = Column(String(50), nullable=True)  # eligible/not_eligible/unknown

    # Call Status Tracking
    call_status = Column(String(50), default='initiated')  # initiated/ringing/answered/in_progress/completed/failed/no_answer/busy/declined
    call_status_reason = Column(Text, nullable=True)  # Detailed reason for the call status
    call_status_updated_at = Column(DateTime, nullable=True)  # Last time call status was updated

    # Recording and Transcript URLs (S3)
    recording_url = Column(Text, nullable=True)  # S3 URL to WAV recording
    recording_sid = Column(String(50), nullable=True)  # Twilio recording SID
    transcript_url = Column(Text, nullable=True)  # S3 URL to transcript
    transcript_text = Column(Text, nullable=True)  # Full transcript text

    # Call Attempts
    call_attempts = Column(Integer, default=1)  # Number of times this lead was called
    last_call_attempt = Column(DateTime, nullable=True)  # Last attempt timestamp

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<Lead {self.full_name} - {self.call_sid}>"