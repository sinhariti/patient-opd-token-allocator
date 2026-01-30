class OPDSystemError(Exception):
    """Base exception for OPD system."""
    pass


class SlotFullError(OPDSystemError):
    """Raised when slot is at hard capacity."""
    pass


class QuotaExceededError(OPDSystemError):
    """Raised when quota is full and no flex available."""
    pass


class InvalidSlotError(OPDSystemError):
    """Raised when slot is invalid (past time, inactive, etc.)."""
    pass


class DuplicateBookingError(OPDSystemError):
    """Raised when patient tries to book multiple slots."""
    pass


class TokenNotFoundError(OPDSystemError):
    """Raised when token doesn't exist."""
    pass


class InvalidStatusTransitionError(OPDSystemError):
    """Raised when token status transition is invalid."""
    pass


class PatientNotFoundError(OPDSystemError):
    """Raised when patient doesn't exist."""
    pass


class DoctorNotFoundError(OPDSystemError):
    """Raised when doctor doesn't exist."""
    pass


class CheckInWindowError(OPDSystemError):
    """Raised when check-in is outside allowed window."""
    pass
