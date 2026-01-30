"""Doctor-related API endpoints."""

from datetime import date, datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel, UUID4

from app.database import get_db
from app.models.doctor import Doctor
from app.models.slot import Slot

router = APIRouter()


class DoctorInfo(BaseModel):
    doctor_id: UUID4
    name: str
    specialization: str
    total_slots_today: int
    available_slots_today: int


class DoctorListResponse(BaseModel):
    doctors: list[DoctorInfo]


@router.get("/doctors", response_model=DoctorListResponse)
def list_doctors(db: Session = Depends(get_db)):
    """List all active doctors with today's slot statistics."""
    
    today = datetime.utcnow().date()
    
    doctors = db.query(Doctor).filter(Doctor.is_active == True).all()
    
    doctor_list = []
    
    for doctor in doctors:
        # Count total slots today
        total_slots = (
            db.query(Slot)
            .filter(Slot.doctor_id == doctor.id, Slot.date == today, Slot.is_active == True)
            .count()
        )
        
        # Count available slots (not at capacity)
        available_slots = (
            db.query(Slot)
            .filter(
                Slot.doctor_id == doctor.id,
                Slot.date == today,
                Slot.is_active == True,
                Slot.current_occupancy < Slot.hard_capacity
            )
            .count()
        )
        
        doctor_list.append(DoctorInfo(
            doctor_id=doctor.id,
            name=doctor.name,
            specialization=doctor.specialization or "General",
            total_slots_today=total_slots,
            available_slots_today=available_slots
        ))
    
    return DoctorListResponse(doctors=doctor_list)
