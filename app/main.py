"""FastAPI application initialization."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.utils.exceptions import (
    OPDSystemError,
    SlotFullError,
    QuotaExceededError,
    InvalidSlotError,
    DuplicateBookingError,
    TokenNotFoundError,
    InvalidStatusTransitionError,
    PatientNotFoundError,
    DoctorNotFoundError,
    CheckInWindowError
)


# Background scheduler instance
scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app - starts/stops background scheduler."""
    global scheduler
    
    # Startup: Initialize and start scheduler
    from app.tasks.scheduler import setup_scheduler
    scheduler = setup_scheduler()
    scheduler.start()
    print("[STARTUP] Background scheduler started")
    
    yield
    
    # Shutdown: Stop scheduler
    if scheduler:
        scheduler.shutdown()
        print("[SHUTDOWN] Background scheduler stopped")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Production-ready OPD Token Allocation Engine for hospital management",
    lifespan=lifespan
)

# CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(SlotFullError)
async def slot_full_handler(request: Request, exc: SlotFullError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"error": "SlotFull", "message": str(exc)}
    )


@app.exception_handler(QuotaExceededError)
async def quota_exceeded_handler(request: Request, exc: QuotaExceededError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"error": "QuotaExceeded", "message": str(exc)}
    )


@app.exception_handler(InvalidSlotError)
async def invalid_slot_handler(request: Request, exc: InvalidSlotError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": "InvalidSlot", "message": str(exc)}
    )


@app.exception_handler(DuplicateBookingError)
async def duplicate_booking_handler(request: Request, exc: DuplicateBookingError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"error": "DuplicateBooking", "message": str(exc)}
    )


@app.exception_handler(TokenNotFoundError)
async def token_not_found_handler(request: Request, exc: TokenNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"error": "TokenNotFound", "message": str(exc)}
    )


@app.exception_handler(InvalidStatusTransitionError)
async def invalid_status_transition_handler(request: Request, exc: InvalidStatusTransitionError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": "InvalidStatusTransition", "message": str(exc)}
    )


@app.exception_handler(PatientNotFoundError)
async def patient_not_found_handler(request: Request, exc: PatientNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"error": "PatientNotFound", "message": str(exc)}
    )


@app.exception_handler(DoctorNotFoundError)
async def doctor_not_found_handler(request: Request, exc: DoctorNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"error": "DoctorNotFound", "message": str(exc)}
    )


@app.exception_handler(CheckInWindowError)
async def check_in_window_handler(request: Request, exc: CheckInWindowError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": "CheckInWindowError", "message": str(exc)}
    )


# Health check endpoint
@app.get("/health", tags=["System"])
def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": settings.app_name, "version": settings.app_version}


# Include API routers
from app.api.v1 import tokens, slots, doctors

app.include_router(tokens.router, prefix="/api/v1", tags=["Tokens"])
app.include_router(slots.router, prefix="/api/v1", tags=["Slots"])
app.include_router(doctors.router, prefix="/api/v1", tags=["Doctors"])
