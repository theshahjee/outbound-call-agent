import uuid
from sqlalchemy.orm import Session
from sqlalchemy import select, update, func

from app.database.models.contacts import Contact
from app.database.schemas.contacts import ContactCreate, ContactRead


async def create_contact(db: Session, contact_data: ContactCreate) -> Contact:
    """
    Create a new contact entry.
    """
    contact = Contact(
        id=uuid.uuid4(),
        full_name=contact_data.full_name,
        home_phone=contact_data.home_phone,
        mobile_phone=contact_data.mobile_phone,
        email=contact_data.email,
        address=contact_data.address,
        city=contact_data.city,
        state=contact_data.state
    )
    db.add(contact)
    await db.commit()
    await db.refresh(contact)
    return contact


async def get_contact_by_id(db: Session, contact_id: str) -> Contact | None:
    """
    Get a contact by ID.
    """
    try:
        contact_uuid = uuid.UUID(contact_id)
    except ValueError:
        return None

    result = await db.execute(
        select(Contact).where(Contact.id == contact_uuid, Contact.deleted_at == None)
    )
    return result.scalars().first()


async def get_all_contacts(db: Session) -> list[Contact]:
    """
    Get all contacts.
    """
    result = await db.execute(select(Contact).where(Contact.deleted_at == None))
    return result.scalars().all()


async def update_contact(db: Session, contact_id: str, contact_data: dict) -> Contact | None:
    """
    Update an existing contact.
    """
    try:
        contact_uuid = uuid.UUID(contact_id)
    except ValueError:
        return None

    result = await db.execute(
        select(Contact).where(Contact.id == contact_uuid, Contact.deleted_at == None)
    )
    contact = result.scalars().first()
    if not contact:
        return None

    update_data = contact_data
    if not update_data:
        return None

    await db.execute(
        update(Contact)
        .where(Contact.id == contact_uuid)
        .values(**update_data)
    )
    await db.commit()
    await db.refresh(contact)
    return contact


async def delete_contact(db: Session, contact_id: str) -> bool:
    """
    Soft delete a contact (set deleted_at).
    """
    try:
        contact_uuid = uuid.UUID(contact_id)
    except ValueError:
        return False

    result = await db.execute(
        select(Contact).where(Contact.id == contact_uuid, Contact.deleted_at == None)
    )
    contact = result.scalars().first()
    if not contact:
        return False

    await db.execute(
        update(Contact)
        .where(Contact.id == contact_uuid)
        .values(deleted_at=func.now())
    )
    await db.commit()
    return True
