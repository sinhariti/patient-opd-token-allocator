import uuid
from datetime import datetime, date, time
from sqlalchemy import Column, Integer, Date, Time, Boolean, DateTime, ForeignKey, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class Slot(Base):
    """Slot model representing time slots for doctors with quota management."""
    
    __tablename__ = "slots"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id = Column(UUID(as_uuid=True), ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    
    # Capacity management
    hard_capacity = Column(Integer, nullable=False, default=6)
    current_occupancy = Column(Integer, nullable=False, default=0)
    
    # Quota for PRIORITY_PAID
    quota_priority_paid_reserved = Column(Integer, nullable=False)
    quota_priority_paid_used = Column(Integer, nullable=False, default=0)
    
    # Quota for FOLLOW_UP
    quota_follow_up_reserved = Column(Integer, nullable=False)
    quota_follow_up_used = Column(Integer, nullable=False, default=0)
    
    # Quota for ONLINE
    quota_online_reserved = Column(Integer, nullable=False)
    quota_online_used = Column(Integer, nullable=False, default=0)
    
    # Quota for WALK_IN
    quota_walk_in_reserved = Column(Integer, nullable=False)
    quota_walk_in_used = Column(Integer, nullable=False, default=0)
    
    is_active = Column(Boolean, default=True, nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    doctor = relationship("Doctor", back_populates="slots")
    tokens = relationship("Token", back_populates="slot")
    
    # Constraints
    __table_args__ = (
        CheckConstraint('current_occupancy <= hard_capacity', name='check_occupancy'),
        CheckConstraint('quota_priority_paid_used <= hard_capacity', name='check_quota_priority_paid'),
        CheckConstraint('quota_follow_up_used <= hard_capacity', name='check_quota_follow_up'),
        CheckConstraint('quota_online_used <= hard_capacity', name='check_quota_online'),
        CheckConstraint('quota_walk_in_used <= hard_capacity', name='check_quota_walk_in'),
        UniqueConstraint('doctor_id', 'date', 'start_time', name='unique_doctor_date_time'),
    )
    
    def __repr__(self):
        return f"<Slot(id={self.id}, doctor_id={self.doctor_id}, date={self.date}, time={self.start_time}-{self.end_time}, occupancy={self.current_occupancy}/{self.hard_capacity})>"
