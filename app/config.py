from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)
    
    # Database
    database_url: str = "postgresql://opd_user:opd_password@localhost:5432/opd_system"
    redis_url: str = "redis://localhost:6379/0"
    
    # Slot Configuration
    default_slot_capacity: int = 6
    quota_priority_paid_percent: int = 30
    quota_follow_up_percent: int = 30
    quota_online_percent: int = 25
    quota_walk_in_percent: int = 15
    
    # Time Configuration (minutes)
    check_in_window_minutes: int = 30
    no_show_threshold_minutes: int = 15
    late_check_in_allowed_minutes: int = 15
    
    # Cache TTL (seconds)
    slot_cache_ttl: int = 30
    doctor_schedule_cache_ttl: int = 300
    
    # Background Tasks
    no_show_detection_interval_minutes: int = 5
    emergency_queue_process_interval_minutes: int = 2
    
    # Application
    app_name: str = "OPD Token Allocation System"
    app_version: str = "1.0.0"
    debug: bool = True


settings = Settings()
