from datetime import datetime
from app.models import PatientType


# Base priority scores by patient type
PRIORITY_SCORES = {
    PatientType.EMERGENCY: 1000,
    PatientType.PRIORITY_PAID: 100,
    PatientType.FOLLOW_UP: 50,
    PatientType.ONLINE: 20,
    PatientType.WALK_IN: 10,
}


def calculate_priority_score(
    patient_type: PatientType,
    booking_time: datetime,
    slot_start_time: datetime,
    urgency_modifier: int = 0
) -> float:
    """
    Calculate priority score for token allocation.
    
    Priority determines ordering within slot and waitlist ranking.
    
    Formula:
        priority_score = base_priority + time_bonus + urgency_modifier
    
    Args:
        patient_type: Type of patient (EMERGENCY, PRIORITY_PAID, etc.)
        booking_time: When the token was requested
        slot_start_time: Start time of the requested slot
        urgency_modifier: Additional urgency (0-10), only for FOLLOW_UP/EMERGENCY
    
    Returns:
        Priority score (higher = more priority)
    
    Examples:
        >>> # EMERGENCY patient
        >>> calculate_priority_score(PatientType.EMERGENCY, datetime.now(), datetime.now() + timedelta(hours=2), 10)
        1010.2
        
        >>> # ONLINE booking 24 hours in advance
        >>> calculate_priority_score(PatientType.ONLINE, datetime.now(), datetime.now() + timedelta(hours=24), 0)
        22.4  # 20 (base) + 2.4 (time bonus)
    """
    # Step 1: Get base priority from patient type
    base_priority = PRIORITY_SCORES[patient_type]
    
    # Step 2: Calculate time bonus for advance bookings
    time_diff = slot_start_time - booking_time
    hours_in_advance = time_diff.total_seconds() / 3600
    
    # Time bonus: 0.1 points per hour, capped at 10 points
    time_bonus = min(hours_in_advance * 0.1, 10.0)
    
    # Ensure non-negative time bonus (in case booking time is after slot time)
    time_bonus = max(0, time_bonus)
    
    # Step 3: Add urgency modifier (only for FOLLOW_UP and EMERGENCY)
    urgency_points = 0
    if patient_type in [PatientType.FOLLOW_UP, PatientType.EMERGENCY]:
        urgency_points = urgency_modifier
    
    # Step 4: Calculate total score
    total_score = base_priority + time_bonus + urgency_points
    
    return round(total_score, 2)
