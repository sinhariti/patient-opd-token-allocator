"""
Database setup script - creates sample data for testing the OPD system.

Run this script to populate the database with:
- Sample doctors
- Sample patients  
- Slots for tomorrow
"""

from uuid import uuid4
from datetime import datetime, timedelta, time
from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.slot import Slot
from app.models.token import Token


def create_sample_data():
    """Create sample doctors, patients, and slots."""
    
    db = SessionLocal()
    
    try:
        print("🏥 Setting up OPD Token Allocation System Database\n")
        
        # Check if data already exists
        doctor_count = db.query(Doctor).count()
        if doctor_count > 0:
            print(f"⚠️  Database already has {doctor_count} doctors.")
            response = input("Do you want to continue and add more data? (y/n): ")
            if response.lower() != 'y':
                print("Cancelled.")
                return
        
        # Create sample doctors
        print("📋 Creating sample doctors...")
        doctors = [
            Doctor(
                id=uuid4(),
                name="Dr. Sarah Johnson",
                specialization="Cardiology",
                is_active=True
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Michael Chen",
                specialization="Orthopedics",
                is_active=True
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Priya Sharma",
                specialization="Pediatrics",
                is_active=True
            ),
        ]
        
        for doctor in doctors:
            db.add(doctor)
        
        db.commit()
        print(f"✅ Created {len(doctors)} doctors")
        for doc in doctors:
            print(f"   - {doc.name} (ID: {doc.id})")
        
        # Create sample patients
        print("\n📋 Creating sample patients...")
        patients = [
            Patient(
                id=uuid4(),
                name="John Doe",
                phone="555-0001",
                email="john.doe@example.com"
            ),
            Patient(
                id=uuid4(),
                name="Jane Smith",
                phone="555-0002",
                email="jane.smith@example.com"
            ),
            Patient(
                id=uuid4(),
                name="Robert Brown",
                phone="555-0003",
                email="robert.brown@example.com"
            ),
            Patient(
                id=uuid4(),
                name="Emily Davis",
                phone="555-0004",
                email="emily.davis@example.com"
            ),
        ]
        
        for patient in patients:
            db.add(patient)
        
        db.commit()
        print(f"✅ Created {len(patients)} patients")
        for pat in patients:
            print(f"   - {pat.name} (ID: {pat.id})")
        
        # Create slots for tomorrow for each doctor
        print("\n📋 Creating slots for tomorrow...")
        tomorrow = (datetime.utcnow().date() + timedelta(days=1))
        
        slot_times = [
            (time(9, 0), time(9, 30)),
            (time(9, 30), time(10, 0)),
            (time(10, 0), time(10, 30)),
            (time(10, 30), time(11, 0)),
            (time(11, 0), time(11, 30)),
            (time(11, 30), time(12, 0)),
        ]
        
        slots = []
        for doctor in doctors:
            for start_time, end_time in slot_times:
                hard_capacity = 6
                # Calculate quotas based on percentages from settings
                slot = Slot(
                    id=uuid4(),
                    doctor_id=doctor.id,
                    date=tomorrow,
                    start_time=start_time,
                    end_time=end_time,
                    hard_capacity=hard_capacity,
                    current_occupancy=0,
                    # Set quotas (using default percentages: 30% priority, 30% follow-up, 25% online, 15% walk-in)
                    quota_priority_paid_reserved=2,  # 30% of 6 = ~2
                    quota_priority_paid_used=0,
                    quota_follow_up_reserved=2,  # 30% of 6 = ~2
                    quota_follow_up_used=0,
                    quota_online_reserved=2,  # 25% of 6 = ~2
                    quota_online_used=0,
                    quota_walk_in_reserved=1,  # 15% of 6 = ~1
                    quota_walk_in_used=0,
                    is_active=True
                )
                slots.append(slot)
                db.add(slot)
        
        db.commit()
        print(f"✅ Created {len(slots)} slots for {len(doctors)} doctors")
        print(f"   Date: {tomorrow}")
        print(f"   Time range: 09:00 - 12:00")
        print(f"   Slots per doctor: {len(slot_times)}")
        
        # Print summary for testing
        print("\n" + "="*60)
        print("✅ Database Setup Complete!")
        print("="*60)
        print("\n📝 Quick Reference for Testing:")
        print("\nDOCTORS:")
        for doc in doctors:
            print(f"  {doc.name}")
            print(f"    ID: {doc.id}")
            print(f"    Specialization: {doc.specialization}")
            # Get first slot for this doctor
            first_slot = next((s for s in slots if s.doctor_id == doc.id), None)
            if first_slot:
                print(f"    Sample Slot ID: {first_slot.id}")
        
        print("\nPATIENTS:")
        for pat in patients:
            print(f"  {pat.name}")
            print(f"    ID: {pat.id}")

        
        print("\n💡 Next Steps:")
        print("  1. Visit the API documentation: http://localhost:8000/docs")
        print("  2. Use the IDs above to test token requests")
        print("  3. Try the /api/v1/doctors endpoint to list doctors")
        
        print("\n📝 Example API Requests:")
        print("\nRegular Token Request:")
        print("POST http://localhost:8000/api/v1/tokens/request")
        print(f"""{{
  "patient_id": "{patients[0].id}",
  "doctor_id": "{doctors[0].id}",
  "preferred_slot_id": "{slots[0].id}",
  "patient_type": "PRIORITY_PAID",
  "urgency_modifier": 5
}}""")
        
        print("\nEmergency Token Request:")
        print("POST http://localhost:8000/api/v1/tokens/emergency")
        print(f"""{{
  "patient_id": "{patients[1].id}",
  "doctor_id": "{doctors[0].id}",
  "urgency_level": 9
}}""")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    create_sample_data()
