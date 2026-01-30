from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models import TokenStatus, PatientType
from app.models.token import Token
from app.models.slot import Slot
from app.utils.exceptions import TokenNotFoundError, InvalidSlotError
from app.utils.cache import cache_manager


class WaitlistService:
    """Manages waitlist functionality for fully booked slots."""
    
    def __init__(self, db: Session):
        self.db = db
        self.cache = cache_manager
    
    def add_to_waitlist(
        self,
        patient_id: UUID,
        slot_id: UUID,
        patient_type: PatientType,
        priority_score:float,
        token_number: str,
        urgency_modifier: int = 0
    ) -> Token:
        """
        Add patient to waitlist for a slot.
        
        Waitlist is ordered by priority_score (DESC).
        
        Args:
            patient_id: Patient UUID
            slot_id: Slot UUID
            patient_type: Type of patient
            priority_score: Calculated priority score
            token_number: Generated token number
            urgency_modifier: Urgency level
        
        Returns:
            Created Token with WAITLISTED status
        """
        token = Token(
            token_number=token_number,
            patient_id=patient_id,
            slot_id=slot_id,
            patient_type=patient_type,
            priority_score=Decimal(str(priority_score)),
            status=TokenStatus.WAITLISTED,
            urgency_modifier=urgency_modifier,
            allocated_at=datetime.utcnow()
        )
        
        self.db.add(token)
        self.db.commit()
        self.db.refresh(token)
        
        return token
    
    def get_waitlist_position(self, token_id: UUID) -> int:
        """
        Get position in waitlist (1-indexed).
        
        Args:
            token_id: Token UUID
        
        Returns:
            Position in waitlist (1 = first in line)
        
        Raises:
            TokenNotFoundError: If token doesn't exist
        """
        token = self.db.query(Token).filter(Token.id == token_id).first()
        if not token:
            raise TokenNotFoundError(f"Token {token_id} not found")
        
        if token.status != TokenStatus.WAITLISTED:
            return 0
        
        # Get all waitlisted tokens for this slot, ordered by priority
        waitlist = (
            self.db.query(Token)
            .filter(Token.slot_id == token.slot_id, Token.status == TokenStatus.WAITLISTED)
            .order_by(Token.priority_score.desc(), Token.allocated_at.asc())
            .all()
        )
        
        for idx, t in enumerate(waitlist, 1):
            if t.id == token_id:
                return idx
        
        return 0
    
    def estimate_promotion_time(
        self,
        slot_id: UUID,
        waitlist_position: int
    ) -> Optional[datetime]:
        """
        Estimate when a waitlisted patient might get promoted.
        
        Based on:
        - Historical no-show rate (assumed 15%)
        - Current waitlist position
        - Time until slot starts
        
        Args:
            slot_id: Slot UUID
            waitlist_position: Position in waitlist
        
        Returns:
            Estimated promotion time or None if unlikely to be promoted
        """
        slot = self.db.query(Slot).filter(Slot.id == slot_id).first()
        if not slot:
            return None
        
        # Assume 15% no-show rate
        NO_SHOW_RATE = 0.15
        
        # Expected number of no-shows
        expected_no_shows = int(slot.current_occupancy * NO_SHOW_RATE)
        
        if waitlist_position <= expected_no_shows:
            # Likely to be promoted
            slot_datetime = datetime.combine(slot.date, slot.start_time)
            
            # Estimate they'll be promoted around 30 minutes before slot start
            # (when no-show detection starts running)
            estimated_time = slot_datetime - timedelta(minutes=30)
            
            return estimated_time
        else:
            # Unlikely to be promoted
            return None
    
    def promote_from_waitlist(self, slot_id: UUID) -> Optional[Token]:
        """
        Promote highest priority waitlisted patient when capacity opens.
        
        Uses row-level locking to prevent concurrent promotion issues.
        
        Steps:
        1. Get all WAITLISTED tokens for slot, ordered by priority_score DESC
        2. Take first token
        3. Change status to ALLOCATED
        4. Update slot occupancy
        5. Return promoted token
        
        Args:
            slot_id: Slot UUID
        
        Returns:
            Promoted Token or None if no waitlist
        """
        # Lock slot
        slot = self.db.query(Slot).filter(Slot.id == slot_id).with_for_update().first()
        if not slot:
            return None
        
        # Check if slot has space
        if slot.current_occupancy >= slot.hard_capacity:
            return None
        
        # Get highest priority waitlisted token
        waitlist_token = (
            self.db.query(Token)
            .filter(Token.slot_id == slot_id, Token.status == TokenStatus.WAITLISTED)
            .order_by(Token.priority_score.desc(), Token.allocated_at.asc())
            .with_for_update(skip_locked=True)  # Skip if locked by another transaction
            .first()
        )
        
        if not waitlist_token:
            return None
        
        # Promote to ALLOCATED
        waitlist_token.status = TokenStatus.ALLOCATED
        slot.current_occupancy += 1
        
        # Recalculate position and estimated time
        tokens_in_slot = (
            self.db.query(Token)
            .filter(Token.slot_id == slot_id, Token.status == TokenStatus.ALLOCATED)
            .order_by(Token.priority_score.desc())
            .all()
        )
        
        for idx, t in enumerate(tokens_in_slot, 1):
            if t.id == waitlist_token.id:
                waitlist_token.position_in_slot = idx
                break
        
        slot_datetime = datetime.combine(slot.date, slot.start_time)
        waitlist_token.estimated_consultation_time = slot_datetime + timedelta(
            minutes=(waitlist_token.position_in_slot - 1) * 10
        )
        
        self.db.commit()
        self.db.refresh(waitlist_token)
        
        # Invalidate cache
        self.cache.invalidate_slot_cache(slot_id)
        self.cache.invalidate_doctor_schedule_cache(slot.doctor_id, slot.date)
        
        return waitlist_token
