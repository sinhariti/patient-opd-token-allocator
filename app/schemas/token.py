from pydantic import BaseModel, Field, UUID4
from datetime import datetime
from typing import Optional
from app.schemas.common import PatientType, TokenStatus


class TokenRequest(BaseModel):
    """Request schema for creating a new token."""
    patient_id: UUID4
    doctor_id: UUID4
    preferred_slot_id: UUID4
    patient_type: PatientType
    urgency_modifier: int = Field(default=0, ge=0, le=10, description="Urgency level (0-10), only for FOLLOW_UP/EMERGENCY")


class TokenResponse(BaseModel):
    """Response schema for token data."""
    token_id: UUID4
    token_number: str
    slot_id: UUID4
    doctor_name: str
    slot_time: datetime
    status: TokenStatus
    position_in_slot: Optional[int] = None
    estimated_consultation_time: Optional[datetime] = None
    priority_score: float
    waitlist_position: Optional[int] = None
    estimated_promotion_time: Optional[datetime] = None


class TokenAllocationResponse(BaseModel):
    """Response for token allocation request."""
    success: bool
    message: Optional[str] = None
    token: TokenResponse
    preferred_slot_id: Optional[UUID4] = None  # For alternate slot allocations
    allocated_slot_id: Optional[UUID4] = None


class DisplacedPatient(BaseModel):
    """Information about a displaced patient."""
    token_id: UUID4
    patient_id: UUID4
    old_slot_time: datetime
    new_slot_time: Optional[datetime] = None
    notification_sent: bool = False


class EmergencyInsertionResponse(BaseModel):
    """Response for emergency insertion."""
    success: bool
    token: TokenResponse
    displaced_patients: list[DisplacedPatient] = []


class TokenStatusResponse(BaseModel):
    """Response for token status query."""
    token_id: UUID4
    token_number: str
    status: TokenStatus
    patient_type: PatientType
    slot_time: datetime
    position_in_slot: Optional[int] = None
    estimated_consultation_time: Optional[datetime] = None
    patients_ahead: Optional[int] = None
    estimated_wait_minutes: Optional[int] = None
    check_in_status: str  # "CHECKED_IN", "NOT_CHECKED_IN", "TOO_EARLY", "TOO_LATE"
    can_check_in: bool


class CheckInResponse(BaseModel):
    """Response for check-in request."""
    success: bool
    token_id: UUID4
    check_in_at: datetime
    actual_position: int
    estimated_wait_minutes: int
    message: str


class CancellationRequest(BaseModel):
    """Request schema for cancellation."""
    cancellation_reason: Optional[str] = None


class PromotedPatient(BaseModel):
    """Information about promoted patient."""
    token_id: UUID4
    patient_id: UUID4
    message: str


class CancellationResponse(BaseModel):
    """Response for cancellation."""
    success: bool
    message: str
    token_id: UUID4
    cancelled_at: datetime
    promoted_patient: Optional[PromotedPatient] = None


class EmergencyRequest(BaseModel):
    """Request schema for emergency insertion."""
    patient_id: UUID4
    doctor_id: UUID4
    urgency_level: int = Field(ge=0, le=10, description="Emergency urgency level (0-10)")
