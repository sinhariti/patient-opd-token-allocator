"""Slot-related API endpoints."""

from datetime import date, datetime, time as dt_time
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import TokenStatus
from app.models.slot import Slot
from app.models.doctor import Doctor
from app.models.token import Token
from app.schemas.slot import (
    SlotGenerateRequest,
    SlotGenerateResponse,
    SlotListResponse,
    SlotAvailability,
    SlotQuotaStatus,
    QuotaStatus
)
from app.config import settings

router = APIRouter()


@router.post("/slots/generate", response_model=SlotGenerateResponse)
def generate_slots(request: SlotGenerateRequest, db: Session = Depends(get_db)):
    """Generate daily slots for a doctor (admin endpoint)."""
    
    # Validate doctor exists
    doctor = db.query(Doctor).filter(Doctor.id == request.doctor_id).first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    
    capacity = request.capacity_per_slot
    
    # Calculate quotas based on percentages
    quota_priority_paid = int(capacity * settings.quota_priority_paid_percent / 100)
    quota_follow_up = int(capacity * settings.quota_follow_up_percent / 100)
    quota_online = int(capacity * settings.quota_online_percent / 100)
    quota_walk_in = int(capacity * settings.quota_walk_in_percent / 100)
    
    created_slots = []
    
    for time_slot in request.time_slots:
        # Parse time strings
        start_time = datetime.strptime(time_slot.start_time, "%H:%M").time()
        end_time = datetime.strptime(time_slot.end_time, "%H:%M").time()
        
        # Create slot
        slot = Slot(
            doctor_id=request.doctor_id,
            date=request.date,
            start_time=start_time,
            end_time=end_time,
            hard_capacity=capacity,
            current_occupancy=0,
            quota_priority_paid_reserved=quota_priority_paid,
            quota_follow_up_reserved=quota_follow_up,
            quota_online_reserved=quota_online,
            quota_walk_in_reserved=quota_walk_in
        )
        
        db.add(slot)
        created_slots.append(slot)
    
    db.commit()
    
    return SlotGenerateResponse(
        success=True,
        slots_created=len(created_slots),
        slot_ids=[s.id for s in created_slots]
    )


@router.get("/slots/available", response_model=SlotListResponse)
def get_available_slots(
    doctor_id: UUID,
    date: date,
    db: Session = Depends(get_db)
):
    """Get available slots for a doctor on a specific date."""
    
    # Validate doctor
    doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    
    # Get slots for this doctor and date
    slots = (
        db.query(Slot)
        .filter(
            Slot.doctor_id == doctor_id,
            Slot.date == date,
            Slot.is_active == True
        )
        .order_by(Slot.start_time.asc())
        .all()
    )
    
    slot_list = []
    
    for slot in slots:
        # Calculate flex availability
        total_quota_reserved = (
            slot.quota_priority_paid_reserved +
            slot.quota_follow_up_reserved +
            slot.quota_online_reserved +
            slot.quota_walk_in_reserved
        )
        
        total_quota_used = (
            slot.quota_priority_paid_used +
            slot.quota_follow_up_used +
            slot.quota_online_used +
            slot.quota_walk_in_used
        )
        
        flex_available = slot.hard_capacity - total_quota_reserved - (slot.current_occupancy - total_quota_used)
        
        # Count waitlist
        waitlist_count = (
            db.query(Token)
            .filter(Token.slot_id == slot.id, Token.status == TokenStatus.WAITLISTED)
            .count()
        )
        
        quota_status = SlotQuotaStatus(
            PRIORITY_PAID=QuotaStatus(
                reserved=slot.quota_priority_paid_reserved,
                used=slot.quota_priority_paid_used,
                available=slot.quota_priority_paid_reserved - slot.quota_priority_paid_used
            ),
            FOLLOW_UP=QuotaStatus(
                reserved=slot.quota_follow_up_reserved,
                used=slot.quota_follow_up_used,
                available=slot.quota_follow_up_reserved - slot.quota_follow_up_used
            ),
            ONLINE=QuotaStatus(
                reserved=slot.quota_online_reserved,
                used=slot.quota_online_used,
                available=slot.quota_online_reserved - slot.quota_online_used
            ),
            WALK_IN=QuotaStatus(
                reserved=slot.quota_walk_in_reserved,
                used=slot.quota_walk_in_used,
                available=slot.quota_walk_in_reserved - slot.quota_walk_in_used
            ),
            FLEX={"available": max(0, flex_available)}
        )
        
        slot_list.append(SlotAvailability(
            slot_id=slot.id,
            start_time=slot.start_time,
            end_time=slot.end_time,
            hard_capacity=slot.hard_capacity,
            current_occupancy=slot.current_occupancy,
            available_capacity=slot.hard_capacity - slot.current_occupancy,
            quota_status=quota_status,
            is_full=slot.current_occupancy >= slot.hard_capacity,
            waitlist_count=waitlist_count
        ))
    
    return SlotListResponse(
        doctor_id=doctor.id,
        doctor_name=doctor.name,
        date=date,
        slots=slot_list
    )
