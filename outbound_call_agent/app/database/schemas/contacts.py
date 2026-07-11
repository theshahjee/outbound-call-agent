# app/schemas/contact_schema.py

from pydantic import BaseModel, EmailStr
from typing import Optional
from uuid import UUID
from datetime import datetime

class ContactBase(BaseModel):
    full_name: str
    home_phone: Optional[str] = None
    mobile_phone: Optional[str] = None
    email: Optional[str]
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None

class ContactCreate(ContactBase):
    pass

class ContactRead(ContactBase):
    id: UUID
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        orm_mode = True



class ContactUpdate(BaseModel):
    full_name: Optional[str] = None
    home_phone: Optional[str] = None
    mobile_phone: Optional[str] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
