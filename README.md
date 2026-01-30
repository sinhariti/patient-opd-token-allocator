# OPD Token Allocation System

A production-ready hospital Outpatient Department (OPD) token allocation engine built with FastAPI, PostgreSQL, Redis, and APScheduler. Manages patient appointments across multiple doctors with real-time allocation, priority-based queuing, quota management, waitlist functionality, and emergency handling.

## Features

✅ **Multi-Doctor Token Management** - Manage appointments across multiple doctors with individual schedules\
✅ **Priority-Based Allocation** - 5 patient types (EMERGENCY, PRIORITY_PAID, FOLLOW_UP, ONLINE, WALK_IN) with dynamic priority scoring\
✅ **Quota Management** - Reserved quotas per patient type with flex capacity overflow\
✅ **Waitlist Functionality** - Automatic waitlist management with priority-based promotion\
✅ **Emergency Handling** - Emergency queue system for critical patients when slots are full\
✅ **No-Show Detection** - Automated background task to detect and handle no-shows\
✅ **Race Condition Safe** - PostgreSQL row-level locking prevents concurrent allocation issues\
✅ **Caching Layer** - Redis caching for slot availability and doctor schedules\
✅ **Auto-Documentation** - Swagger UI at `/docs` for interactive API exploration

## System Architecture

```
┌─────────────────┐
│   Client App    │
└────────┬────────┘
         │ REST API
┌────────▼─────────────────────────────────────┐
│           FastAPI Application                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │ Allocation│  │ Waitlist │  │Emergency │   │
│  │  Service  │  │ Service  │  │ Service  │   │
│  └──────────┘  └──────────┘  └──────────┘   │
└────────┬────────────────────┬─────────────────┘
         │                    │
┌────────▼────────┐   ┌───────▼──────────┐
│   PostgreSQL    │   │  Redis Cache     │
│  (with locking) │   │  (atomic counter)│
└─────────────────┘   └──────────────────┘
                              │ Tasks
                      ┌───────▼──────────┐
                      │   APScheduler     │
                      │  (no-show/queue)  │
                      └──────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.11+
- Docker & Docker Compose (for PostgreSQL & Redis)
- Virtual environment (venv or conda)

### Setup Instructions

1. **Clone and navigate to project**:
   ```bash
   cd "/Users/ritisinha/Documents/codes/OPD token allocation"
   ```

2. **Create virtual environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Start PostgreSQL and Redis**:
   ```bash
   docker-compose up -d
   ```

5. **Copy environment configuration**:
   ```bash
   cp .env.example .env
   # Edit .env if needed for custom configuration
   ```

6. **Run database migrations**:
   ```bash
   alembic upgrade head
   ```

7. **Populate database with sample data**:
   ```bash
   python setup_db.py
   ```

8. **Start the API server**:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

9. **Access the API**:
   - **Swagger UI**: http://localhost:8000/docs
   - **ReDoc**: http://localhost:8000/redoc
   - **Health Check**: http://localhost:8000/health

## 📖 API Documentation

For complete API documentation with **working test data** and **ready-to-use curl commands**, see:

### **[→ API_GUIDE.md](./API_GUIDE.md)** 🚀

The API guide includes:
- All endpoints with working example requests
- Copy-paste ready curl commands with real UUIDs
- Complete testing workflow
- Error handling documentation
- No more UUID validation errors!

## API Endpoints

### Tokens

- **POST /api/v1/tokens/request** - Request new token (tries preferred → alternative → waitlist)
- **POST /api/v1/tokens/emergency** - Insert emergency patient with highest priority
- **GET /api/v1/tokens/{token_id}/status** - Get current token status and position
- **POST /api/v1/tokens/{token_id}/checkin** - Mark patient as checked in
- **PATCH /api/v1/tokens/{token_id}/cancel** - Cancel token and promote waitlist

### Slots

- **GET /api/v1/slots/available** - Get available slots for doctor on specific date
- **POST /api/v1/slots/generate** - Generate daily slots for doctor (admin)

### Doctors

- **GET /api/v1/doctors** - List all active doctors with slot statistics

## Business Rules

### Priority Score Calculation

```
priority_score = base_priority + time_bonus + urgency_modifier

Base Priorities:
- EMERGENCY: 1000
- PRIORITY_PAID: 100
- FOLLOW_UP: 50
- ONLINE: 20
- WALK_IN: 10

Time Bonus:
- 0.1 points per hour in advance (max +10)
- Rewards early booking

Urgency Modifier:
- 0-10 points (only for FOLLOW_UP and EMERGENCY)
- Set by doctor based on medical assessment
```

### Quota Distribution (per slot)

Default capacity: 6 patients

- **PRIORITY_PAID**: 30% → 1 reserved slot
- **FOLLOW_UP**: 30% → 1 reserved slot
- **ONLINE**: 25% → 1 reserved slot
- **WALK_IN**: 15% → 0 reserved slots
- **FLEX**: Remaining 3 slots available to any type

### Allocation Flow

1. Check preferred slot quota → allocate if available
2. Check preferred slot flex capacity → allocate if available
3. Try alternative slots within ±2 hours → allocate if available
4. Add to waitlist with priority-based ordering

### Emergency Handling

- **If slot has space**: Allocate immediately
- **If slot full but can displace**: Move lowest priority non-emergency patient to next slot
- **If all slots full**: Add to EMERGENCY_QUEUE status
- **Background task**: Process emergency queue every 2 minutes

### No-Show Detection

- Runs every 5 minutes
- Marks as NO_SHOW if:
  - Status = ALLOCATED
  - Slot started >15 minutes ago
  - Not checked in
- Automatically frees slot and promotes waitlist

## Configuration

All settings in `.env`:

```bash
# Database
DATABASE_URL=postgresql://opd_user:opd_password@localhost:5432/opd_system
REDIS_URL=redis://localhost:6379/0

# Slot quotas (percentages)
QUOTA_PRIORITY_PAID_PERCENT=30
QUOTA_FOLLOW_UP_PERCENT=30
QUOTA_ONLINE_PERCENT=25
QUOTA_WALK_IN_PERCENT=15

# Timing
CHECK_IN_WINDOW_MINUTES=30  # Can check in 30 min before slot
NO_SHOW_THRESHOLD_MINUTES=15  # Mark no-show 15 min after slot starts
LATE_CHECK_IN_ALLOWED_MINUTES=15  # Grace period for late check-in

# Cache TTL
SLOT_CACHE_TTL=30  # seconds
DOCTOR_SCHEDULE_CACHE_TTL=300  # seconds

# Background tasks
NO_SHOW_DETECTION_INTERVAL_MINUTES=5
EMERGENCY_QUEUE_PROCESS_INTERVAL_MINUTES=2
```

## Edge Cases Handled

### 1. Race Conditions
**Solution**: PostgreSQL `SELECT FOR UPDATE` row-level locking
```python
slot = db.query(Slot).filter(Slot.id == slot_id).with_for_update().first()
```

### 2. Concurrent Waitlist Promotion
**Solution**: `skip_locked=True` prevents deadlocks
```python
token = db.query(Token).with_for_update(skip_locked=True).first()
```

### 3. Token Number Collision
**Solution**: Redis atomic INCR operation
```python
counter = redis.incr(f"token_counter:{doctor_id}:{date}")
```

### 4. Duplicate Booking Prevention
**Solution**: Check existing active tokens before allocation

### 5. Emergency During Full Day
**Solution**: Emergency queue system with automatic allocation when slots open

## Database Schema

### Key Tables

- **doctors**: Doctor information
- **patients**: Patient information (minimal)
- **slots**: Time slots with quota tracking
- **tokens**: Appointment tokens with status tracking

### Token Statuses

- `ALLOCATED` - Successfully allocated to slot
- `WAITLISTED` - Added to waitlist queue
- `EMERGENCY_QUEUE` - Emergency patient awaiting slot
- `COMPLETED` - Consultation completed
- `CANCELLED` - Patient cancelled
- `NO_SHOW` - Patient didn't check in

## Testing

Run  tests:
```bash
pytest tests/ -v
```

Run with coverage:
```bash
pytest tests/ --cov=app --cov-report=html
```

## Monitoring

### Important Metrics

- Token allocation success rate
- Average wait time by patient type
- Quota utilization percentage
- Waitlist promotion rate
- No-show rate by patient type
- Emergency queue length

### Logs

Application logs provide:
- [ALLOCATION] - Token allocations
- [WAITLIST] - Waitlist additions/promotions
- [NO-SHOW DETECTED] - No-show detections
- [EMERGENCY QUEUE] - Emergency queue processing
- [NOTIFICATION] - Patient notifications (logged only in this version)

## Troubleshooting

### Issue: Database connection error
**Solution**: Ensure PostgreSQL container is running: `docker-compose ps`

### Issue: Redis connection error
**Solution**: Check Redis container: `docker logs opd_redis`

### Issue: Alembic migration errors
**Solution**: Drop all tables and rerun: `alembic downgrade base && alembic upgrade head`

### Issue: Concurrent allocation failures
**Solution**: Check database logs for deadlocks, ensure row-level locking is working

## Production Deployment Checklist

- [ ] Set `DEBUG=False` in .env
- [ ] Use production-grade PostgreSQL (not Docker)
- [ ] Configure Redis persistence
- [ ] Set up proper logging (e.g., ELK stack)
- [ ] Enable database backups
- [ ] Configure CORS for specific origins only
- [ ] Add authentication/authorization
- [ ] Set up monitoring (Prometheus/Grafana)
- [ ] Configure SSL/TLS
- [ ] Use `gunicorn` with multiple workers: `gunicorn app.main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker`


## Support

For issues or questions, please refer to the implementation plan and API documentation.

---

**Built using FastAPI, PostgreSQL, Redis, and APScheduler**
