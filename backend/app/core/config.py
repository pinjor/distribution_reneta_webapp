"""Application configuration with production safety checks.

Production startup requires:
- ENVIRONMENT=production (or prod)
- SECRET_KEY set to a non-empty value other than the development default
- REQUIRE_AUTH=true
- CORS_ORIGINS as a comma-separated list of explicit origins, never *
- DATABASE_URL and REDIS_URL pointing at the deployment services

Development keeps the defaults below when those variables are unset.
"""
import os
from functools import lru_cache

DEFAULT_SECRET = "your-secret-key-change-in-production"
DEFAULT_DATABASE_URL = "postgresql://swift_user:swift_password@localhost:55432/swift_distro_hub"
DEFAULT_REDIS_URL = "redis://localhost:6379/0"
DEFAULT_CORS_ORIGINS = (
    "http://localhost",
    "http://localhost:80",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:8080",
    "http://localhost:8088",
    "http://localhost:9080",
    "http://127.0.0.1",
    "http://127.0.0.1:80",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8080",
    "http://127.0.0.1:8088",
    "http://127.0.0.1:9080",
)


def _env_flag(name: str, *, default_off_in_production: bool, environment: str) -> bool:
    raw = os.getenv(name)
    if raw is None:
        if default_off_in_production:
            return environment.lower() not in ("production", "prod")
        return True
    return raw.strip().lower() in ("true", "yes", "1", "on")


def _parse_cors_origins(raw: str | None) -> list[str]:
    if raw is None or not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    origins = []
    for part in raw.split(","):
        origin = part.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    return origins or list(DEFAULT_CORS_ORIGINS)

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
        self.database_url: str = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
        self.redis_url: str = os.getenv("REDIS_URL", DEFAULT_REDIS_URL)
        self.access_token_expire_minutes: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )
        self.require_auth: bool = os.getenv("REQUIRE_AUTH", "true").lower() == "true"
        self.integration_sandbox: bool = os.getenv("INTEGRATION_SANDBOX", "true").lower() == "true"
        # Sample/Gift and Export writes: on by default (approved for go-live 2026-12-09; set =no to switch off).
        # Role gate (admin/manager) is separate.
        self.sample_gift_draft_writes = _env_flag(
            "SAMPLE_GIFT_DRAFT_WRITES",
            default_off_in_production=False,
            environment=self.environment,
        )
        self.export_draft_writes = _env_flag(
            "EXPORT_DRAFT_WRITES",
            default_off_in_production=False,
            environment=self.environment,
        )
        self.cors_origins: list[str] = _parse_cors_origins(os.getenv("CORS_ORIGINS"))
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
        secret = (self.secret_key or "").strip()
        if not secret or secret == DEFAULT_SECRET or len(secret) < 32:
            raise RuntimeError(
                "SECRET_KEY must be set to a random value of at least 32 characters in production. "
                "Refusing to start."
            )
        if not self.require_auth:
            raise RuntimeError("REQUIRE_AUTH=false is not allowed in production. Refusing to start.")
        if "*" in self.cors_origins:
            raise RuntimeError(
                "CORS_ORIGINS must list explicit origins in production. "
                "Wildcard origins are not allowed."
            )
        if "swift_password" in self.database_url:
            raise RuntimeError("The default database password is not allowed in production. Refusing to start.")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_production()
    return settings
