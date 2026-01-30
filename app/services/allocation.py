from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.models import PatientType, TokenStatus
from app.models.slot import Slot
from app.models.token import Token
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.services.priority import calculate_priority_score
from app.utils.exceptions import (
    SlotFullError,
    QuotaExceededError,
    InvalidSlotError,
    PatientNotFoundError,
    DoctorNotFoundError,
    DuplicateBookingError
)
from app.utils.cache import cache_manager
from app.utils.token_generator import generate_token_number
from app.config import settings


class TokenAllocator:
    """Handles core token allocation logic with quota management."""
    
    def __init__(self, db: Session):
        self.db = db
        self.cache = cache_manager
    
    def allocate_token(
        self,
        patient_id: UUID,
        slot_id: UUID,
        patient_type: PatientType,
        urgency_modifier: int = 0,
        booking_time: Optional[datetime] = None
    ) -> Token:
        """
        Allocate a token to a patient for a specific slot.
        
        Steps:
        1. Use SELECT FOR UPDATE to lock the slot row
        2. Validate capacity and quota
        3. Calculate priority score
        4. Create token record
        5. Update slot occupancy and quota usage
        6. Invalidate cache
        7. Return token
        
        Args:
            patient_id: Patient UUID
            slot_id: Slot UUID
            patient_type: Type of patient
            urgency_modifier: Urgency level (0-10)
            booking_time: When token was requested (defaults to now)
        
        Returns:
            Created Token object
        
        Raises:
            SlotFullError: When slot at capacity
            QuotaExceededError: When quota full and no flex available
            InvalidSlotError: When slot is in the past or inactive
            PatientNotFoundError: When patient doesn't exist
        """
        if booking_time is None:
            booking_time = datetime.utcnow()
        
        # Validate patient exists
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise PatientNotFoundError(f"Patient {patient_id} not found")
        
        # Lock slot row to prevent race conditions
        slot = self.db.query(Slot).filter(Slot.id == slot_id).with_for_update().first()
        if not slot:
            raise InvalidSlotError(f"Slot {slot_id} not found")
        
        if not slot.is_active:
            raise InvalidSlotError("Slot is not active")
        
        # Check if slot is in the future
        slot_datetime = datetime.combine(slot.date, slot.start_time)
        if slot_datetime < datetime.utcnow():
            raise InvalidSlotError("Cannot allocate token for past slot")
        
        # Check capacity
        if slot.current_occupancy >= slot.hard_capacity:
            raise SlotFullError(f"Slot {slot_id} is at full capacity")
        
        # Check quota availability for this patient type
        allocation_type = self._check_quota_availability(slot, patient_type)
        
        if allocation_type == "NONE":
            raise QuotaExceededError(f"No quota or flex capacity available for {patient_type}")
        
        # Calculate priority score
        priority_score = calculate_priority_score(
            patient_type,
            booking_time,
            slot_datetime,
            urgency_modifier
        )
        
        # Generate token number
        redis_client = self.cache.get_redis_client()
        token_number = generate_token_number(slot.doctor_id, slot.date, redis_client)
        
        # Create token
        token = Token(
            token_number=token_number,
            patient_id=patient_id,
            slot_id=slot_id,
            patient_type=patient_type,
            priority_score=Decimal(str(priority_score)),
            status=TokenStatus.ALLOCATED,
            urgency_modifier=urgency_modifier,
            allocated_at=booking_time
        )
        
        self.db.add(token)
        
        # Update slot occupancy and quota
        slot.current_occupancy += 1
        
        if allocation_type == "QUOTA":
            self._increment_quota_used(slot, patient_type)
        
        # Calculate position in slot (ordered by priority DESC)
        tokens_in_slot = (
            self.db.query(Token)
            .filter(Token.slot_id == slot_id, Token.status == TokenStatus.ALLOCATED)
            .order_by(Token.priority_score.desc())
            .all()
        )
        
        # Find position (1-indexed)
        for idx, t in enumerate(tokens_in_slot, 1):
            if t.id == token.id or t.priority_score <= priority_score:
                token.position_in_slot = idx
                break
        
        if token.position_in_slot is None:
            token.position_in_slot = len(tokens_in_slot) + 1
        
        # Calculate estimated consultation time (10 minutes per patient)
        token.estimated_consultation_time = slot_datetime + timedelta(minutes=(token.position_in_slot - 1) * 10)
        
        # Commit transaction
        self.db.commit()
        self.db.refresh(token)
        
        # Invalidate cache
        self.cache.invalidate_slot_cache(slot_id)
        self.cache.invalidate_doctor_schedule_cache(slot.doctor_id, slot.date)
        
        return token
    
    def check_availability(
        self,
        slot_id: UUID,
        patient_type: PatientType
    ) -> Dict[str, Any]:
        """
        Check if allocation is possible for given slot and patient type.
        
        Args:
            slot_id: Slot UUID
            patient_type: Type of patient
        
        Returns:
            {
                "available": bool,
                "allocation_type": "QUOTA" | "FLEX" | "NONE",
                "current_occupancy": int,
                "remaining_capacity": int
            }
        """
        slot = self.db.query(Slot).filter(Slot.id == slot_id).first()
        if not slot:
            return {
                "available": False,
                "allocation_type": "NONE",
                "current_occupancy": 0,
                "remaining_capacity": 0
            }
        
        if slot.current_occupancy >= slot.hard_capacity:
            return {
                "available": False,
                "allocation_type": "NONE",
                "current_occupancy": slot.current_occupancy,
                "remaining_capacity": 0
            }
        
        allocation_type = self._check_quota_availability(slot, patient_type)
        
        return {
            "available": allocation_type != "NONE",
            "allocation_type": allocation_type,
            "current_occupancy": slot.current_occupancy,
            "remaining_capacity": slot.hard_capacity - slot.current_occupancy
        }
    
    def find_alternative_slots(
        self,
        preferred_slot_id: UUID,
        patient_type: PatientType,
        window_hours: int = 2
    ) -> List[Slot]:
        """
        Find alternative slots within time window if preferred slot is full.
        
        Returns slots sorted by proximity to preferred slot.
        
        Args:
            preferred_slot_id: Preferred slot UUID
            patient_type: Type of patient
            window_hours: Time window in hours (±window_hours)
        
        Returns:
            List of available Slot objects sorted by proximity
        """
        preferred_slot = self.db.query(Slot).filter(Slot.id == preferred_slot_id).first()
        if not preferred_slot:
            return []
        
        preferred_datetime = datetime.combine(preferred_slot.date, preferred_slot.start_time)
        
        # Find slots within time window
        min_datetime = preferred_datetime - timedelta(hours=window_hours)
        max_datetime = preferred_datetime + timedelta(hours=window_hours)
        
        # Query slots for same doctor within window
        alternative_slots = (
            self.db.query(Slot)
            .filter(
                Slot.doctor_id == preferred_slot.doctor_id,
                Slot.is_active == True,
                Slot.id != preferred_slot_id,
                Slot.current_occupancy < Slot.hard_capacity
            )
            .all()
        )
        
        # Filter by time window and check availability
        available_slots = []
        for slot in alternative_slots:
            slot_datetime = datetime.combine(slot.date, slot.start_time)
            
            if min_datetime <= slot_datetime <= max_datetime and slot_datetime > datetime.utcnow():
                # Check if this patient type can be allocated
                allocation_type = self._check_quota_availability(slot, patient_type)
                if allocation_type != "NONE":
                    available_slots.append((slot, abs((slot_datetime - preferred_datetime).total_seconds())))
        
        # Sort by proximity (time difference)
        available_slots.sort(key=lambda x: x[1])
        
        return [slot for slot, _ in available_slots]
    
    def _check_quota_availability(self, slot: Slot, patient_type: PatientType) -> str:
        """
        Check if quota or flex capacity is available for patient type.
        
        Returns:
            "QUOTA": Quota available
            "FLEX": No quota but flex available
            "NONE": Neither available
        """
        # Check quota for specific patient type
        if patient_type == PatientType.PRIORITY_PAID:
            if slot.quota_priority_paid_used < slot.quota_priority_paid_reserved:
                return "QUOTA"
        elif patient_type == PatientType.FOLLOW_UP:
            if slot.quota_follow_up_used < slot.quota_follow_up_reserved:
                return "QUOTA"
        elif patient_type == PatientType.ONLINE:
            if slot.quota_online_used < slot.quota_online_reserved:
                return "QUOTA"
        elif patient_type == PatientType.WALK_IN:
            if slot.quota_walk_in_used < slot.quota_walk_in_reserved:
                return "QUOTA"
        
        # Check flex capacity
        total_quota_used = (
            slot.quota_priority_paid_used +
            slot.quota_follow_up_used +
            slot.quota_online_used +
            slot.quota_walk_in_used
        )
        
        total_quota_reserved = (
            slot.quota_priority_paid_reserved +
            slot.quota_follow_up_reserved +
            slot.quota_online_reserved +
            slot.quota_walk_in_reserved
        )
        
        flex_used = slot.current_occupancy - total_quota_used
        flex_available = slot.hard_capacity - total_quota_reserved
        
        if flex_used < flex_available:
            return "FLEX"
        
        return "NONE"
    
    def _increment_quota_used(self, slot: Slot, patient_type: PatientType) -> None:
        """Increment the quota usage counter for patient type."""
        if patient_type == PatientType.PRIORITY_PAID:
            slot.quota_priority_paid_used += 1
        elif patient_type == PatientType.FOLLOW_UP:
            slot.quota_follow_up_used += 1
        elif patient_type == PatientType.ONLINE:
            slot.quota_online_used += 1
        elif patient_type == PatientType.WALK_IN:
            slot.quota_walk_in_used += 1
