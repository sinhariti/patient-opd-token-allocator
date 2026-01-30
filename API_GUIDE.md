# 🏥 OPD Token Allocation System - API Guide

> **Quick Start**: All endpoints below include working test data. Just copy-paste the curl commands!

## 📋 Table of Contents
- [Getting Started](#getting-started)
- [Health Check](#health-check)
- [Doctors](#doctors)
- [Tokens](#tokens)
- [Slots](#slots)
- [Testing Workflow](#testing-workflow)

---

## Getting Started

### Base URL
```
http://localhost:8000
```

### Interactive Documentation
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Setup Database
Before testing, populate the database with sample data:
```bash
python setup_db.py
```

---

## Health Check

### Check API Status
```bash
curl http://localhost:8000/health
```

**Response:**
```json
{
  "status": "healthy",
  "service": "OPD Token Allocation System",
  "version": "1.0.0"
}
```

---

## Doctors

### List All Doctors
Get all active doctors with today's slot statistics.

```bash
curl -X 'GET' 'http://localhost:8000/api/v1/doctors' -H 'accept: application/json'
```

**Response:**
```json
{
  "doctors": [
    {
      "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
      "name": "Dr. Sarah Johnson",
      "specialization": "Cardiology",
      "total_slots_today": 0,
      "available_slots_today": 0
    }
  ]
}
```

---

## Tokens

### 1. Request Regular Token

Request a token for a regular appointment with preferred slot.

```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/request' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "patient_id": "a657d384-952b-432b-abb3-7cb0cf612e96",
  "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
  "preferred_slot_id": "6ea0b19c-353e-4b17-a1b7-fbfb0b1ccbc1",
  "patient_type": "PRIORITY_PAID",
  "urgency_modifier": 5
}'
```

#### Patient Types
- `PRIORITY_PAID` - High priority paid patients (30% quota)
- `FOLLOW_UP` - Follow-up appointments (30% quota)
- `ONLINE` - Online bookings (25% quota)
- `WALK_IN` - Walk-in patients (15% quota)
- `EMERGENCY` - Emergency cases

**Success Response (201):**
```json
{
  "token": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "patient_id": "a657d384-952b-432b-abb3-7cb0cf612e96",
    "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
    "slot_id": "6ea0b19c-353e-4b17-a1b7-fbfb0b1ccbc1",
    "token_number": "A001",
    "status": "ALLOCATED",
    "patient_type": "PRIORITY_PAID",
    "priority_score": 85.5
  },
  "message": "Token allocated successfully"
}
```

**Waitlist Response (201):**
```json
{
  "token": {
    "id": "123e4567-e89b-12d3-a456-426614174001",
    "status": "WAITLISTED",
    "waitlist_position": 3
  },
  "message": "Slot full. Added to waitlist.",
  "alternative_slots": [...]
}
```

---

### 2. Request Emergency Token

Insert an emergency patient with high priority.

```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/emergency' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "patient_id": "862123f5-0aa5-4227-bbb4-a69c6e0e3e66",
  "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
  "urgency_level": 9
}'
```

#### Urgency Levels
- `0-3` - Low priority
- `4-6` - Medium priority
- `7-10` - High priority (critical)

**Success Response (201):**
```json
{
  "token": {
    "id": "123e4567-e89b-12d3-a456-426614174002",
    "patient_id": "862123f5-0aa5-4227-bbb4-a69c6e0e3e66",
    "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
    "slot_id": "6ea0b19c-353e-4b17-a1b7-fbfb0b1ccbc1",
    "token_number": "E001",
    "status": "ALLOCATED",
    "patient_type": "EMERGENCY",
    "priority_score": 95.0
  },
  "message": "Emergency token allocated"
}
```

---

### 3. Get Token Status

Check the status and queue position of a token.

```bash
curl -X 'GET' \
  'http://localhost:8000/api/v1/tokens/{token_id}/status' \
  -H 'accept: application/json'
```

**Example:**
```bash
# Replace {token_id} with actual token ID from previous requests
curl -X 'GET' \
  'http://localhost:8000/api/v1/tokens/123e4567-e89b-12d3-a456-426614174000/status' \
  -H 'accept: application/json'
```

**Response:**
```json
{
  "token": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "token_number": "A001",
    "status": "ALLOCATED",
    "patient_type": "PRIORITY_PAID",
    "slot_time": "09:00-09:30"
  },
  "position": {
    "in_queue": 3,
    "estimated_wait_minutes": 45
  },
  "doctor": {
    "name": "Dr. Sarah Johnson",
    "specialization": "Cardiology"
  }
}
```

---

### 4. Check-in Token

Mark a patient as checked in (must be within check-in window).

```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/{token_id}/check-in' \
  -H 'accept: application/json'
```

**Example:**
```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/123e4567-e89b-12d3-a456-426614174000/check-in' \
  -H 'accept: application/json'
```

**Success Response (200):**
```json
{
  "message": "Check-in successful",
  "token": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "status": "CHECKED_IN",
    "checked_in_at": "2026-01-31T08:55:00"
  }
}
```

**Error Response (400):**
```json
{
  "error": "CheckInWindowError",
  "message": "Check-in window not open yet. Available from 08:30 to 09:30"
}
```

---

### 5. Cancel Token

Cancel an allocated or waitlisted token.

```bash
curl -X 'DELETE' \
  'http://localhost:8000/api/v1/tokens/{token_id}' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "reason": "Patient requested cancellation",
  "cancelled_by": "PATIENT"
}'
```

**Example:**
```bash
curl -X 'DELETE' \
  'http://localhost:8000/api/v1/tokens/123e4567-e89b-12d3-a456-426614174000' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "reason": "Patient unable to attend",
  "cancelled_by": "PATIENT"
}'
```

**Cancellation Sources:**
- `PATIENT` - Patient initiated
- `DOCTOR` - Doctor/hospital initiated
- `SYSTEM` - System auto-cancellation (no-show)

**Success Response (200):**
```json
{
  "message": "Token cancelled successfully",
  "token_id": "123e4567-e89b-12d3-a456-426614174000",
  "reallocated_to": "862123f5-0aa5-4227-bbb4-a69c6e0e3e66"
}
```

---

## Slots

### 1. Generate Slots for Doctor

Create time slots for a doctor on a specific date.

```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/slots/generate' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
  "date": "2026-02-01",
  "start_time": "09:00",
  "end_time": "12:00",
  "slot_duration_minutes": 30,
  "capacity_per_slot": 6
}'
```

**Success Response (201):**
```json
{
  "message": "Generated 6 slots",
  "slots": [
    {
      "id": "slot-uuid-1",
      "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
      "date": "2026-02-01",
      "start_time": "09:00:00",
      "end_time": "09:30:00",
      "hard_capacity": 6,
      "current_occupancy": 0
    }
  ]
}
```

---

### 2. Get Doctor's Schedule

Get all slots for a doctor on a specific date.

```bash
curl -X 'GET' \
  'http://localhost:8000/api/v1/slots/doctor/852f723f-13b3-47ba-afc2-0cc9cf563cdb?date=2026-01-31' \
  -H 'accept: application/json'
```

**Response:**
```json
{
  "doctor": {
    "id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
    "name": "Dr. Sarah Johnson",
    "specialization": "Cardiology"
  },
  "date": "2026-01-31",
  "slots": [
    {
      "id": "6ea0b19c-353e-4b17-a1b7-fbfb0b1ccbc1",
      "start_time": "09:00:00",
      "end_time": "09:30:00",
      "capacity": 6,
      "available": 4,
      "utilization_percent": 33.3
    }
  ]
}
```

---

## Testing Workflow

### Complete Test Scenario

Here's a complete workflow to test the entire system:

#### 1. Setup Database
```bash
python setup_db.py
# Note down the IDs from the output
```

#### 2. List Doctors
```bash
curl http://localhost:8000/api/v1/doctors
```

#### 3. Create Token Request
```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/request' \
  -H 'Content-Type: application/json' \
  -d '{
  "patient_id": "a657d384-952b-432b-abb3-7cb0cf612e96",
  "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
  "preferred_slot_id": "6ea0b19c-353e-4b17-a1b7-fbfb0b1ccbc1",
  "patient_type": "PRIORITY_PAID",
  "urgency_modifier": 5
}'
```

#### 4. Create Emergency Token
```bash
curl -X 'POST' \
  'http://localhost:8000/api/v1/tokens/emergency' \
  -H 'Content-Type: application/json' \
  -d '{
  "patient_id": "862123f5-0aa5-4227-bbb4-a69c6e0e3e66",
  "doctor_id": "852f723f-13b3-47ba-afc2-0cc9cf563cdb",
  "urgency_level": 9
}'
```

#### 5. Check Token Status
```bash
# Use token_id from step 3 response
curl http://localhost:8000/api/v1/tokens/{token_id}/status
```

#### 6. Check-in Token
```bash
# Use token_id from step 3 response
curl -X 'POST' http://localhost:8000/api/v1/tokens/{token_id}/check-in
```

---

## Error Responses

### Common HTTP Status Codes

| Code | Meaning | Example |
|------|---------|---------|
| 200 | Success | Request processed successfully |
| 201 | Created | Token created successfully |
| 400 | Bad Request | Invalid input data |
| 404 | Not Found | Token/Doctor/Patient not found |
| 409 | Conflict | Slot full or duplicate booking |
| 422 | Validation Error | Invalid UUID format or missing fields |

### Error Response Format
```json
{
  "error": "ErrorType",
  "message": "Human-readable error description"
}
```

### Validation Error Format (422)
```json
{
  "detail": [
    {
      "type": "uuid_parsing",
      "loc": ["body", "patient_id"],
      "msg": "Input should be a valid UUID...",
      "input": "string"
    }
  ]
}
```

---

## Configuration

Default configuration from `.env` file:

```bash
# Slot Capacity
DEFAULT_SLOT_CAPACITY=6
QUOTA_PRIORITY_PAID_PERCENT=30
QUOTA_FOLLOW_UP_PERCENT=30
QUOTA_ONLINE_PERCENT=25
QUOTA_WALK_IN_PERCENT=15

# Time Windows (minutes)
CHECK_IN_WINDOW_MINUTES=30
NO_SHOW_THRESHOLD_MINUTES=15
LATE_CHECK_IN_ALLOWED_MINUTES=15

# Cache TTL (seconds)
SLOT_CACHE_TTL=30
DOCTOR_SCHEDULE_CACHE_TTL=300

# Background Tasks (minutes)
NO_SHOW_DETECTION_INTERVAL_MINUTES=5
EMERGENCY_QUEUE_PROCESS_INTERVAL_MINUTES=2
```

---

## Notes

- **UUIDs**: All IDs must be valid UUIDs (format: `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`)
- **Times**: Use 24-hour format (e.g., "14:30" for 2:30 PM)
- **Dates**: Use ISO format (e.g., "2026-01-31")
- **Priority Scores**: Automatically calculated based on patient type and urgency
- **Quotas**: Enforced per slot to ensure fair distribution
- **Caching**: Doctor schedules and slot availability are cached for performance

---

## Support

For issues or questions:
- Check `/docs` for interactive API documentation
- Review error messages for specific guidance
- Ensure database is populated with `setup_db.py`
- Verify all UUIDs are valid and exist in database

**Happy Testing! 🚀**
