import hashlib
from datetime import date
from uuid import UUID
import redis
from app.config import settings


def generate_token_number(doctor_id: UUID, token_date: date, redis_client: redis.Redis) -> str:
    """
    Generate unique token number using hash-based doctor code and Redis counter.
    
    Format: DOC{hash}-{YYYYMMDD}-{counter:03d}
    Example: DOC5A2-20240130-001
    
    Args:
        doctor_id: Doctor UUID
        token_date: Date for the token
        redis_client: Redis client for atomic counter
    
    Returns:
        Unique token number string
    """
    # Generate consistent 3-character hash from doctor UUID
    doctor_uuid_str = str(doctor_id)
    hash_object = hashlib.md5(doctor_uuid_str.encode())
    hash_hex = hash_object.hexdigest()
    doctor_code = hash_hex[:3].upper()
    
    # Format date
    date_str = token_date.strftime("%Y%m%d")
    
    # Use Redis atomic counter for uniqueness
    counter_key = f"token_counter:{doctor_id}:{date_str}"
    counter = redis_client.incr(counter_key)
    
    # Set expiration to 24 hours to clean up old counters
    redis_client.expire(counter_key, 86400)
    
    # Format token number
    token_number = f"DOC{doctor_code}-{date_str}-{counter:03d}"
    
    return token_number
