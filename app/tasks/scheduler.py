"""Background scheduler for periodic tasks using APScheduler."""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from app.config import settings


def detect_no_shows_job():
    """Background job to detect and mark no-show tokens."""
    from app.database import SessionLocal
    from app.services.reallocation import ReallocationService
    
    db = SessionLocal()
    try:
        reallocation_service = ReallocationService(db)
        no_show_ids = reallocation_service.detect_no_shows()
        
        if no_show_ids:
            print(f"[NO-SHOW DETECTION] Detected {len(no_show_ids)} no-shows")
        
    except Exception as e:
        print(f"[ERROR] No-show detection failed: {e}")
    finally:
        db.close()


def process_emergency_queue_job():
    """Background job to process emergency queue tokens."""
    from app.database import SessionLocal
    from app.services.reallocation import ReallocationService
    
    db = SessionLocal()
    try:
        reallocation_service = ReallocationService(db)
        allocated_ids = reallocation_service.process_emergency_queue()
        
        if allocated_ids:
            print(f"[EMERGENCY QUEUE] Allocated {len(allocated_ids)} emergency tokens")
    
    except Exception as e:
        print(f"[ERROR] Emergency queue processing failed: {e}")
    finally:
        db.close()


def setup_scheduler() -> BackgroundScheduler:
    """
    Set up and configure background scheduler.
    
    Returns:
        Configured BackgroundScheduler instance
    """
    scheduler = BackgroundScheduler(timezone='UTC')
    
    # No-show detection - runs every 5 minutes
    scheduler.add_job(
        detect_no_shows_job,
        trigger=CronTrigger(minute=f'*/{settings.no_show_detection_interval_minutes}'),
        id='detect_no_shows',
        name='Detect No-Shows',
        replace_existing=True
    )
    
    # Emergency queue processing - runs every 2 minutes
    scheduler.add_job(
        process_emergency_queue_job,
        trigger=CronTrigger(minute=f'*/{settings.emergency_queue_process_interval_minutes}'),
        id='process_emergency_queue',
        name='Process Emergency Queue',
        replace_existing=True
    )
    
    return scheduler
