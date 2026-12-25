"""Settings read from environment variables."""

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    cache_ttl_seconds: float = Field(default=2, ge=0, allow_inf_nan=False)
    request_timeout_seconds: float = Field(default=3, gt=0, allow_inf_nan=False)
    rate_limit_per_minute: int = Field(default=60, ge=0)
    stream_interval_seconds: float = Field(default=5, ge=1, le=60)
    streams_per_client: int = Field(default=5, ge=0)
    client_ip_header: str = ""  # Only safe if a proxy overwrites the value sent by clients.
