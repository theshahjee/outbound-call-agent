from fastapi import APIRouter, Depends, HTTPException, status, Body, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.contacts import Contact
from app.database.schemas.contacts import ContactCreate, ContactRead, ContactUpdate
from app.database.crud import contacts as crud_contacts
from app.database.models.base import get_db
from app.utils.import_contacts import import_contacts_from_csv


router = APIRouter(
    prefix="/contacts",
    tags=["Contacts"],
)


@router.post("/", response_model=ContactRead, status_code=status.HTTP_201_CREATED)
async def create_contact(contact: ContactCreate, db: AsyncSession = Depends(get_db)):
    """
    Create a new contact.
    """
    new_contact = await crud_contacts.create_contact(db, contact)
    return new_contact


@router.get("/{contact_id}", response_model=ContactRead)
async def get_contact(contact_id: str, db: AsyncSession = Depends(get_db)):
    """
    Retrieve a single contact by ID.
    """
    db_contact = await crud_contacts.get_contact_by_id(db, contact_id)
    if not db_contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return db_contact


@router.get("/", response_model=list[ContactRead])
async def list_contacts(db: AsyncSession = Depends(get_db)):
    """
    Retrieve all contacts.
    """
    return await crud_contacts.get_all_contacts(db)


@router.put("/{contact_id}", response_model=ContactRead)
async def update_contact(
    contact_id: str,
    contact_update: ContactUpdate = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Update an existing contact.
    """
    updated_contact = await crud_contacts.update_contact(db, contact_id, contact_update.dict(exclude_unset=True))
    if not updated_contact:
        raise HTTPException(status_code=404, detail="Contact not found or no changes provided")
    return updated_contact


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(contact_id: str, db: AsyncSession = Depends(get_db)):
    """
    Soft delete a contact by setting `deleted_at`.
    """
    success = await crud_contacts.delete_contact(db, contact_id)
    if not success:
        raise HTTPException(status_code=404, detail="Contact not found")
    return None


@router.post("/import")
async def import_contacts(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """
    Import contacts from uploaded CSV file.
    """
    try:
        # Save uploaded file temporarily
        file_path = f"/tmp/{file.filename}"
        with open(file_path, "wb") as buffer:
            buffer.write(await file.read())

        imported_count = await import_contacts_from_csv(db, file_path)
        return {"message": f"Imported {imported_count} contacts successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))