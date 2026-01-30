from pydantic import BaseModel, UUID4
from datetime import date, time
from typing import Dict


class TimeSlotConfig(BaseModel):
    """Configuration for a single time slot."""
    start_time: str  # Format: "HH:MM"
    end_time: str    # Format: "HH:MM"


class SlotGenerateRequest(BaseModel):
    """Request schema for generating slots."""
    doctor_id: UUID4
    date: date
    time_slots: list[TimeSlotConfig]
    capacity_per_slot: int = 6


class QuotaStatus(BaseModel):
    """Quota status for a specific patient type."""
    reserved: int
    used: int
    available: int


class SlotQuotaStatus(BaseModel):
    """Complete quota status for a slot."""
    PRIORITY_PAID: QuotaStatus
    FOLLOW_UP: QuotaStatus
    ONLINE: QuotaStatus
    WALK_IN: QuotaStatus
    FLEX: Dict[str, int]  # {"available": int}


class SlotAvailability(BaseModel):
    """Slot availability information."""
    slot_id: UUID4
    start_time: time
    end_time: time
    hard_capacity: int
    current_occupancy: int
    available_capacity: int
    quota_status: SlotQuotaStatus
    is_full: bool
    waitlist_count: int


class SlotListResponse(BaseModel):
    """Response for available slots query."""
    doctor_id: UUID4
    doctor_name: str
    date: date
    slots: list[SlotAvailability]


class SlotGenerateResponse(BaseModel):
    """Response for slot generation."""
    success: bool
    slots_created: int
    slot_ids: list[UUID4]
