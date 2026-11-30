"""Application settings, loaded from environment variables / .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # .../backend


class Settings(BaseSettings):
    """All configurable values live here. See .env.example."""

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    APP_NAME: str = "InventoryPro by vlab"
    ENV: str = "dev"  # dev | prod

    DATABASE_URL: str = "postgresql+psycopg2://inventory:inventory@localhost:5432/inventorypro_db"

    SECRET_KEY: str = "change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 1

    # Session security
    MAX_FAILED_LOGINS: int = 5          # lock account after N wrong passwords
    LOCKOUT_MINUTES: int = 15           # how long the lock lasts
    IDLE_TIMEOUT_MINUTES: int = 15      # web UI signs out after inactivity

    # Identity source: LDAP / Active Directory (off by default)
    LDAP_ENABLED: bool = False
    LDAP_SERVER: str = "ldap://dc.vlab.local:389"       # ldaps://...:636 for TLS
    LDAP_BIND_DN: str = ""                               # service account DN
    LDAP_BIND_PASSWORD: str = ""
    LDAP_BASE_DN: str = "dc=vlab,dc=local"
    LDAP_USER_FILTER: str = "(&(objectClass=person)(mail=*))"
    LDAP_ATTR_EMAIL: str = "mail"
    LDAP_ATTR_NAME: str = "displayName"
    LDAP_ATTR_DEPARTMENT: str = "department"
    LDAP_ADMIN_GROUP_DN: str = ""                        # members -> admin
    LDAP_MANAGER_GROUP_DN: str = ""                      # members -> manager
    LDAP_DEFAULT_ROLE: str = "staff"
    LDAP_SYNC_HOURS: int = 0                             # auto sync interval, 0 = manual only

    ALLOW_SELF_REGISTER: bool = False  # admin creates users; set true to allow sign-up
    CORS_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5500,http://127.0.0.1:5500"

    # Debug print switch: True -> debug_print() writes to the terminal
    DEBUG_PRINT: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_DIR: Path = BASE_DIR / "logs"

    # Serve ../frontend from FastAPI (handy for local run on one port)
    SERVE_FRONTEND: bool = True
    FRONTEND_DIR: Path = BASE_DIR.parent / "frontend"

    # Background expiry check interval (hours). 0 = disabled
    EXPIRY_CHECK_HOURS: int = 24

    # First admin (used by scripts/create_admin.py)
    ADMIN_EMAIL: str = "admin@vlab.ge"
    ADMIN_PASSWORD: str = "Admin123!"
    ADMIN_NAME: str = "Global Administrator"

    @property
    def cors_list(self) -> list[str]:
        """CORS origins as list; '*' allowed only in dev."""
        if self.ENV == "dev":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()


settings = get_settings()
