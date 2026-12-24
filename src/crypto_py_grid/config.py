"""Settings read from environment variables."""

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    cache_ttl_seconds: float = Field(default=2, ge=0, allow_inf_nan=False)
    request_timeout_seconds: float = Field(default=3, gt=0, allow_inf_nan=False)
