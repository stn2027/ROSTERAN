from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+psycopg://absen:absen@db:5432/absen"
    secret_key: str = ""  # required, min. 32 characters (checked at API startup)
    encryption_key: str = ""  # Fernet key for device comm keys
    app_tz: str = "Asia/Jakarta"

    poll_interval_seconds: int = 300
    full_resync_minutes: int = 60
    job_poll_seconds: int = 3
    device_timeout_seconds: int = 15
    # scans by the same person within N minutes count as one (double taps)
    scan_dedup_minutes: int = 10

    # fingerprint template backup (biometric). Off by default: enable only on the production server.
    fingerprint_sync_enabled: bool = False
    fingerprint_sync_hours: int = 24
    biometric_key: str = ""  # Fernet key, separate from ENCRYPTION_KEY; back it up offline

    token_hours: int = 12
    cookie_secure: bool = False
    cookie_name: str = "rosteran_session"

    # first superadmin, created once while the user table is empty; must change the password on first login
    initial_admin_username: str = "superadmin"
    initial_admin_password: str = "password"


settings = Settings()
