import json
import redis
from typing import Any, Optional
from datetime import date
from uuid import UUID
from app.config import settings


class CacheManager:
    """Redis cache manager for slot availability and doctor schedules."""
    
    def __init__(self):
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    
    def get_cached_slot(self, slot_id: UUID) -> Optional[dict]:
        """
        Retrieve cached slot availability data.
        
        Args:
            slot_id: Slot UUID
        
        Returns:
            Cached slot data or None if not found
        """
        key = f"slot:{slot_id}:availability"
        data = self.redis_client.get(key)
        if data:
            return json.loads(data)
        return None
    
    def set_cached_slot(self, slot_id: UUID, data: dict) -> None:
        """
        Cache slot availability data with TTL.
        
        Args:
            slot_id: Slot UUID
            data: Slot availability data to cache
        """
        key = f"slot:{slot_id}:availability"
        self.redis_client.setex(
            key,
            settings.slot_cache_ttl,
            json.dumps(data, default=str)
        )
    
    def invalidate_slot_cache(self, slot_id: UUID) -> None:
        """
        Invalidate cached slot data after allocation or cancellation.
        
        Args:
            slot_id: Slot UUID
        """
        key = f"slot:{slot_id}:availability"
        self.redis_client.delete(key)
    
    def get_cached_doctor_schedule(self, doctor_id: UUID, schedule_date: date) -> Optional[list]:
        """
        Retrieve cached doctor schedule for a specific date.
        
        Args:
            doctor_id: Doctor UUID
            schedule_date: Date for schedule
        
        Returns:
            List of slot data or None if not cached
        """
        key = f"doctor:{doctor_id}:schedule:{schedule_date}"
        data = self.redis_client.get(key)
        if data:
            return json.loads(data)
        return None
    
    def set_cached_doctor_schedule(self, doctor_id: UUID, schedule_date: date, slots_data: list) -> None:
        """
        Cache doctor schedule with TTL.
        
        Args:
            doctor_id: Doctor UUID
            schedule_date: Date for schedule
            slots_data: List of slot availability data
        """
        key = f"doctor:{doctor_id}:schedule:{schedule_date}"
        self.redis_client.setex(
            key,
            settings.doctor_schedule_cache_ttl,
            json.dumps(slots_data, default=str)
        )
    
    def invalidate_doctor_schedule_cache(self, doctor_id: UUID, schedule_date: date) -> None:
        """
        Invalidate cached doctor schedule.
        
        Args:
            doctor_id: Doctor UUID
            schedule_date: Date for schedule
        """
        key = f"doctor:{doctor_id}:schedule:{schedule_date}"
        self.redis_client.delete(key)
    
    def get_redis_client(self) -> redis.Redis:
        """Get raw Redis client for token counter operations."""
        return self.redis_client


# Global cache manager instance
cache_manager = CacheManager()
