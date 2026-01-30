"""
Test script to populate the database and test the OPD Token System API.

This script creates:
1. Sample doctors
2. Sample patients
3. Slots for the doctors
4. Test token requests
"""

import requests
from uuid import uuid4
from datetime import datetime, timedelta

BASE_URL = "http://localhost:8000/api/v1"

def print_response(title, response):
    """Pretty print API response."""
    print(f"\n{'='*60}")
    print(f"{title}")
    print(f"{'='*60}")
    print(f"Status Code: {response.status_code}")
    try:
        print(f"Response: {response.json()}")
    except:
        print(f"Response: {response.text}")


def main():
    print("🏥 OPD Token Allocation System - API Test")
    
    # Step 1: Create a doctor
    print("\n📋 Step 1: Creating a doctor...")
    doctor_data = {
        "id": str(uuid4()),
        "name": "Dr. Sarah Johnson",
        "specialization": "Cardiology",
        "department": "Cardiology",
        "consultation_fee": 500.00,
        "is_active": True
    }
    response = requests.post(f"{BASE_URL}/doctors", json=doctor_data)
    print_response("Create Doctor", response)
    
    if response.status_code != 201:
        print("❌ Failed to create doctor. Exiting.")
        return
    
    doctor_id = doctor_data["id"]
    
    # Step 2: Create slots for the doctor
    print("\n📋 Step 2: Creating slots for the doctor...")
    today = datetime.now().date()
    tomorrow = today + timedelta(days=1)
    
    slots_data = {
        "doctor_id": doctor_id,
        "date": str(tomorrow),
        "start_time": "09:00",
        "end_time": "12:00",
        "slot_duration_minutes": 30,
        "capacity_per_slot": 6
    }
    response = requests.post(f"{BASE_URL}/slots/generate", json=slots_data)
    print_response("Generate Slots", response)
    
    if response.status_code != 201:
        print("❌ Failed to create slots. Exiting.")
        return
    
    slots = response.json()["slots"]
    if not slots:
        print("❌ No slots created. Exiting.")
        return
    
    slot_id = slots[0]["id"]
    print(f"\n✅ Created {len(slots)} slots. Using first slot: {slot_id}")
    
    # Step 3: Create patients
    print("\n📋 Step 3: Creating sample patients...")
    patients = []
    
    for i in range(3):
        patient_data = {
            "id": str(uuid4()),
            "name": f"Patient {i+1}",
            "age": 30 + i*10,
            "gender": "M" if i % 2 == 0 else "F",
            "contact_number": f"555-000{i}",
            "email": f"patient{i+1}@example.com",
            "is_priority": i == 0  # Make first patient priority
        }
        patients.append(patient_data)
    
    # Note: This assumes there's a patient creation endpoint
    # If not, we'll just use UUIDs directly
    print(f"✅ Generated {len(patients)} patient records")
    for idx, p in enumerate(patients):
        print(f"   Patient {idx+1}: {p['id']} - {p['name']}")
    
    # Step 4: Request regular token
    print("\n📋 Step 4: Requesting regular token for Patient 1...")
    token_request = {
        "patient_id": patients[0]["id"],
        "doctor_id": doctor_id,
        "preferred_slot_id": slot_id,
        "patient_type": "PRIORITY_PAID",
        "urgency_modifier": 5
    }
    response = requests.post(f"{BASE_URL}/tokens/request", json=token_request)
    print_response("Request Token", response)
    
    token_id = None
    if response.status_code == 201:
        token_id = response.json().get("token", {}).get("id")
        print(f"✅ Token created: {token_id}")
    
    # Step 5: Request emergency token
    print("\n📋 Step 5: Requesting emergency token for Patient 2...")
    emergency_request = {
        "patient_id": patients[1]["id"],
        "doctor_id": doctor_id,
        "urgency_level": 9
    }
    response = requests.post(f"{BASE_URL}/tokens/emergency", json=emergency_request)
    print_response("Emergency Token", response)
    
    emergency_token_id = None
    if response.status_code == 201:
        emergency_token_id = response.json().get("token", {}).get("id")
        print(f"✅ Emergency token created: {emergency_token_id}")
    
    # Step 6: Check token status
    if token_id:
        print(f"\n📋 Step 6: Checking token status...")
        response = requests.get(f"{BASE_URL}/tokens/{token_id}/status")
        print_response("Token Status", response)
    
    # Step 7: Check-in token
    if token_id:
        print(f"\n📋 Step 7: Checking in token...")
        response = requests.post(f"{BASE_URL}/tokens/{token_id}/check-in")
        print_response("Check-in Token", response)
    
    print("\n" + "="*60)
    print("✅ API Testing Complete!")
    print("="*60)
    print("\n💡 Tips:")
    print("   - View API docs: http://localhost:8000/docs")
    print("   - Health check: http://localhost:8000/health")
    print(f"   - Doctor ID: {doctor_id}")
    print(f"   - Slot ID: {slot_id}")
    print(f"   - Patient IDs: {[p['id'] for p in patients]}")


if __name__ == "__main__":
    try:
        main()
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to the API server.")
        print("   Make sure the server is running: uvicorn app.main:app --reload")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
