from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from datetime import datetime


class LeadBase(BaseModel):
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    post_code: Optional[str] = None
    epc_rating: Optional[int] = None
    universal_credit: Optional[str] = None
    availability: Optional[datetime] = None
    recording: Optional[str] = None


class LeadCreate(LeadBase):
    pass


class LeadRead(LeadBase):
    id: UUID
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        orm_mode = True


class LeadUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    post_code: Optional[str] = None
    epc_rating: Optional[int] = None
    universal_credit: Optional[str] = None
    availability: Optional[datetime] = None
    recording: Optional[str] = None
