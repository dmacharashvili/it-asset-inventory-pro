"""Read TEST_DATABASE_URL from environment or backend/.env (no extra dependency)."""
import os
from pathlib import Path

DEFAULT = "postgresql+psycopg2://inventory:inventory@localhost:5432/inventorypro_test"


def load_test_db_url() -> str:
    if os.getenv("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("TEST_DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return DEFAULT
