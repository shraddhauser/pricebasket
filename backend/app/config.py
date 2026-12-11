"""Application settings, read from environment variables (or backend/.env).

All secrets live only in the environment. This module fails fast with a clear
message if JWT_SECRET is missing, or still the placeholder value in production.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRET = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"  # "development" | "production" | "test"
    database_url: str = "sqlite:///./pricebasket.db"
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"

    enable_live_scraping: bool = False
    enable_scheduler: bool = True
    refresh_interval_minutes: int = 30
    scrape_pincode: str = "110001"

    seed_admin_password: str = ""
    seed_vendor_password: str = ""
    seed_customer_password: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


def validate_settings(settings: Settings) -> None:
    """Stop the app early if the JWT secret is unsafe."""
    if not settings.jwt_secret:
        raise RuntimeError(
            "JWT_SECRET is not set. Copy backend/.env.example to backend/.env and set it "
            '(generate one with: python -c "import secrets;print(secrets.token_urlsafe(48))").'
        )
    if settings.is_production and settings.jwt_secret == PLACEHOLDER_SECRET:
        raise RuntimeError("JWT_SECRET is still the placeholder 'change-me' in production. Set a real secret.")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    validate_settings(settings)
    return settings
