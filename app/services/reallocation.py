from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models import TokenStatus, PatientType
from app.models.token import Token
from app.models.slot import Slot
from app.models.doctor import Doctor
from app.services.allocation import TokenAllocator
from app.services.waitlist import WaitlistService
from app.services.priority import calculate_priority_score
from app.utils.exceptions import (
    TokenNotFoundError,
    InvalidStatusTransitionError,
    DoctorNotFoundError
)
from app.utils.cache import cache_manager
from app.utils.token_generator import generate_token_number
from app.config import settings


class ReallocationService:
    """Handles cancellations, emergencies, and no-show detection."""
    
    def __init__(self, db: Session):
        self.db = db
        self.allocator = TokenAllocator(db)
        self.waitlist_service = WaitlistService(db)
        self.cache = cache_manager
    
    def cancel_token(
        self,
        token_id: UUID,
        cancellation_reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Cancel a token and handle waitlist promotion.
        
        Steps:
        1. Validate token can be cancelled
        2. Mark token as CANCELLED
        3. Decrement slot occupancy and quota
        4. Check waitlist for that slot
        5. If waitlist has entries, promote highest priority
        6. Send notifications (logged)
        
        Args:
            token_id: Token UUID
            cancellation_reason: Optional reason for cancellation
        
        Returns:
            {
                "cancelled_token_id": UUID,
                "promoted_token_id": UUID | None,
                "slot_freed": bool
            }
        
        Raises:
            TokenNotFoundError: If token doesn't exist
            InvalidStatusTransitionError: If token cannot be cancelled
        """
        # Get and lock token
        token = self.db.query(Token).filter(Token.id == token_id).first()
        if not token:
            raise TokenNotFoundError(f"Token {token_id} not found")
        
        # Validate can be cancelled
        if token.status in [TokenStatus.COMPLETED, TokenStatus.CANCELLED, TokenStatus.NO_SHOW]:
            raise InvalidStatusTransitionError(f"Token with status {token.status} cannot be cancelled")
        
        if token.check_in_at is not None:
            raise InvalidStatusTransitionError("Cannot cancel token after check-in")
        
        # Mark as cancelled
        token.status = TokenStatus.CANCELLED
        token.cancelled_at = datetime.utcnow()
        token.cancellation_reason = cancellation_reason
        
        promoted_token_id = None
        slot_freed = False
        
        # If token was ALLOCATED, free up the slot
        if token.status == TokenStatus.CANCELLED and token.slot_id:
            slot = self.db.query(Slot).filter(Slot.id == token.slot_id).with_for_update().first()
            
            if slot and slot.current_occupancy > 0:
                # Decrement occupancy
                slot.current_occupancy -= 1
                slot_freed = True
                
                # Decrement quota if it was used
                self._decrement_quota_used(slot, token.patient_type)
                
                # Try to promote from waitlist
                promoted_token = self.waitlist_service.promote_from_waitlist(slot.id)
                
                if promoted_token:
                    promoted_token_id = promoted_token.id
                    print(f"[NOTIFICATION] Patient {promoted_token.patient_id} promoted from waitlist for slot {slot.id}")
        
        self.db.commit()
        
        # Invalidate cache
        if token.slot_id:
            self.cache.invalidate_slot_cache(token.slot_id)
            slot = self.db.query(Slot).filter(Slot.id == token.slot_id).first()
            if slot:
                self.cache.invalidate_doctor_schedule_cache(slot.doctor_id, slot.date)
        
        return {
            "cancelled_token_id": token_id,
            "promoted_token_id": promoted_token_id,
            "slot_freed": slot_freed
        }
    
    def insert_emergency(
        self,
        patient_id: UUID,
        doctor_id: UUID,
        urgency_level: int
    ) -> Dict[str, Any]:
        """
        Insert emergency patient, potentially displacing others or using emergency queue.
        
        Steps:
        1. Find current or next slot for doctor
        2. Create emergency token with priority 1000+
        3. If slot full AND can displace: move lowest priority to next slot
        4. If slot full AND cannot displace: add to EMERGENCY_QUEUE
        5. Notify affected patients
        
        Args:
            patient_id: Patient UUID
            doctor_id: Doctor UUID
            urgency_level: Emergency urgency (0-10)
        
        Returns:
            {
                "emergency_token": Token,
                "displaced_tokens": List[Token],
                "status": "ALLOCATED" | "EMERGENCY_QUEUE"
            }
        
        Raises:
            DoctorNotFoundError: If doctor doesn't exist
        """
        # Validate doctor
        doctor = self.db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doctor:
            raise DoctorNotFoundError(f"Doctor {doctor_id} not found")
        
        # Find current or next slot
        now = datetime.utcnow()
        current_slot = (
            self.db.query(Slot)
            .filter(
                Slot.doctor_id == doctor_id,
                Slot.is_active == True
            )
            .order_by(Slot.date.asc(), Slot.start_time.asc())
            .first()
        )
        
        if not current_slot:
            raise InvalidStatusTransitionError("No available slots for this doctor")
        
        # Calculate emergency priority
        slot_datetime = datetime.combine(current_slot.date, current_slot.start_time)
        emergency_priority = calculate_priority_score(
            PatientType.EMERGENCY,
            now,
            slot_datetime,
            urgency_level
        )
        
        # Generate token number
        redis_client = self.cache.get_redis_client()
        token_number = generate_token_number(doctor_id, current_slot.date, redis_client)
        
        displaced_tokens = []
        
        # Try normal allocation first
        if current_slot.current_occupancy < current_slot.hard_capacity:
            # Space available, allocate normally
            emergency_token = self.allocator.allocate_token(
                patient_id=patient_id,
                slot_id=current_slot.id,
                patient_type=PatientType.EMERGENCY,
                urgency_modifier=urgency_level,
                booking_time=now
            )
            status = "ALLOCATED"
        else:
            # Slot full - try to displace lowest priority non-emergency
            lowest_priority_token = (
                self.db.query(Token)
                .filter(
                    Token.slot_id == current_slot.id,
                    Token.status == TokenStatus.ALLOCATED,
                    Token.patient_type != PatientType.EMERGENCY,
                    Token.priority_score < 900  # Non-emergency threshold
                )
                .order_by(Token.priority_score.asc())
                .first()
            )
            
            if lowest_priority_token:
                # Found a token to displace
                old_slot_time = datetime.combine(current_slot.date, current_slot.start_time)
                
                # Try to find alternative slot for displaced patient
                alternative_slots = self.allocator.find_alternative_slots(
                    current_slot.id,
                    lowest_priority_token.patient_type,
                    window_hours=4
                )
                
                if alternative_slots:
                    # Move to alternative slot
                    new_slot = alternative_slots[0]
                    lowest_priority_token.slot_id = new_slot.id
                    new_slot_time = datetime.combine(new_slot.date, new_slot.start_time)
                    
                    # Update occupancy
                    current_slot.current_occupancy -= 1
                    new_slot.current_occupancy += 1
                    
                    displaced_tokens.append({
                        "token_id": lowest_priority_token.id,
                        "patient_id": lowest_priority_token.patient_id,
                        "old_slot_time": old_slot_time,
                        "new_slot_time": new_slot_time
                    })
                    
                    print(f"[NOTIFICATION] Patient {lowest_priority_token.patient_id} displaced from {old_slot_time} to {new_slot_time}")
                    
                    # Now allocate emergency
                    emergency_token = self.allocator.allocate_token(
                        patient_id=patient_id,
                        slot_id=current_slot.id,
                        patient_type=PatientType.EMERGENCY,
                        urgency_modifier=urgency_level,
                        booking_time=now
                    )
                    status = "ALLOCATED"
                else:
                    # No alternative slot - add to emergency queue
                    emergency_token = Token(
                        token_number=token_number,
                        patient_id=patient_id,
                        slot_id=current_slot.id,
                        patient_type=PatientType.EMERGENCY,
                        priority_score=emergency_priority,
                        status=TokenStatus.EMERGENCY_QUEUE,
                        urgency_modifier=urgency_level,
                        allocated_at=now
                    )
                    self.db.add(emergency_token)
                    self.db.commit()
                    self.db.refresh(emergency_token)
                    status = "EMERGENCY_QUEUE"
            else:
                # All tokens are high priority or emergency - add to emergency queue
                emergency_token = Token(
                    token_number=token_number,
                    patient_id=patient_id,
                    slot_id=current_slot.id,
                    patient_type=PatientType.EMERGENCY,
                    priority_score=emergency_priority,
                    status=TokenStatus.EMERGENCY_QUEUE,
                    urgency_modifier=urgency_level,
                    allocated_at=now
                )
                self.db.add(emergency_token)
                self.db.commit()
                self.db.refresh(emergency_token)
                status = "EMERGENCY_QUEUE"
        
        return {
            "emergency_token": emergency_token,
            "displaced_tokens": displaced_tokens,
            "status": status
        }
    
    def detect_no_shows(self) -> List[UUID]:
        """
        Detect and mark no-show tokens.
        
        Runs as background task every 5 minutes.
        
        Steps:
        1. Query tokens where:
           - status = ALLOCATED
           - slot start time < current_time - 15 minutes
           - check_in_at IS NULL
        2. For each token:
           - Mark as NO_SHOW
           - Execute cancellation logic
        3. Return list of no-show token IDs
        
        Returns:
            List of no-show token UUIDs
        """
        threshold_time = datetime.utcnow() - timedelta(minutes=settings.no_show_threshold_minutes)
        
        # Find no-show candidates
        no_show_tokens = (
            self.db.query(Token)
            .join(Slot)
            .filter(
                Token.status == TokenStatus.ALLOCATED,
                Token.check_in_at == None,
                Slot.date <= threshold_time.date()
            )
            .all()
        )
        
        # Filter by time
        no_show_ids = []
        for token in no_show_tokens:
            slot = self.db.query(Slot).filter(Slot.id == token.slot_id).first()
            if slot:
                slot_datetime = datetime.combine(slot.date, slot.start_time)
                if slot_datetime < threshold_time:
                    # Mark as no-show
                    token.status = TokenStatus.NO_SHOW
                    token.no_show_detected_at = datetime.utcnow()
                    
                    # Free slot (same as cancellation logic)
                    if slot.current_occupancy > 0:
                        slot.current_occupancy -= 1
                        self._decrement_quota_used(slot, token.patient_type)
                        
                        # Promote from waitlist
                        promoted = self.waitlist_service.promote_from_waitlist(slot.id)
                        if promoted:
                            print(f"[NOTIFICATION] Patient {promoted.patient_id} promoted after no-show")
                    
                    no_show_ids.append(token.id)
                    print(f"[NO-SHOW DETECTED] Token {token.token_number} marked as no-show")
        
        self.db.commit()
        
        return no_show_ids
    
    def process_emergency_queue(self) -> List[UUID]:
        """
        Process EMERGENCY_QUEUE tokens and allocate when slots open.
        
        Runs as background task every 2 minutes.
        
        Returns:
            List of allocated token IDs
        """
        # Find all emergency queue tokens
        emergency_queue_tokens = (
            self.db.query(Token)
            .filter(Token.status == TokenStatus.EMERGENCY_QUEUE)
            .order_by(Token.priority_score.desc(), Token.allocated_at.asc())
            .all()
        )
        
        allocated_ids = []
        
        for token in emergency_queue_tokens:
            slot = self.db.query(Slot).filter(Slot.id == token.slot_id).first()
            
            if slot and slot.current_occupancy < slot.hard_capacity:
                # Space available, allocate
                token.status = TokenStatus.ALLOCATED
                slot.current_occupancy += 1
                
                # Calculate position
                tokens_in_slot = (
                    self.db.query(Token)
                    .filter(Token.slot_id == slot.id, Token.status == TokenStatus.ALLOCATED)
                    .order_by(Token.priority_score.desc())
                    .all()
                )
                
                for idx, t in enumerate(tokens_in_slot, 1):
                    if t.id == token.id:
                        token.position_in_slot = idx
                        break
                
                slot_datetime = datetime.combine(slot.date, slot.start_time)
                token.estimated_consultation_time = slot_datetime + timedelta(
                    minutes=(token.position_in_slot - 1) * 10
                )
                
                allocated_ids.append(token.id)
                print(f"[EMERGENCY QUEUE] Token {token.token_number} allocated from emergency queue")
        
        if allocated_ids:
            self.db.commit()
        
        return allocated_ids
    
    def _decrement_quota_used(self, slot: Slot, patient_type: PatientType) -> None:
        """Decrement quota usage counter if applicable."""
        if patient_type == PatientType.PRIORITY_PAID and slot.quota_priority_paid_used > 0:
            slot.quota_priority_paid_used -= 1
        elif patient_type == PatientType.FOLLOW_UP and slot.quota_follow_up_used > 0:
            slot.quota_follow_up_used -= 1
        elif patient_type == PatientType.ONLINE and slot.quota_online_used > 0:
            slot.quota_online_used -= 1
        elif patient_type == PatientType.WALK_IN and slot.quota_walk_in_used > 0:
            slot.quota_walk_in_used -= 1
