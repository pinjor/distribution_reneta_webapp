"""Application configuration with production safety checks."""
import os
from functools import lru_cache

DEFAULT_SECRET = "your-secret-key-change-in-production"

_DEFAULT_CORS = ",".join([
    "http://localhost", "http://localhost:80", "http://localhost:5173",
    "http://localhost:8080", "http://localhost:3000",
    "http://localhost:9080", "http://localhost:9081",
    "http://127.0.0.1:5173", "http://127.0.0.1:8080", "http://127.0.0.1:3000",
    "http://127.0.0.1:9080", "http://127.0.0.1:9081",
])


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    def __init__(self) -> None:
        self.environment: str = os.getenv("ENVIRONMENT", "development")
        self.secret_key: str = os.getenv("SECRET_KEY", DEFAULT_SECRET)
        self.database_url: str = os.getenv(
            "DATABASE_URL",
            "postgresql://swift_user:swift_password@localhost:55432/swift_distro_hub",
        )
        self.redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
        self.access_token_expire_minutes: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )
        self.require_auth: bool = _bool("REQUIRE_AUTH", "true")
        self.integration_sandbox: bool = _bool("INTEGRATION_SANDBOX", "true")
        self.cors_origins: list[str] = [
            o.strip() for o in os.getenv("CORS_ORIGINS", _DEFAULT_CORS).split(",") if o.strip()
        ]
        # Login throttling: max failed attempts per identifier/IP within the window.
        self.login_max_failures: int = int(os.getenv("LOGIN_MAX_FAILURES", "5"))
        self.login_failure_window_minutes: int = int(os.getenv("LOGIN_FAILURE_WINDOW_MINUTES", "15"))
        self.min_password_length: int = int(os.getenv("MIN_PASSWORD_LENGTH", "8"))
        # FEFO never allocates a batch expiring on or before (delivery date + this many days).
        self.min_shelf_life_days: int = int(os.getenv("MIN_SHELF_LIFE_DAYS", "0"))
        # Uploaded files (deposit slips, chemist and profile photos). Production mounts a volume here.
        self.upload_dir: str = os.getenv("UPLOAD_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads"))
        self.max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "5"))

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in ("production", "prod")

    def validate_production(self) -> None:
        if not self.is_production:
            return
        if self.secret_key == DEFAULT_SECRET or len(self.secret_key) < 32:
            raise RuntimeError(
                "SECRET_KEY must be set to a random value of at least 32 characters in production. "
                "Refusing to start."
            )
        if not self.require_auth:
            raise RuntimeError("REQUIRE_AUTH=false is not allowed in production. Refusing to start.")
        if "swift_password" in self.database_url:
            raise RuntimeError("The default database password is not allowed in production. Refusing to start.")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_production()
    return settings
