"""Token-related API endpoints."""

from datetime import datetime, timedelta
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import TokenStatus, PatientType
from app.models.token import Token
from app.models.slot import Slot
from app.models.doctor import Doctor
from app.schemas.token import (
    TokenRequest,
    TokenResponse,
    TokenAllocationResponse,
    EmergencyRequest,
    EmergencyInsertionResponse,
    DisplacedPatient,
    TokenStatusResponse,
    CheckInResponse,
    CancellationRequest,
    CancellationResponse,
    PromotedPatient
)
from app.services.allocation import TokenAllocator
from app.services.waitlist import WaitlistService
from app.services.reallocation import ReallocationService
from app.services.priority import calculate_priority_score
from app.utils.exceptions import (
    DuplicateBookingError,
    SlotFullError,
    CheckInWindowError
)
from app.utils.cache import cache_manager
from app.utils.token_generator import generate_token_number
from app.config import settings

router = APIRouter()


@router.post("/tokens/request", response_model=TokenAllocationResponse,status_code=status.HTTP_200_OK)
def request_token(request: TokenRequest, db: Session = Depends(get_db)):
    """
    Request a new token allocation.
    
    Tries preferred slot, then alternative slots, then waitlist.
    """
    allocator = TokenAllocator(db)
    waitlist_service = WaitlistService(db)
    
    # Check for duplicate bookings
    existing = (
        db.query(Token)
        .join(Slot)
        .filter(
            Token.patient_id == request.patient_id,
            Slot.doctor_id == request.doctor_id,
            Slot.date >= datetime.utcnow().date(),
            Token.status.in_([TokenStatus.ALLOCATED, TokenStatus.WAITLISTED, TokenStatus.EMERGENCY_QUEUE])
        )
        .first()
    )
    
    if existing:
        raise DuplicateBookingError("Patient already has an active token for this doctor")
    
    # Try preferred slot
    try:
        token = allocator.allocate_token(
            patient_id=request.patient_id,
            slot_id=request.preferred_slot_id,
            patient_type=request.patient_type,
            urgency_modifier=request.urgency_modifier
        )
        
        # Get doctor and slot info for response
        slot = db.query(Slot).filter(Slot.id == token.slot_id).first()
        doctor = db.query(Doctor).filter(Doctor.id == slot.doctor_id).first()
        
        return TokenAllocationResponse(
            success=True,
            token=TokenResponse(
                token_id=token.id,
                token_number=token.token_number,
                slot_id=token.slot_id,
                doctor_name=doctor.name,
                slot_time=datetime.combine(slot.date, slot.start_time),
                status=token.status,
                position_in_slot=token.position_in_slot,
                estimated_consultation_time=token.estimated_consultation_time,
                priority_score=float(token.priority_score)
            )
        )
    
    except (SlotFullError, QuotaExceededError):
        # Try alternative slots
        alternative_slots = allocator.find_alternative_slots(
            request.preferred_slot_id,
            request.patient_type,
            window_hours=2
        )
        
        if alternative_slots:
            # Allocate to first alternative
            alt_slot = alternative_slots[0]
            token = allocator.allocate_token(
                patient_id=request.patient_id,
                slot_id=alt_slot.id,
                patient_type=request.patient_type,
                urgency_modifier=request.urgency_modifier
            )
            
            doctor = db.query(Doctor).filter(Doctor.id == alt_slot.doctor_id).first()
            
            return TokenAllocationResponse(
                success=True,
                message="Preferred slot full. Allocated to adjacent slot.",
                token=TokenResponse(
                    token_id=token.id,
                    token_number=token.token_number,
                    slot_id=token.slot_id,
                    doctor_name=doctor.name,
                    slot_time=datetime.combine(alt_slot.date, alt_slot.start_time),
                    status=token.status,
                    position_in_slot=token.position_in_slot,
                    estimated_consultation_time=token.estimated_consultation_time,
                    priority_score=float(token.priority_score)
                ),
                preferred_slot_id=request.preferred_slot_id,
                allocated_slot_id=alt_slot.id
            )
        
        # All slots full - add to waitlist
        slot = db.query(Slot).filter(Slot.id == request.preferred_slot_id).first()
        doctor = db.query(Doctor).filter(Doctor.id == slot.doctor_id).first()
        slot_datetime = datetime.combine(slot.date, slot.start_time)
        
        priority_score = calculate_priority_score(
            request.patient_type,
            datetime.utcnow(),
            slot_datetime,
            request.urgency_modifier
        )
        
        redis_client = cache_manager.get_redis_client()
        token_number = generate_token_number(doctor.id, slot.date, redis_client)
        token_number = f"{token_number[:13]}-W{token_number[14:]}"  # Mark as waitlist
        
        token = waitlist_service.add_to_waitlist(
            patient_id=request.patient_id,
            slot_id=request.preferred_slot_id,
            patient_type=request.patient_type,
            priority_score=priority_score,
            token_number=token_number,
            urgency_modifier=request.urgency_modifier
        )
        
        waitlist_pos = waitlist_service.get_waitlist_position(token.id)
        estimated_promotion = waitlist_service.estimate_promotion_time(slot.id, waitlist_pos)
        
        return TokenAllocationResponse(
            success=True,
            message="All slots full. Added to waitlist.",
            token=TokenResponse(
                token_id=token.id,
                token_number=token.token_number,
                slot_id=token.slot_id,
                doctor_name=doctor.name,
                slot_time=slot_datetime,
                status=token.status,
                priority_score=float(token.priority_score),
                waitlist_position=waitlist_pos,
                estimated_promotion_time=estimated_promotion
            )
        )


@router.post("/tokens/emergency", response_model=EmergencyInsertionResponse)
def insert_emergency(request: EmergencyRequest, db: Session = Depends(get_db)):
    """Insert emergency patient with high priority."""
    reallocation_service = ReallocationService(db)
    
    result = reallocation_service.insert_emergency(
        patient_id=request.patient_id,
        doctor_id=request.doctor_id,
        urgency_level=request.urgency_level
    )
    
    token = result["emergency_token"]
    slot = db.query(Slot).filter(Slot.id == token.slot_id).first()
    doctor = db.query(Doctor).filter(Doctor.id == slot.doctor_id).first()
    
    displaced_list = [
        DisplacedPatient(
            token_id=d["token_id"],
            patient_id=d["patient_id"],
            old_slot_time=d["old_slot_time"],
            new_slot_time=d.get("new_slot_time"),
            notification_sent=True
        )
        for d in result["displaced_tokens"]
    ]
    
    return EmergencyInsertionResponse(
        success=True,
        token=TokenResponse(
            token_id=token.id,
            token_number=token.token_number,
            slot_id=token.slot_id,
            doctor_name=doctor.name,
            slot_time=datetime.combine(slot.date, slot.start_time),
            status=token.status,
            position_in_slot=token.position_in_slot,
            estimated_consultation_time=token.estimated_consultation_time,
            priority_score=float(token.priority_score)
        ),
        displaced_patients=displaced_list
    )


@router.get("/tokens/{token_id}/status", response_model=TokenStatusResponse)
def get_token_status(token_id: UUID, db: Session = Depends(get_db)):
    """Get current status and position of a token."""
    token = db.query(Token).filter(Token.id == token_id).first()
    if not token:
        raise HTTPException(status_code=404, detail="Token not found")
    
    slot = db.query(Slot).filter(Slot.id == token.slot_id).first()
    slot_time = datetime.combine(slot.date, slot.start_time)
    
    # Calculate check-in eligibility
    now = datetime.utcnow()
    check_in_window_start = slot_time - timedelta(minutes=settings.check_in_window_minutes)
    check_in_window_end = slot_time + timedelta(minutes=settings.late_check_in_allowed_minutes)
    
    if token.check_in_at:
        check_in_status = "CHECKED_IN"
        can_check_in = False
    elif now < check_in_window_start:
        check_in_status = "TOO_EARLY"
        can_check_in = False
    elif now > check_in_window_end:
        check_in_status = "TOO_LATE"
        can_check_in = False
    else:
        check_in_status = "NOT_CHECKED_IN"
        can_check_in = True
    
    # Calculate patients ahead
    patients_ahead = None
    estimated_wait_minutes = None
    
    if token.status == TokenStatus.ALLOCATED and token.position_in_slot:
        patients_ahead = token.position_in_slot - 1
        estimated_wait_minutes = patients_ahead * 10
    
    return TokenStatusResponse(
        token_id=token.id,
        token_number=token.token_number,
        status=token.status,
        patient_type=token.patient_type,
        slot_time=slot_time,
        position_in_slot=token.position_in_slot,
        estimated_consultation_time=token.estimated_consultation_time,
        patients_ahead=patients_ahead,
        estimated_wait_minutes=estimated_wait_minutes,
        check_in_status=check_in_status,
        can_check_in=can_check_in
    )


@router.post("/tokens/{token_id}/checkin", response_model=CheckInResponse)
def check_in_token(token_id: UUID, db: Session = Depends(get_db)):
    """Mark patient as checked in."""
    token = db.query(Token).filter(Token.id == token_id).first()
    if not token:
        raise HTTPException(status_code=404, detail="Token not found")
    
    if token.status != TokenStatus.ALLOCATED:
        raise HTTPException(status_code=400, detail="Only allocated tokens can check in")
    
    if token.check_in_at:
        raise HTTPException(status_code=400, detail="Already checked in")
    
    slot = db.query(Slot).filter(Slot.id == token.slot_id).first()
    slot_time = datetime.combine(slot.date, slot.start_time)
    
    now = datetime.utcnow()
    check_in_window_start = slot_time - timedelta(minutes=settings.check_in_window_minutes)
    check_in_window_end = slot_time + timedelta(minutes=settings.late_check_in_allowed_minutes)
    
    if now < check_in_window_start:
        raise CheckInWindowError("Too early to check in")
    
    if now > check_in_window_end:
        raise CheckInWindowError("Too late to check in")
    
    # Mark as checked in
    token.check_in_at = now
    db.commit()
    
    # Calculate actual position based on checked-in patients
    checked_in_tokens = (
        db.query(Token)
        .filter(
            Token.slot_id == token.slot_id,
            Token.status == TokenStatus.ALLOCATED,
            Token.check_in_at != None
        )
        .order_by(Token.check_in_at.asc())
        .all()
    )
    
    actual_position = len([t for t in checked_in_tokens if t.check_in_at <= token.check_in_at])
    estimated_wait = (actual_position - 1) * 10
    
    return CheckInResponse(
        success=True,
        token_id=token.id,
        check_in_at=token.check_in_at,
        actual_position=actual_position,
        estimated_wait_minutes=estimated_wait,
        message="Check-in successful. Please wait for your turn."
    )


@router.patch("/tokens/{token_id}/cancel", response_model=CancellationResponse)
def cancel_token(token_id: UUID, cancellation: CancellationRequest, db: Session = Depends(get_db)):
    """Cancel an allocated or waitlisted token."""
    reallocation_service = ReallocationService(db)
    
    result = reallocation_service.cancel_token(
        token_id=token_id,
        cancellation_reason=cancellation.cancellation_reason
    )
    
    promoted = None
    if result["promoted_token_id"]:
        promoted_token = db.query(Token).filter(Token.id == result["promoted_token_id"]).first()
        promoted = PromotedPatient(
            token_id=promoted_token.id,
            patient_id=promoted_token.patient_id,
            message="Patient promoted from waitlist"
        )
    
    return CancellationResponse(
        success=True,
        message="Token cancelled successfully",
        token_id=token_id,
        cancelled_at=datetime.utcnow(),
        promoted_patient=promoted
    )
