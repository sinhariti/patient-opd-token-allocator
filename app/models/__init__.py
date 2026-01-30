import enum
from sqlalchemy import Enum


class PatientType(str, enum.Enum):
    """Patient type classification with priority ordering."""
    EMERGENCY = "EMERGENCY"
    PRIORITY_PAID = "PRIORITY_PAID"
    FOLLOW_UP = "FOLLOW_UP"
    ONLINE = "ONLINE"
    WALK_IN = "WALK_IN"


class TokenStatus(str, enum.Enum):
    """Token status lifecycle."""
    ALLOCATED = "ALLOCATED"
    WAITLISTED = "WAITLISTED"
    EMERGENCY_QUEUE = "EMERGENCY_QUEUE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"
