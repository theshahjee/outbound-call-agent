import uuid
from sqlalchemy.orm import Session
from sqlalchemy import select, update, func

from app.database.models.leads import Lead
from app.database.schemas.leads import LeadCreate, LeadRead


async def create_lead(db: Session, lead_data: LeadCreate) -> Lead:
    """
    Create a new lead entry.
    """
    lead = Lead(
        id=uuid.uuid4(),
        name=lead_data.name,
        phone=lead_data.phone,
        address=lead_data.address,
        post_code=lead_data.post_code,
        epc_rating=lead_data.epc_rating,
        universal_credit=lead_data.universal_credit,
        availability=lead_data.availability,
        recording=lead_data.recording,
    )
    db.add(lead)
    await db.commit()
    await db.refresh(lead)
    return lead


async def get_lead_by_id(db: Session, lead_id: str) -> Lead | None:
    """
    Get a lead by ID.
    """
    try:
        lead_uuid = uuid.UUID(lead_id)
    except ValueError:
        return None

    result = await db.execute(
        select(Lead).where(Lead.id == lead_uuid, Lead.deleted_at == None)
    )
    return result.scalars().first()


async def get_all_leads(db: Session) -> list[Lead]:
    """
    Get all leads.
    """
    result = await db.execute(select(Lead).where(Lead.deleted_at == None))
    return result.scalars().all()


async def update_lead(db: Session, lead_id: str, lead_data: dict) -> Lead | None:
    """
    Update an existing lead.
    """
    try:
        lead_uuid = uuid.UUID(lead_id)
    except ValueError:
        return None

    result = await db.execute(
        select(Lead).where(Lead.id == lead_uuid, Lead.deleted_at == None)
    )
    lead = result.scalars().first()
    if not lead:
        return None

    update_data = lead_data
    if not update_data:
        return None

    await db.execute(
        update(Lead)
        .where(Lead.id == lead_uuid)
        .values(**update_data)
    )
    await db.commit()
    await db.refresh(lead)
    return lead


async def delete_lead(db: Session, lead_id: str) -> bool:
    """
    Soft delete a lead (set deleted_at).
    """
    try:
        lead_uuid = uuid.UUID(lead_id)
    except ValueError:
        return False

    result = await db.execute(
        select(Lead).where(Lead.id == lead_uuid, Lead.deleted_at == None)
    )
    lead = result.scalars().first()
    if not lead:
        return False

    await db.execute(
        update(Lead)
        .where(Lead.id == lead_uuid)
        .values(deleted_at=func.now())
    )
    await db.commit()
    return True
