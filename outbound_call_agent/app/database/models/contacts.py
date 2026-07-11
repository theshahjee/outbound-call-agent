import uuid
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import Column, String, DateTime, func
from app.database.models import Base

class Contact(Base):
    __tablename__ = "contacts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(String(255), nullable=False, index=True)
    street = Column(String(255), nullable=True)
    city = Column(String(255), nullable=True)
    postal_code = Column(String(255), nullable=True)
    phone_number = Column(String(255), nullable=True)
    original_postcode = Column(String(255), nullable=True)
    cleaned_postcode = Column(String(255), nullable=True)
    is_valid = Column(String(255), nullable=True)
    status = Column(String(255), nullable=True)
    current_energy_rating = Column(String(255), nullable=True)
    potential_energy_rating = Column(String(255), nullable=True)
    current_energy_efficiency = Column(String(255), nullable=True)
    potential_energy_efficiency = Column(String(255), nullable=True)
    property_type = Column(String(255), nullable=True)
    address = Column(String(255), nullable=True)
    post_town = Column(String(255), nullable=True)
    co2_emissions_current = Column(String(255), nullable=True)
    co2_emissions_potential = Column(String(255), nullable=True)
    total_floor_area = Column(String(255), nullable=True)
    construction_age_band = Column(String(255), nullable=True)
    walls_description = Column(String(255), nullable=True)
    roof_description = Column(String(255), nullable=True)
    main_heat_description = Column(String(255), nullable=True)
    lodgement_date = Column(String(255), nullable=True)
    matched_address = Column(String(255), nullable=True)
    error = Column(String(255), nullable=True)

    home_phone = Column(String(255), nullable=True)
    mobile_phone = Column(String(255), nullable=True)
    email = Column(String(255), unique=True, nullable=True, index=True)

    # Call tracking
    call_status = Column(String(50), default='pending')  # pending, in_progress, completed, failed
    last_call_attempt = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return f"<Contact(id={self.id}, full_name='{self.full_name}', email='{self.email}')>"
