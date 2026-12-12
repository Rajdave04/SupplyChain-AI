import os
from functools import lru_cache

from dotenv import load_dotenv

from backend.catalog import ROOT

load_dotenv(ROOT / ".env")


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 503, code: str = "unavailable"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def setting(key: str, default: str = "") -> str:
    value = os.getenv(key) or default
    if not value:
        raise ServiceError(f"{key} is not configured.")
    return value


def groq_model() -> str:
    return setting("GROQ_MODEL", "openai/gpt-oss-20b")


@lru_cache
def limit(key: str, ceiling: int) -> int:
    try:
        return max(1, min(ceiling, int(setting(key, str(ceiling)))))
    except ValueError:
        raise ServiceError(f"Invalid setting for {key}.") from None
