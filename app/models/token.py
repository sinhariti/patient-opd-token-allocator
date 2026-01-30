import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text, CheckConstraint, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.types import DECIMAL
from sqlalchemy.orm import relationship
from app.database import Base
from app.models import PatientType, TokenStatus


class Token(Base):
    """Token model representing patient appointment tokens."""
    
    __tablename__ = "tokens"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token_number = Column(String(20), unique=True, nullable=False)
    
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    slot_id = Column(UUID(as_uuid=True), ForeignKey("slots.id"), nullable=False)
    
    patient_type = Column(SQLEnum(PatientType, name="patient_type_enum"), nullable=False)
    priority_score = Column(DECIMAL(10, 2), nullable=False)
    status = Column(SQLEnum(TokenStatus, name="token_status_enum"), nullable=False, default=TokenStatus.ALLOCATED)
    
    position_in_slot = Column(Integer)
    estimated_consultation_time = Column(DateTime)
    
    # Timestamps
    allocated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    check_in_at = Column(DateTime)
    consultation_started_at = Column(DateTime)
    consultation_ended_at = Column(DateTime)
    cancelled_at = Column(DateTime)
    no_show_detected_at = Column(DateTime)
    
    # Metadata
    urgency_modifier = Column(Integer, default=0, nullable=False)
    cancellation_reason = Column(Text)
    notes = Column(Text)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    patient = relationship("Patient", back_populates="tokens")
    slot = relationship("Slot", back_populates="tokens")
    
    # Constraints
    __table_args__ = (
        CheckConstraint('urgency_modifier >= 0 AND urgency_modifier <= 10', name='check_urgency'),
    )
    
    def __repr__(self):
        return f"<Token(id={self.id}, number='{self.token_number}', type={self.patient_type}, status={self.status}, priority={self.priority_score})>"
